"""Runnable Linux host for the Tracer hooks, without a provider dependency."""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
sys.dont_write_bytecode=True  # plain Python entry point must preserve the runtime inventory
from time import perf_counter_ns
import uuid

from owned_chat_hooks import ChatHooks, GATE_HOLD_REASON, ROOT, VisibleReply
from chat_feedback import Notepad, preparation
from capture_window import audit

from turn_collector import LOCAL_GATE_RESUME, snapshot
from token_accounting import Meter, host_receipt, store_host_receipt, DEFAULT_ENCODING

RUN = 'local-chat-host'
ADMISSION_SCHEMA = """CREATE TABLE IF NOT EXISTS request_admission (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT UNIQUE NOT NULL,
    received_at TEXT NOT NULL,
    capture_mode TEXT NOT NULL CHECK(capture_mode IN ('on','off','unknown'))
)"""

HOST_SCHEMA = """CREATE TABLE reply (
    request_id TEXT PRIMARY KEY, reply_id TEXT UNIQUE NOT NULL,
    body TEXT NOT NULL, sent_at TEXT NOT NULL
)"""


def db(path, *, mode):
    return closing(sqlite3.connect(path.as_uri() + '?mode=' + mode, uri=True))


def initialize(space):
    space.mkdir(mode=0o700, parents=False, exist_ok=False)
    host_db = space/'visible.sqlite'
    host_db.touch(mode=0o600, exist_ok=False)
    with db(host_db, mode='rw') as con, con:
        con.execute(HOST_SCHEMA)
    subprocess.run([str(ROOT/'tracer'), 'init', '--purpose',
                    'Preserve criterion-linked corrections across handler processes'],
                   env={**os.environ, 'TRACER_DB': str(space/'ledger.sqlite')},
                   stdout=subprocess.DEVNULL, check=True)
    hooks(space).initialize_witness()
    change_capture(space, default=True)


def hooks(space, *, enabled=True):
    return ChatHooks(space/'ledger.sqlite', space/'witness',
                     run=RUN, enabled=enabled)


@contextmanager
def serial(space):
    with (space/'handler.lock').open('a+b') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def state(con):
    # Adopt legacy local-host workspaces with default ON; no ledger migration.
    if con.execute('SELECT run FROM identity').fetchall() != [(RUN,)]:
        raise ValueError('witness run mismatch')
    current = con.execute('SELECT enabled FROM mode ORDER BY seq DESC LIMIT 1').fetchone()
    has_config = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='capture_default'").fetchone()
    default = (con.execute('SELECT enabled FROM capture_default WHERE singleton=1').fetchone()
               if has_config else (1,))
    if current not in ((0,), (1,)) or default not in ((0,), (1,)):
        raise ValueError('invalid capture configuration')
    return bool(default[0]), bool(current[0])


def change_capture(space, *, default=None, turn=None):
    if default is False or turn is False:
        raise ValueError('the mandatory gate has no off toggle')
    path = space/'witness'/'host.db'
    if default is None and turn is None:
        with db(path, mode='ro') as con, con:
            con.execute('BEGIN')
            return state(con)
    with db(path, mode='rw') as con, con:
        con.execute('BEGIN IMMEDIATE')
        configured, current = state(con)
        if default is not None:
            con.execute('CREATE TABLE IF NOT EXISTS capture_default ('
                        'singleton INTEGER PRIMARY KEY CHECK(singleton=1), '
                        'enabled INTEGER NOT NULL CHECK(enabled IN (0,1)))')
            con.execute('INSERT INTO capture_default VALUES (1,?) '
                        'ON CONFLICT(singleton) DO UPDATE SET enabled=excluded.enabled',
                        (default,))
            configured = default
        effective = configured if turn is None else turn
        if effective != current:
            # A mode edge carries no turn ID, request text or receipt.
            con.execute('INSERT INTO mode(enabled) VALUES (?)', (effective,))
        return configured, effective


def read_visible(space, value, *, request=False):
    key = 'request_id' if request else 'reply_id'
    with db(space/'visible.sqlite', mode='ro') as con:
        row = con.execute(f'SELECT request_id,reply_id,body,sent_at FROM reply WHERE {key}=?',
                          (value,)).fetchone()
    return None if row is None else VisibleReply(*row)


