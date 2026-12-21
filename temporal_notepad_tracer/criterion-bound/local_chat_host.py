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
import uuid

from owned_chat_hooks import ChatHooks, ROOT, VisibleReply

from turn_collector import snapshot

RUN = 'local-chat-host'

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
    "Before finalizing: does this proposed reply or action answer the current "
    "request under its governing criterion? Return NOT_NEEDED if clear, "
    "otherwise NEEDED. An explicit new request is not itself drift. "
    "Report acknowledgment separately from reply text; do not claim a gate run."
)
ACKS = ("NOT_NEEDED", "NEEDED")
ACK_SCHEMA = """CREATE TABLE IF NOT EXISTS gate_ack (
    request_id TEXT PRIMARY KEY REFERENCES seen(id),
    acknowledgment TEXT NOT NULL CHECK(acknowledgment IN ('NOT_NEEDED','NEEDED','MISSING')),
    draft_sha256 TEXT NOT NULL,
    hold_reason TEXT
)"""


def draft_hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def record_gate_ack(space, request_id, ack, held, draft):
    with db(space/'witness'/'host.db', mode='rw') as con, con:
        con.execute('BEGIN IMMEDIATE')
        _, active = state(con)
        witnessed = con.execute('SELECT 1 FROM seen WHERE id=? AND epoch='
                                '(SELECT max(seq) FROM mode)', (request_id,)).fetchone()
        if not active or witnessed is None:
            raise ValueError('no current capture witness for acknowledgment')
        con.execute(ACK_SCHEMA)
        con.execute('INSERT INTO gate_ack VALUES (?,?,?,?)',
                    (request_id, ack, draft_hash(draft), held))


def gate_status(space, request_id):
    # No record (for example an old or capture-off turn) is not a negative verdict.
    try:
        with db(space/'witness'/'host.db', mode='ro') as con, con:
            con.execute('BEGIN')
            state(con)
            exists = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                                 "AND name='gate_ack'").fetchone()
            row = (con.execute('SELECT acknowledgment,draft_sha256,hold_reason '
                               'FROM gate_ack WHERE request_id=?', (request_id,)).fetchone()
                   if exists else None)
    except (OSError, sqlite3.Error, ValueError):
        return {'receipt': 'UNAVAILABLE'}
    if row is None:
        return {'receipt': 'NOT_RECORDED'}
    actual = read_visible(space, request_id, request=True)
    return {'receipt': 'RECORDED', 'acknowledgment': row[0], 'hold_reason': row[2],
            'gate_execution': 'NOT_RUN_BY_WRAPPER',
            'published_draft': ('NOT_PUBLISHED' if actual is None else
                                'MATCH' if draft_hash(actual.text) == row[1] else 'MISMATCH')}