ACK_PROMPT = (
    "This check runs for every admitted reply. Before finalizing: does this proposed reply or action answer the current "
    "request under its governing criterion? Return NOT_NEEDED if clear, "
    "otherwise NEEDED. An explicit new request is not itself drift. "
    "NEEDED/NOT_NEEDED select review only, not check invocation. Report acknowledgment separately from reply text; do not claim a gate run."
)
ACKS = ("NOT_NEEDED", "NEEDED")
RESUMABLE_ACKS = {"ACTIVE_GATE_NEEDED": "NEEDED", "ACK_MISSING": "MISSING"}
ACK_SCHEMA = """CREATE TABLE IF NOT EXISTS gate_ack (
    request_id TEXT PRIMARY KEY REFERENCES seen(id),
    acknowledgment TEXT NOT NULL CHECK(acknowledgment IN ('NOT_NEEDED','NEEDED','MISSING')),
    draft_sha256 TEXT NOT NULL,
    hold_reason TEXT
)"""


TIMING_COLUMNS = {'acknowledged_at':'TEXT', 'handler_to_ack_ns':'INTEGER',
                  'backend_ns':'INTEGER', 'held_draft':'TEXT', 'held_turn':'INTEGER'}
RESUME_SCHEMA = """CREATE TABLE IF NOT EXISTS gate_resume (
    request_id TEXT PRIMARY KEY REFERENCES reply(request_id),
    draft_sha256 TEXT NOT NULL, released_sha256 TEXT NOT NULL, review_source TEXT NOT NULL,
    review_received_at TEXT NOT NULL,
    resume_to_publish_attempt_ns INTEGER NOT NULL
)"""


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def table(con, name):
    return con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
                       (name,)).fetchone() is not None


def draft_hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def record_gate_ack(space, request_id, ack, held, draft, timing, prep):
    with db(space/'witness'/'host.db', mode='rw') as con, con:
        con.execute('BEGIN IMMEDIATE')
        _, active = state(con)
        witnessed = con.execute('SELECT 1 FROM seen WHERE id=? AND epoch='
                                '(SELECT max(seq) FROM mode)', (request_id,)).fetchone()
        if not active or witnessed is None:
            raise ValueError('no current capture witness for acknowledgment')
        con.execute(ACK_SCHEMA)
        known = {x[1] for x in con.execute('PRAGMA table_info(gate_ack)')}
        for key, kind in TIMING_COLUMNS.items():
            if key not in known:
                con.execute(f'ALTER TABLE gate_ack ADD COLUMN {key} {kind}')
        retained = RESUMABLE_ACKS.get(held) == ack and prep is not None
        con.execute('INSERT INTO gate_ack (request_id,acknowledgment,draft_sha256,hold_reason,'
                    'acknowledged_at,handler_to_ack_ns,backend_ns,held_draft,held_turn) '
                    'VALUES (?,?,?,?,?,?,?,?,?)',
                    (request_id, ack, draft_hash(draft), held, *timing,
                     draft if retained else None, prep['turn'] if retained else None))


def read_ack(con, request_id, *, include_draft=False):
    if not table(con, 'gate_ack'):
        return None
    columns = ('acknowledgment','draft_sha256','hold_reason','acknowledged_at',
               'handler_to_ack_ns','backend_ns','held_turn')
    if include_draft:
        columns += ('held_draft',)
    known = {x[1] for x in con.execute('PRAGMA table_info(gate_ack)')}
    selection = ','.join(key if key in known else 'NULL' for key in columns)
    row = con.execute(f'SELECT {selection} FROM gate_ack WHERE request_id=?',
                      (request_id,)).fetchone()
    return None if row is None else dict(zip(columns,row))


def review_row(con, request_id):
    if not table(con, 'gate_resume'):
        return None
    row = con.execute('SELECT draft_sha256,released_sha256,review_source,review_received_at,'
                      'resume_to_publish_attempt_ns FROM gate_resume WHERE request_id=?',
                      (request_id,)).fetchone()
    return None if row is None else dict(zip(
        ('draft_sha256','released_sha256','review_source','review_received_at','resume_to_publish_attempt_ns'),row))


def gate_status(space, request_id):
    # No record (for example an old or capture-off turn) is not a negative verdict.
    try:
        with db(space/'witness'/'host.db', mode='ro') as con, con:
            con.execute('BEGIN')
            state(con)
            row = read_ack(con, request_id)
    except (OSError, sqlite3.Error, ValueError):
        return {'receipt': 'UNAVAILABLE'}
    if row is None:
        return {'receipt': 'NOT_RECORDED'}
    actual = read_visible(space, request_id, request=True)
    with db(space/'visible.sqlite', mode='ro') as con:
        reviewed=review_row(con,request_id)
    if row['held_turn'] is None:
        del row['held_turn']
    return {'receipt': 'RECORDED', **row, 'review': reviewed,
            'gate_execution': 'NOT_RUN_BY_WRAPPER',
            'reviewed_draft': ('NOT_RECORDED' if reviewed is None else
                               'NOT_PUBLISHED' if actual is None else
                               'MATCH' if draft_hash(actual.text)==reviewed['released_sha256'] else 'MISMATCH'),
            'published_draft': ('NOT_PUBLISHED' if actual is None else
                                'MATCH' if draft_hash(actual.text) == row['draft_sha256'] else 'MISMATCH')}


class ResumeBlocked(ValueError):
    pass


def checked_hold(space, request_id):
    with db(space/'witness'/'host.db', mode='ro') as con, con:
        con.execute('BEGIN')
        enabled = state(con)
        row = read_ack(con, request_id, include_draft=True)
    if (row is None or RESUMABLE_ACKS.get(row['hold_reason']) != row['acknowledgment']
            or not isinstance(row['held_draft'], str)
            or type(row['held_turn']) is not int):
        raise ResumeBlocked('no resumable ACTIVE GATE hold')
    if draft_hash(row['held_draft']) != row['draft_sha256']:
        raise ResumeBlocked('held draft does not match acknowledgment')
    return row, enabled


def validate_hold(n, request_id, hold, *, reject_revised):
    prep = preparation(n,hold['held_turn'],request_id)
    events = n.history()
    n._replay(events)
    closes=[e for e in events if e.get('turn')==hold['held_turn']
            and e['kind'] in ('abort','finish')]
    if (len(closes)!=1 or closes[0]['kind']!='abort'
            or closes[0].get('reason')!=GATE_HOLD_REASON):
        raise ResumeBlocked('original turn is not closed as a gate hold')
    p = prep.get('criterion_projection', {})
    criterion = p.get('criterion_identity')
    if reject_revised and criterion is not None:
        # Replay above validates every transition. A begin declaration is
        # governing only if its turn finishes without a superseding finish
        # declaration. An abort preserves the previous governing criterion.
        preparations = {}
        for event in events:
            if event['kind']=='begin':
                preparations[event['turn']]=event
            elif event['kind']=='finish' and event['seq']>closes[0]['seq']:
                effective=(event if event.get('declaration',{}).get('status')!='NO_NEW_DECLARATION'
                           else preparations[event['turn']])
                other=effective.get('criterion_identity') or {}
                if (other.get('id')==criterion['id']
                        and (other.get('revision',0)>criterion['revision']
                             or other.get('relation')=='release')):
                    raise ResumeBlocked('governing criterion revised or released since the hold')
    return prep,closes[0]


def bind_resume(space, actual, held, review):
    # Separate retrospective action: never rewrite the original hold as live finish.
    ledger=space/'ledger.sqlite'
    if not ledger.is_file():
        raise ValueError('owned ledger missing; do not create replacement on retry')
    with closing(Notepad(ledger)) as n:
        p,a=validate_hold(n,actual.request_id,held,reject_revised=False)
        key={'request_id':actual.request_id,'reply_id':actual.reply_id,
             'draft_sha256':held['draft_sha256'],'released_sha256':review['released_sha256'],
             'hold_ref':a['seq']}
        result={'published_at':actual.sent_at,'visible_text':actual.text,
                'review_source':review['review_source'],
                'review_received_at':review['review_received_at'],
                'pairing':'LOCAL_HOST_READBACK','gate_execution':'NOT_RUN_BY_WRAPPER'}
        events=n.history()
        starts=[e for e in events if e['kind']=='action_start'
                and e['action']['name']==LOCAL_GATE_RESUME
                and (e['action']['target_preparation_ref']==p['seq']
                     or e['action']['arguments'].get('reply_id')==actual.reply_id)]
        if len(starts)>1 or (starts and (starts[0]['action']['arguments']!=key
                                       or starts[0]['action']['target_preparation_ref']!=p['seq'])):
            raise ValueError('ambiguous retrospective binding')
        ref=starts[0]['seq'] if starts else n.import_action_start(p['seq'],LOCAL_GATE_RESUME,key)
        saved=[e for e in n.history()
               if e['kind']=='action_result' and e['action']['start_ref']==ref]
        if len(saved)>1 or (saved and (saved[0]['action']['result']!=result
                                      or saved[0]['action']['status']!='RETURNED')):
            raise ValueError('retrospective result conflicts with published reply')
        return saved[0]['seq'] if saved else n.import_action_result(ref,'RETURNED',result)