def submit(space, args):
    if not args.backend:
        raise ValueError('give a local backend command after --backend')
    text = args.text if args.text is not None else sys.stdin.read()
    with serial(space):
        previous = read_visible(space, args.id, request=True)
        if previous is not None:
            return {'status':'ALREADY_PUBLISHED', 'reply_id':previous.reply_id,
                    'text':previous.text, 'capture':'NOT_RECHECKED',
                    'gate_check':gate_status(space,args.id)}

        pending_ack = {}
        observation = {'acknowledgment': 'NOT_REQUESTED', 'receipt': 'NOT_RECORDED',
                       'gate_execution': 'NOT_RUN_BY_WRAPPER'}

        def generate(prompt, correction, projection):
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
                                      'criterion_unavailable': pending_ack['unavailable'],
                                      'reply_format': args.backend_output}}
            result = subprocess.run(args.backend, input=json.dumps(payload), text=True,
                                    encoding='utf-8', stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, check=True, timeout=60)
            if not result.stdout:
                raise ValueError('backend returned no text')
            if args.backend_output == 'text':
                return result.stdout
            response = json.loads(result.stdout)
            if not isinstance(response, dict) or not isinstance(response.get('text'), str) or not response['text'].strip():
                raise ValueError('ack-v1 backend must return a reply text separate from the ack')
            if response.get('gate_ack') in ACKS:
                pending_ack['value'] = response['gate_ack']
            return response['text']

        def before_send(draft, witnessed):
            ack = pending_ack['value']
            reason = ('CRITERION_UNVERIFIED' if pending_ack['unavailable'] else
                      'ACTIVE_GATE_NEEDED' if ack == 'NEEDED' else
                      'ACK_MISSING' if args.consequential and ack == 'MISSING' else None)
            observation.update(acknowledgment=ack, hold_reason=reason)
            if witnessed:
                try:
                    record_gate_ack(space,args.id,ack,reason,draft)
                    observation['receipt'] = 'RECORDED'
                except (OSError, ValueError, sqlite3.Error):
                    observation['receipt'] = 'UNAVAILABLE'
            return reason is None

        def send(draft):
            rid = uuid.uuid4().hex
            stamp = datetime.now(timezone.utc).isoformat()
            with db(space/'visible.sqlite', mode='rw') as con, con:
                con.execute('INSERT INTO reply VALUES (?,?,?,?)', (args.id,rid,draft,stamp))
            # The committed row, not the draft, is what the readback consumes.
            return rid

        requested = None if args.automation is None else args.automation == 'on'
        try:
            default, current = change_capture(space)
            should_enable = default if requested is None else requested
            if should_enable != current:
                change_capture(space, turn=should_enable)
            available = True
        except (OSError, ValueError, sqlite3.Error):
            # Never capture if we cannot verify the mode. Ordinary chat can proceed.
            default = should_enable = available = False
        result = None
        try:
            result = hooks(space, enabled=should_enable).handle(
                args.id,text,generate=generate,send=send,
                read_visible=lambda rid: read_visible(space,rid),
                criterion=args.criterion,continue_ref=args.continue_ref,
                catalog=args.catalog,key=args.key,require_correction=args.require_correction,
                with_projection=True,before_send=before_send)
            result['gate_check'] = observation
            result['automation'] = ('on' if should_enable else 'off') if available else 'unknown'
            if not available:
                if result['status'] == 'OFF':
                    result['status'] = 'UNKNOWN_WITNESS'
                elif result['status'] == 'HELD':
                    result['pre_reply'] = 'UNKNOWN_WITNESS'
        finally:
            if available and should_enable != default:
                try:
                    change_capture(space, turn=default)
                except (OSError, ValueError, sqlite3.Error):
                    # Default remains intact; the next call repairs the effective mode.
                    # Never turn a published reply into a retry because restoration failed.
                    if result is not None:
                        result['mode_restore'] = 'UNVERIFIED'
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
        return result


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    commands = parser.add_subparsers(dest='cmd', required=True)
    commands.add_parser('init')
    commands.add_parser('report')
    control = commands.add_parser('automation', help='inspect or set the local capture default')
    control.add_argument('setting', choices=['status','on','off'])
    read = commands.add_parser('read')
    read.add_argument('--id', required=True)
    gate = commands.add_parser('gate-status', help='read the pre-send acknowledgment evidence')
    gate.add_argument('--id', required=True)
    send = commands.add_parser('send')
    send.add_argument('--id', required=True)
    send.add_argument('--text', help='or read request from stdin')
    mode = send.add_mutually_exclusive_group()
    mode.add_argument('--criterion')
    mode.add_argument('--continue-ref', type=int)
    send.add_argument('--catalog', type=Path)
    send.add_argument('--key')
    send.add_argument('--require-correction', action='store_true')
    switch = send.add_mutually_exclusive_group()
    switch.add_argument('--automation', choices=['on','off'], help='override for this turn')
    switch.add_argument('--off', dest='automation', action='store_const', const='off',
                        help='alias for --automation off')
    send.add_argument('--backend-output', choices=['text','ack-v1'], default='text')
    send.add_argument('--consequential', action='store_true', help='hold when the required acknowledgment is missing')
    send.add_argument('--backend', nargs=argparse.REMAINDER)
    args=parser.parse_args()
    space=args.workspace.resolve()
    try:
        if args.cmd=='init':
            initialize(space)
            result={'status':'READY'}
        elif args.cmd=='report':
            result=hooks(space).report()
        elif args.cmd=='automation':
            with serial(space):
                chosen = None if args.setting=='status' else args.setting=='on'
                default, effective = change_capture(space, default=chosen)
                result={'default':'on' if default else 'off',
                        'last_recorded_mode':'on' if effective else 'off'}
        elif args.cmd=='gate-status':
            result=gate_status(space,args.id)
        elif args.cmd=='read':
            v=read_visible(space,args.id,request=True)
            result={'status':'NOT_PUBLISHED'} if v is None else {'status':'PUBLISHED', **vars(v)}
        else:
            result=submit(space,args)
    except (OSError, ValueError, subprocess.SubprocessError, sqlite3.Error) as exc:
        # No backend stderr or submitted text in diagnostics.
        print(json.dumps({'status': 'NOT_COMPLETED', 'error_type':type(exc).__name__}),
              file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