def resume(space, args):
    with serial(space):
        started=perf_counter_ns()
        received=utc_now()
        startup=reconcile_owned(space)
        held,enabled=checked_hold(space,args.id)
        if args.draft_sha256!=held['draft_sha256'] or not args.review_source.strip() or len(args.review_source)>512:
            raise ResumeBlocked('review source and exact held digest required')
        if (args.reviewed_draft is None)!=(args.reviewed_sha256 is None):
            raise ResumeBlocked('replacement requires both reviewed draft file and its reviewed digest')
        release=held['held_draft'] if args.reviewed_draft is None else args.reviewed_draft.read_bytes().decode('utf-8')
        if not release.strip() or (args.reviewed_sha256 is not None and args.reviewed_sha256!=draft_hash(release)):
            raise ResumeBlocked('replacement differs from the reviewed digest')
        expected={'draft_sha256':held['draft_sha256'],'released_sha256':draft_hash(release),
                  'review_source':args.review_source}
        prior=read_visible(space,args.id,request=True)
        recovery=None
        if prior is None and enabled==(True,True):
            recovery=park_interrupted_turn(space,args.id,startup,resume_hold=True)
        if prior is not None:
            with db(space/'visible.sqlite',mode='ro') as con:
                review=review_row(con,args.id)
            if (review is None or any(review[k]!=v for k,v in expected.items())
                    or prior.text!=release):
                raise ResumeBlocked('existing publication does not match this review')
            actual=prior
        else:
            if enabled!=(True,True):
                raise ResumeBlocked('resume requires capture on')
            with closing(Notepad(space/'ledger.sqlite',readonly=True)) as n:
                validate_hold(n,args.id,held,reject_revised=True)
            with db(space/'visible.sqlite',mode='rw') as con,con:
                con.execute('BEGIN IMMEDIATE')
                con.execute(RESUME_SCHEMA)
                rid=uuid.uuid4().hex
                con.execute('INSERT INTO reply VALUES (?,?,?,?)',
                            (args.id,rid,release,utc_now()))
                con.execute('INSERT INTO gate_resume VALUES (?,?,?,?,?,?)',
                            (args.id,held['draft_sha256'],draft_hash(release),args.review_source,received,
                             perf_counter_ns()-started))
                review=review_row(con,args.id)
            actual=read_visible(space,rid)
            if actual is None or actual.request_id!=args.id or actual.text!=release:
                return {'status':'PUBLISHED_READBACK_UNVERIFIED','reply_id':rid,
                        'startup_reconciliation':startup,'restart_recovery':recovery,
                        'capture_reconciliation':reconcile_owned(space,args.id)}
        # Do not write new evidence on a retry after capture is disabled.
        ref=None
        if enabled==(True,True):
            try:
                ref=bind_resume(space,actual,held,review)
            except (OSError,sqlite3.Error,ValueError,TypeError,KeyError):
                pass
        return {'status':'ALREADY_RESUMED' if prior is not None else 'RESUMED',
                'request_id':args.id,'reply_id':actual.reply_id,'text':actual.text,
                'readback':'MATCH','review':'CALLER_ATTESTED',
                'gate_execution':'NOT_RUN_BY_WRAPPER',
                'retrospective_ref':ref,'capture':'RETROSPECTIVE' if ref else 'UNVERIFIED',
                'startup_reconciliation':startup,'restart_recovery':recovery,
                'capture_reconciliation':reconcile_owned(space,args.id)}



def latest_admission(space):
    with db(space/'visible.sqlite',mode='ro') as con:
        if not table(con,'request_admission'):
            return None
        row=con.execute('SELECT request_id,capture_mode FROM request_admission ORDER BY seq DESC LIMIT 1').fetchone()
        return row


def reconcile_owned(space, request=None):
    # Called only while the application's serial lock is held. Do not
    # introduce another state store; derive these observations from the two
    # original sources. An unavailable audit never blocks publication.
    try:
        if request is None:
            latest=latest_admission(space)
            if latest is None:
                return {'status':'NO_ADMISSION'}
            request=latest[0]
        report=audit(space/'ledger.sqlite',None,600,
                     owned_window=(space/'visible.sqlite',request,request))
        return {'status':report['completeness']['status'],
                'request_id':request,'ledger_status':report.get('ledger_status'),
                'outcomes':report.get('owned_capture_outcomes'),
                'turn':next(iter(report['turns']),None)}
    except (OSError,sqlite3.Error,ValueError,TypeError,KeyError,AttributeError):
        return {'status':'UNKNOWN','request_id':request}


def park_interrupted_turn(space, incoming, startup, *, resume_hold=False):
    # Only a dedicated, serial host may close its own interrupted preparation.
    # Never infer a finish or a readback receipt, and never touch an unrelated
    # preparation or an off/unknown admission. Preserve a verified review
    # hold rather than treating it as a generic interruption.
    key=None
    try:
        ledger=space/'ledger.sqlite'
        if not ledger.is_file():
            return None
        with closing(Notepad(ledger,readonly=True)) as n:
            current=n.state()
            if not current['pending']:
                return None
            prep=preparation(n,current['turn'],pending=True)
            key=prep['packet']['context'][0]['id']
            if (key==incoming)!=resume_hold:
                return None
        # An opt-out or another admission may have intervened since the
        # interruption. Select the exact pending request, not merely latest.
        with db(space/'visible.sqlite',mode='ro') as con:
            if not table(con,'request_admission'):
                return None
            mode=con.execute('SELECT capture_mode FROM request_admission WHERE request_id=?',(key,)).fetchone()
        if mode!=('on',):
            return None
        observed=startup if startup.get('request_id')==key else reconcile_owned(space,key)
        if observed.get('status')!='LOCAL_HOST_RANGE_VERIFIED' or observed.get('ledger_status')!='VERIFIED':
            return None
        turn=observed.get('turn') or {}
        if turn.get('result')!='PREPARED_PENDING':
            return None
        published=turn.get('pairing')=='HOST_LINK'
        if not published and (turn.get('pairing')!='UNKNOWN'
                              or turn.get('host_capture_outcome')!='NOT_PUBLISHED'):
            return None
        with db(space/'witness'/'host.db',mode='ro') as con:
            state(con)
            if con.execute('SELECT settled FROM seen WHERE id=?',(key,)).fetchone()!=(0,):
                return None
            ack=read_ack(con,key,include_draft=True)
        if (read_visible(space,key,request=True) is not None)!=published:
            return None
        # The same dedicated host recorded this acknowledgment before deciding
        # whether to publish. Preserve the exact verified resumable hold.
        recorded_hold=ack is not None and ack['hold_reason'] in (
            'ACTIVE_GATE_NEEDED','ACK_MISSING','CRITERION_UNVERIFIED','PREPARATION_UNVERIFIED')
        resumable=(not published and recorded_hold and
                   RESUMABLE_ACKS.get(ack['hold_reason'])==ack['acknowledgment']
                   and type(ack['held_turn']) is int and ack['held_turn']==prep['turn']
                   and isinstance(ack['held_draft'],str)
                   and draft_hash(ack['held_draft'])==ack['draft_sha256'])
        if resume_hold and not resumable:
            return None
        if published and recorded_hold:
            return None
        if recorded_hold and ack['hold_reason'] in RESUMABLE_ACKS and not resumable:
            return None
        if recorded_hold:
            reason=GATE_HOLD_REASON
            status='PARKED_INTERRUPTED_GATE_HOLD'
        elif published:
            reason='Host restart: published reply, interrupted capture; no verified closure'
            status='PARKED_INTERRUPTED_PUBLICATION'
        else:
            reason='Host restart: publication absent, interrupted preparation; external effects unknown'
            status='PARKED_INTERRUPTED_UNPUBLISHED'
        ledger=space/'ledger.sqlite'
        if not ledger.is_file():
            return None
        with closing(Notepad(ledger)) as n:
            n._replay(n.history())
            current=n.state()
            if not current['pending']:
                return None
            prep=preparation(n,current['turn'],key,pending=True)
            if prep['seq']!=turn.get('event_ref'):
                return None
            n.abort(current['turn'],reason)
        return {'status':status,'request_id':key,
                'observation':reconcile_owned(space,key)}
    except (OSError,sqlite3.Error,ValueError,TypeError,KeyError,AttributeError):
        return {'status':'PARK_UNVERIFIED','request_id':key}


def admit_request(space, request_id, mode):
    # App metadata, never a Tracer/witness write. It tracks a request even
    # when no reply publishes or capture is off. No prompt text.
    with db(space/'visible.sqlite',mode='rw') as con,con:
        con.execute('BEGIN IMMEDIATE')
        con.execute(ADMISSION_SCHEMA)
        prior=con.execute('SELECT capture_mode FROM request_admission WHERE request_id=?',
                          (request_id,)).fetchone()
        if prior is None:
            con.execute('INSERT INTO request_admission (request_id,received_at,capture_mode) VALUES (?,?,?)',
                        (request_id,utc_now(),mode))
        elif prior[0]!=mode:
            raise ValueError('request already admitted under a different capture mode')


def submit(space, args):
    if not args.backend:
        raise ValueError('give a local backend command after --backend')
    if not args.id.strip() or len(args.id)>512:
        raise ValueError('valid request ID required before admission')
    text = args.text if args.text is not None else sys.stdin.read()
    with serial(space):
        started=perf_counter_ns()
        startup = reconcile_owned(space)
        previous = read_visible(space, args.id, request=True)
        if previous is not None:
            return {'status':'ALREADY_PUBLISHED', 'reply_id':previous.reply_id,
                    'text':previous.text, 'capture':'NOT_RECHECKED',
                    'gate_check':gate_status(space,args.id),
                    'startup_reconciliation':startup,
                    'capture_reconciliation':reconcile_owned(space,args.id)}

        pending_ack = {}
        token_status = 'NOT_RECORDED'
        meter = None
        observation = {'acknowledgment': 'NOT_REQUESTED', 'receipt': 'NOT_RECORDED',
                       'gate_execution': 'NOT_RUN_BY_WRAPPER'}

        def generate(prompt, correction, projection):
            nonlocal token_status, meter
            # Only an explicit declaration or continuation may pull a prior
            # criterion into this acknowledgment. A new task starts with its request.
            scoped = projection if args.criterion is not None or args.continue_ref is not None else None
            criterion = scoped.get('criterion') if scoped else None
            pending_ack.update(value='MISSING',
                               unavailable=args.continue_ref is not None and criterion is None)
            payload = {'text':prompt, 'correction':correction,
                       'gate_check': {'instruction': ACK_PROMPT,
                                      'criterion': criterion if criterion is not None else args.criterion,
                                      'criterion_identity': scoped.get('criterion_identity') if scoped else None,
                                      'criterion_provenance': scoped.get('criterion_provenance') if scoped else None,
                                      'criterion_unavailable': pending_ack['unavailable'],
                                      'reply_format': args.backend_output}}
            wire=json.dumps(payload)
            invocation=uuid.uuid4().hex
            input_measurement=None
            def observe(state, stdout=None, usage=None):
                nonlocal token_status, meter, input_measurement
                if not (available and should_enable):
                    return
                try:
                    if meter is None:
                        meter=Meter(args.token_encoding)
                    if input_measurement is None:
                        input_measurement=meter.count(wire)
                    receipt=host_receipt(meter,args.id,invocation,wire,stdout,usage,args.model_mode,state,
                                         input_measurement=input_measurement)
                    store_host_receipt(space/'visible.sqlite',receipt)
                    token_status='RECORDED'
                except (OSError,ValueError,TypeError,sqlite3.Error):
                    token_status='UNAVAILABLE'
            observe('STARTED')
            before_backend=perf_counter_ns()
            try:
                # Capture bytes before decoding either stream. Diagnostic stderr
                # is not the reply and cannot invalidate valid stdout.
                result = subprocess.run(args.backend, input=wire.encode('utf-8'),
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                        check=True, timeout=60)
            except (subprocess.SubprocessError,OSError) as exc:
                output=getattr(exc,'stdout',None)
                observe('FAILED',output if isinstance(output,(str,bytes)) else None)
                raise
            pending_ack['backend_ns']=perf_counter_ns()-before_backend
            try:
                # Preserve the previous text-mode reply newline semantics.
                stdout=result.stdout.decode('utf-8').replace('\r\n','\n').replace('\r','\n')
            except UnicodeDecodeError:
                observe('FAILED',result.stdout)
                raise
            # Adapter usage is an explicit report, not proof of model execution.
            usage=None
            if args.backend_output=='ack-v1':
                try:
                    decoded=json.loads(stdout)
                    if isinstance(decoded,dict): usage=decoded.get('usage')
                except ValueError:
                    pass
            observe('RETURNED',result.stdout,usage)
            if not stdout:
                raise ValueError('backend returned no text')
            if args.backend_output == 'text':
                return stdout
            response = json.loads(stdout)
            if not isinstance(response, dict) or not isinstance(response.get('text'), str) or not response['text'].strip():
                raise ValueError('ack-v1 backend must return a reply text separate from the ack')
            if response.get('gate_ack') in ACKS:
                pending_ack['value'] = response['gate_ack']
            return response['text']

        def before_send(draft, witnessed, prep):
            ack = pending_ack['value']
            # Every new publication through this owned host must follow the
            # prepared, acknowledged path. Suspension never bypasses it.
            reason = ('CAPTURE_MODE_UNVERIFIED' if not available else
                      'PREPARATION_UNVERIFIED' if not witnessed or prep is None else
                      'CRITERION_UNVERIFIED' if pending_ack['unavailable'] else
                      'ACTIVE_GATE_NEEDED' if ack == 'NEEDED' else
                      'ACK_MISSING' if ack == 'MISSING' else None)
            timing=(utc_now(),perf_counter_ns()-started,pending_ack['backend_ns'])
            observation.update(acknowledgment=ack, hold_reason=reason,
                               acknowledged_at=timing[0],handler_to_ack_ns=timing[1],backend_ns=timing[2])
            if witnessed:
                try:
                    record_gate_ack(space,args.id,ack,reason,draft,timing,prep)
                    # Read the committed witness independently before release.
                    with db(space/'witness'/'host.db', mode='ro') as con:
                        saved = read_ack(con, args.id)
                    if (saved is None or saved['acknowledgment'] != ack
                            or saved['draft_sha256'] != draft_hash(draft)
                            or saved['hold_reason'] != reason
                            or saved['acknowledged_at'] != timing[0]):
                        raise ValueError('acknowledgment receipt readback mismatch')
                    observation['receipt'] = 'RECORDED'
                except (OSError, ValueError, sqlite3.Error):
                    observation['receipt'] = 'UNAVAILABLE'
                    if reason is None:
                        reason = 'ACK_RECEIPT_UNAVAILABLE'
                        observation['hold_reason'] = reason
            return reason is None

        def send(draft):
            rid = uuid.uuid4().hex
            stamp = datetime.now(timezone.utc).isoformat()
            with db(space/'visible.sqlite', mode='rw') as con, con:
                con.execute('INSERT INTO reply VALUES (?,?,?,?)', (args.id,rid,draft,stamp))
            # The committed row, not the draft, is what the readback consumes.
            return rid

        try:
            default, current = change_capture(space)
            should_enable = default
            if should_enable and not current:
                # Recover the effective mode of a legacy interrupted override.
                change_capture(space, turn=True)
            available = True
        except (OSError, ValueError, sqlite3.Error):
            # Never capture or publish if we cannot verify the mode.
            default = should_enable = available = False
        result = None
        recovery = None
        if available and should_enable:
            recovery=park_interrupted_turn(space,args.id,startup)
        admit_request(space,args.id,('on' if should_enable else 'off') if available else 'unknown')
        if not available or not should_enable:
            # Pausing automation stops the publication path before invoking
            # the backend; do not force capture or create a bypass.
            reason = 'AUTOMATION_SUSPENDED' if available else 'CAPTURE_MODE_UNVERIFIED'
            observation['hold_reason'] = reason
            result = {'status':'HELD','pre_reply':reason}
        else:
            result = hooks(space, enabled=True).handle(
                args.id,text,generate=generate,send=send,
                read_visible=lambda rid: read_visible(space,rid),
                criterion=args.criterion,continue_ref=args.continue_ref,
                catalog=args.catalog,key=args.key,require_correction=args.require_correction,
                with_projection=True,before_send=before_send)
        result['gate_check'] = observation
        result['token_accounting'] = token_status
        result['automation'] = ('on' if should_enable else 'off') if available else 'unknown'
        if not available:
            if result['status'] == 'OFF':
                result['status'] = 'UNKNOWN_WITNESS'
            elif result['status'] == 'HELD':
                result['pre_reply'] = 'UNKNOWN_WITNESS'

        persisted = None
        if result.get('reply_id'):
            persisted = read_visible(space,result['reply_id'])
            if persisted is not None:
                result['text'] = persisted.text
        if should_enable:
            try:
                host=space/'witness'/'host.db'
                with db(host,mode='ro') as con:
                    witnessed=con.execute('SELECT 1 FROM seen WHERE id=?',(args.id,)).fetchone() is not None
                result['evidence_index']=snapshot(space/'ledger.sqlite',args.id,
                                                  local_reply=persisted,witnessed=witnessed)
            except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
                result['evidence_index']={'status':'UNAVAILABLE'}
        result['startup_reconciliation']=startup
        result['restart_recovery']=recovery
        result['capture_reconciliation']=reconcile_owned(space,args.id)
        return result


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    commands = parser.add_subparsers(dest='cmd', required=True)
    commands.add_parser('init')
    commands.add_parser('report')
    coverage = commands.add_parser('coverage', help='reconcile a bounded host-owned request range')
    coverage.add_argument('--first', required=True)
    coverage.add_argument('--last', required=True)
    control = commands.add_parser('automation', help='inspect or set the local operating/suspended default')
    control.add_argument('setting', choices=['status','on'])
    read = commands.add_parser('read')
    read.add_argument('--id', required=True)
    gate = commands.add_parser('gate-status', help='read the pre-send acknowledgment evidence')
    gate.add_argument('--id', required=True)
    held = commands.add_parser('held-draft', help='read exact local draft for gate review')
    held.add_argument('--id', required=True)
    reconsider = commands.add_parser('resume', help='publish exact held draft after caller-attested review')
    reconsider.add_argument('--id', required=True)
    reconsider.add_argument('--draft-sha256', required=True)
    reconsider.add_argument('--review-source', required=True)
    reconsider.add_argument('--reviewed-draft', type=Path)
    reconsider.add_argument('--reviewed-sha256')
    send = commands.add_parser('send')
    send.add_argument('--id', required=True)
    send.add_argument('--text', help='or read request from stdin')
    mode = send.add_mutually_exclusive_group()
    mode.add_argument('--criterion')
    mode.add_argument('--continue-ref', type=int)
    send.add_argument('--catalog', type=Path)
    send.add_argument('--key')
    send.add_argument('--require-correction', action='store_true')
    send.add_argument('--automation', choices=['on'],
                      help='compatibility; use automation on to enable a legacy paused host')
    send.add_argument('--token-encoding', default=os.environ.get('TRACER_TOKEN_ENCODING',DEFAULT_ENCODING),
                      help='local cached reference tokenizer (no download in the request path)')
    send.add_argument('--model-mode', help='operator-observed model/reasoning setting, not inferred')
    send.add_argument('--backend-output', choices=['text','ack-v1'], default='ack-v1')
    send.add_argument('--consequential', action='store_true', help='compatibility flag; acknowledgment is required for every publication')
    send.add_argument('--backend', nargs=argparse.REMAINDER)
    args=parser.parse_args()
    space=args.workspace.resolve()
    try:
        if args.cmd=='init':
            initialize(space)
            result={'status':'READY'}
        elif args.cmd=='report':
            with serial(space):
                result=hooks(space).report()
                result['startup_reconciliation']=reconcile_owned(space)
        elif args.cmd=='coverage':
            # Serialize with send/resume so publication and capture cannot
            # advance between reading the host and reading the ledger.
            with serial(space):
                result=audit(space/'ledger.sqlite',None,600,
                             owned_window=(space/'visible.sqlite',args.first,args.last))
        elif args.cmd=='automation':
            with serial(space):
                chosen = None if args.setting=='status' else args.setting=='on'
                default, effective = change_capture(space, default=chosen)
                result={'default':'on' if default else 'off',
                        'last_recorded_mode':'on' if effective else 'off'}
        elif args.cmd=='held-draft':
            row,_=checked_hold(space,args.id)
            result={'status':'HELD_DRAFT','request_id':args.id,
                    'text':row['held_draft'],'draft_sha256':row['draft_sha256']}
        elif args.cmd=='resume':
            result=resume(space,args)
        elif args.cmd=='gate-status':
            result=gate_status(space,args.id)
        elif args.cmd=='read':
            v=read_visible(space,args.id,request=True)
            result={'status':'NOT_PUBLISHED'} if v is None else {'status':'PUBLISHED', **vars(v)}
        else:
            result=submit(space,args)
    except ResumeBlocked as exc:
        print(json.dumps({'status':'RESUME_BLOCKED','reason':str(exc)}),file=sys.stderr)
        return 1
    except (OSError, ValueError, subprocess.SubprocessError, sqlite3.Error) as exc:
        # No backend stderr or submitted text in diagnostics.
        print(json.dumps({'status': 'NOT_COMPLETED', 'error_type':type(exc).__name__}),
              file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
