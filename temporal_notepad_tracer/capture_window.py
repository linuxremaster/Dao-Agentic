"""Read-only coverage audit for a bounded, independently observed host window."""
import argparse
from collections import Counter, defaultdict
from contextlib import closing
import fcntl
import json
from pathlib import Path
import sqlite3

from chat_feedback import Notepad, bindings, require, sha, timestamp
from notepad import decode_json
import evidence_authority as authority
from turn_collector import LOCAL_GATE_RESUME, RECOVERY_ACTION

SCHEMA = 'tracer-host-window/v1'
PAIRINGS = ('HOST_LINK','ORDER_REVIEWED','UNKNOWN','OPTED_OUT')
COUNTS = ('TURN_WINDOW_MATCH','MATCH_TIMING_UNKNOWN','RETROSPECTIVE',
          'DIFFERENT_REPLY','PREPARED_PENDING','PREPARED_ABORTED','PREPARED_UNVERIFIED',
          'NOT_FOUND','PUBLISHED_BODY_MISMATCH','UNKNOWN')


def identifier(value):
    return isinstance(value,str) and bool(value.strip()) and len(value)<=512


def validate(doc):
    require(isinstance(doc,dict) and set(doc)=={'schema','source','bounded_complete','turns'}
            and doc['schema']==SCHEMA and identifier(doc['source'])
            and type(doc['bounded_complete']) is bool and isinstance(doc['turns'],list)
            and 0<len(doc['turns'])<=100,'invalid bounded host window')
    reqs=set()
    reps=set()
    prior=None
    for row in doc['turns']:
        require(isinstance(row,dict) and set(row)=={'request_id','request_at','reply_id','reply_at','pairing'},
                'turn must contain only the specified metadata')
        request,reply,pairing=row['request_id'],row['reply_id'],row['pairing']
        a,b=timestamp(row['request_at']),timestamp(row['reply_at'])
        require(identifier(request) and request not in reqs and request not in reps
                and a is not None and (prior is None or a>=prior) and pairing in PAIRINGS,
                'invalid, repeated or out-of-order request')
        prior=a;reqs.add(request)
        if pairing in PAIRINGS[:2]:
            require(identifier(reply) and reply not in reps and reply not in reqs
                    and b is not None and b>=a,'invalid or repeated substantive reply')
            reps.add(reply)
        else:
            require(reply is None and b is None,'unknown or opted-out turn cannot certify a reply')


def records(ledger):
    with closing(Notepad(ledger,readonly=True)) as n:
        n.db.execute('BEGIN')
        events=n.history()
        n._replay(events)
    finish={e['turn']:e for e in events if e['kind']=='finish'}
    results={e['action']['start_ref']:e for e in events if e['kind']=='action_result'}
    closures={e['turn']:e for e in events if e['kind'] in ('finish','abort')}
    preparations=defaultdict(list)
    for event in events:
        if event['kind']!='begin':
            continue
        blocks=event['packet']['context']
        if blocks and blocks[0].get('role')=='user' and identifier(blocks[0].get('id')):
            preparations[blocks[0]['id']].append((event,closures.get(event['turn'])))
    active=defaultdict(list)
    retrospective=defaultdict(list)
    reply_owners=defaultdict(set)
    claims=authority.occurrence_claims(events)
    # Closure observations can defeat ownership but cannot add a match.
    for c in claims + authority.observed_closures(events):
        reply_owners[c['reply_id']].add(c['request_id'])
    for c in claims:
        e,res=c['start'],c['result']
        if e['action']['name']!=authority.RECEIPT:continue
        a=e['action']; x=a['arguments']; ref=a['target_preparation_ref']
        prep=events[ref-1]
        blocks=prep['packet']['context']
        if not blocks:continue
        block=blocks[0]
        req,rep=x.get('request_id'),x.get('reply_id')
        if not identifier(req) or not identifier(rep) or block.get('id')!=req or block.get('role')!='user':
            continue
        f=finish.get(prep['turn'])
        r=res['action'] if res else {}
        out=r.get('result',{})
        h=x.get('body_sha256')
        qualified=authority.receipt(events,prep,rep,f['response'] if f else None)
        verified=qualified['status']=='COMPLETE'
        if verified:
            out={**out,'observation_time_status':authority.timing(qualified)['status']}
        active[req].append((rep,prep,e,res,f,out,verified))
    for c in claims:
        e,res=c['start'],c['result']
        a=e['action']
        if a['name'] not in (RECOVERY_ACTION,LOCAL_GATE_RESUME):
            continue
        x=a['arguments']
        if not isinstance(x,dict):continue
        req,rep=x.get('request_id'),x.get('reply_id')
        res=results.get(e['seq'])
        out=res['action'].get('result',{}) if res else {}
        if not (identifier(req) and identifier(rep) and res and res['action']['status']=='RETURNED'
                and isinstance(out,dict) and isinstance(out.get('visible_text'),str)):
            continue
        prep=events[a['target_preparation_ref']-1]
        blocks=prep['packet']['context']
        if not blocks:continue
        block=blocks[0]
        h=x.get('released_sha256') if a['name']==LOCAL_GATE_RESUME else x.get('body_sha256')
        if authority.recovery(events,prep,e,res)['status']=='QUALIFIED':
            # Compatible partial capture and recovery describe one occurrence.
            active[req]=[m for m in active[req] if m[0]!=rep]
            retrospective[req].append((rep,res['seq'],h))
    return active,retrospective,reply_owners,preparations,events[-1]['seq'] if events else None


def classify(row, matches, recoveries, owners, prepared, grace, *, host_body=None):
    req,rep=row['request_id'],row['reply_id']
    if row['pairing']=='OPTED_OUT':
        return 'OPTED_OUT',None
    if row['pairing']=='UNKNOWN':
        return preparation_status(prepared,unknown_if_absent=True)
    exact=[m for m in matches if m[0]==rep]
    retro=[r for r in recoveries if r[0]==rep]
    if len(matches)>1 or len(recoveries)>1 or (exact and retro) or owners.get(rep,set())-{req}:
        return 'UNKNOWN',None
    if retro:
        if host_body is not None and host_body!=retro[0][2]:
            return 'PUBLISHED_BODY_MISMATCH',None
        return 'RETROSPECTIVE',retro[0][1]
    if not exact:
        if any(m[-1] for m in matches) or recoveries:
            return 'DIFFERENT_REPLY',None
        return preparation_status(prepared,unknown_if_absent=bool(matches))
    _,prep,start,res,finish,out,verified=exact[0]
    if not verified:
        return 'UNKNOWN',None
    if host_body is not None and host_body!=sha(finish['response']):
        return 'PUBLISHED_BODY_MISMATCH',None
    anchor=finish['seq']
    if out.get('observation_time_status') in ('CONFLICT','UNVERIFIED'):
        return 'MATCH_TIMING_UNKNOWN',anchor
    req_time=timestamp(row['request_at'])
    reply_time=timestamp(row['reply_at'])
    prior=timestamp(prep.get('time'))
    stamps=tuple(timestamp(e.get('time')) for e in (start,res,finish))
    host=timestamp(out.get('host_sent_at'))
    if host is not None and host!=reply_time:
        return 'UNKNOWN',None
    if (authority.receipt_order(prep,start,res,finish,host) is None
            and req_time<=prior
            and (stamps[2]-reply_time).total_seconds()<=grace):
        return 'TURN_WINDOW_MATCH',anchor
    return 'MATCH_TIMING_UNKNOWN',anchor


def preparation_status(prepared, *, unknown_if_absent=False):
    if not prepared:
        return ('UNKNOWN' if unknown_if_absent else 'NOT_FOUND'),None
    if len(prepared)!=1:
        return 'UNKNOWN',None
    initial,close=prepared[0]
    if close is None:
        return 'PREPARED_PENDING',initial['seq']
    return ('PREPARED_ABORTED' if close['kind']=='abort' else 'PREPARED_UNVERIFIED'),close['seq']


SPAN_SCHEMA = 'tracer-visible-host-span/v1'
PROVED = ('LOCAL_HOST_RANGE_VERIFIED','VISIBLE_HOST_SPAN_RECONCILED')


def proof(status,reason,**details):
    return {'status':status,'reason':reason,**details}


def visible_span(window, source):
    # Reconciles only what the supplied bounded host view returned.
    fields={'schema','room_id','first_message_id','last_message_id','partial','messages'}
    if (not isinstance(source,dict) or set(source)!=fields or source['schema']!=SPAN_SCHEMA
            or not identifier(source['room_id']) or type(source['partial']) is not bool
            or not isinstance(source['messages'],list) or not 1<=len(source['messages'])<=201):
        return proof('UNKNOWN','INVALID_HOST_SPAN')
    if source['partial'] or not window['bounded_complete']:
        return proof('UNKNOWN','PARTIAL_HOST_READ_OR_SELECTION')
    messages=source['messages']; index={}
    previous=None
    for i,m in enumerate(messages):
        if (not isinstance(m,dict) or set(m)!={'id','author','at','parent'}
                or not identifier(m['id']) or m['id'] in index
                or m['author'] not in ('user','assistant','other')
                or (m['parent'] is not None and not identifier(m['parent']))):
            return proof('UNKNOWN','INVALID_HOST_MESSAGE')
        stamp=timestamp(m['at'])
        if stamp is None or (previous is not None and stamp<previous):
            return proof('UNKNOWN','HOST_ORDER_UNVERIFIED')
        previous=stamp
        index[m['id']]=i
    if (messages[0]['id']!=source['first_message_id'] or messages[-1]['id']!=source['last_message_id']):
        return proof('UNKNOWN','ANCHORS_NOT_PRESENT_AT_BOUNDARIES')
    requests=[i for i,m in enumerate(messages) if m['author']=='user']
    rows=window['turns']
    if [messages[i]['id'] for i in requests]!=[a['request_id'] for a in rows]:
        return proof('MISMATCH','REQUEST_IDS_OR_ORDER_DIFFER',
                     host_requests=len(requests),submitted_requests=len(rows))
    for k,(i,row) in enumerate(zip(requests,rows)):
        req=messages[i]
        if timestamp(req['at'])!=timestamp(row['request_at']):
            return proof('MISMATCH','REQUEST_TIME_DIFFERS')
        kind=row['pairing']
        if kind=='OPTED_OUT':
            return proof('UNKNOWN','HOST_SPAN_DOES_NOT_ATTEST_OPT_OUT')
        if kind=='UNKNOWN':
            continue
        j=index.get(row['reply_id'])
        if (j is None or j<=i or messages[j]['author']!='assistant'
                or timestamp(messages[j]['at'])!=timestamp(row['reply_at'])):
            return proof('MISMATCH','REPLY_NOT_OBSERVED_IN_SCOPE')
        parent=messages[j]['parent']
        room=source['room_id']
        explicit=parent in (req['id'],f"{room}~{room}~CalpicoMessage~{req['id']}")
        if kind=='HOST_LINK' and not explicit:
            return proof('MISMATCH','HOST_PARENT_NOT_VERIFIED')
        if kind=='ORDER_REVIEWED' and (parent is not None or (k+1<len(requests) and j>=requests[k+1])):
            return proof('MISMATCH','ORDER_PAIRING_AMBIGUOUS')
    return proof('VISIBLE_HOST_SPAN_RECONCILED','EXACT_ORDERED_VISIBLE_REQUESTS',
                 host_requests=len(requests),first=source['first_message_id'],last=source['last_message_id'])


def owned_span(visible_db, first, last, *, details=None):
    # Never use Tracer/witness rows to fill holes in the denominator.
    def unverified(reason):
        return proof('UNKNOWN',reason),None
    if not identifier(first) or not identifier(last):
        return unverified('ANCHORS_REQUIRED')
    try:
        uri=Path(visible_db).resolve().as_uri()+'?mode=ro'
        with closing(sqlite3.connect(uri,uri=True)) as con:
            con.execute('BEGIN')
            def seq(key):
                return con.execute('SELECT seq FROM request_admission WHERE request_id=?',(key,)).fetchone()
            lower,upper=seq(first),seq(last)
            if lower is None or upper is None or not 0<=upper[0]-lower[0]<100:
                return unverified('ANCHOR_MISSING_OR_RANGE_INVALID')
            entries=con.execute('SELECT a.seq,a.request_id,a.received_at,a.capture_mode,r.reply_id,r.sent_at,r.body '
                                'FROM request_admission a LEFT JOIN reply r ON r.request_id=a.request_id '
                                'WHERE a.seq BETWEEN ? AND ? ORDER BY a.seq',(lower[0],upper[0])).fetchall()
            if [r[0] for r in entries]!=list(range(lower[0],upper[0]+1)):
                return unverified('HOST_SEQUENCE_GAP')
    except (OSError,sqlite3.Error,ValueError):
        return unverified('HOST_ADMISSION_STORE_UNAVAILABLE')
    rows=[]
    for _,key,received,mode,reply,sent,body in entries:
        r,s=timestamp(received),timestamp(sent)
        if r is None or mode not in ('on','off','unknown'):
            return unverified('INVALID_HOST_ADMISSION')
        if reply is not None and not isinstance(body,str):
            return unverified('INVALID_HOST_PUBLICATION')
        if details is not None:
            details[key]=(mode,reply is not None,sha(body) if reply is not None else None)
        kind=('OPTED_OUT' if mode=='off' else
              'HOST_LINK' if mode=='on' and identifier(reply) and s is not None and s>=r else 'UNKNOWN')
        rows.append({'request_id':key,'request_at':received,'pairing':kind,
                     'reply_id':reply if kind=='HOST_LINK' else None,
                     'reply_at':sent if kind=='HOST_LINK' else None})
    doc={'schema':SCHEMA,'source':'owned local host admission and publication store',
         'bounded_complete':True,'turns':rows}
    try:
        validate(doc)
    except ValueError:
        return unverified('HOST_RANGE_INVALID')
    return proof('LOCAL_HOST_RANGE_VERIFIED','CONTIGUOUS_ADMITTED_REQUESTS',
                 host_requests=len(rows),first=first,last=last),doc


OWNED_OUTCOMES = ('CAPTURED_IN_WINDOW','CAPTURED_TIMING_UNVERIFIED','RECOVERED_LATER',
                  'CONFIRMED_MISS','REPLY_MISMATCH','NOT_PUBLISHED','OPTED_OUT',
                  'CAPTURE_MODE_UNKNOWN','UNRESOLVED')


def owned_outcome(mode, published, result, paired):
    if mode=='off':
        return 'OPTED_OUT'
    if mode=='unknown':
        return 'CAPTURE_MODE_UNKNOWN'
    if not published:
        return 'NOT_PUBLISHED'
    if not paired:
        return 'UNRESOLVED'
    return {'TURN_WINDOW_MATCH':'CAPTURED_IN_WINDOW',
            'MATCH_TIMING_UNKNOWN':'CAPTURED_TIMING_UNVERIFIED',
            'RETROSPECTIVE':'RECOVERED_LATER',
            'NOT_FOUND':'CONFIRMED_MISS',
            'PREPARED_ABORTED':'CONFIRMED_MISS',
            'DIFFERENT_REPLY':'REPLY_MISMATCH',
            'PUBLISHED_BODY_MISMATCH':'REPLY_MISMATCH'}.get(result,'UNRESOLVED')


def audit(ledger,doc,grace,*,host_span=None,owned_window=None):
    require(not (host_span is not None and owned_window is not None),'choose one independent host source')
    if doc is not None:
        validate(doc)
    owned_details={}
    if owned_window is not None:
        # An authentic admission range is not evidence about an unrelated
        # ledger. Bind the owned-host source to its dedicated ledger.
        if Path(ledger).resolve()!=(Path(owned_window[0]).resolve().parent/'ledger.sqlite').resolve():
            return unavailable_owned('HOST_LEDGER_PATH_MISMATCH')
        independent,observed=owned_span(*owned_window,details=owned_details)
        if observed is None:
            if doc is None:
                return {'schema':'tracer-capture-window-report/v1','completeness':independent,
                        'turn_window_coverage':None,'owned_capture_outcomes':None,'turns':[]}
        elif doc is None:
            doc=observed
        elif not doc['bounded_complete']:
            independent=proof('UNKNOWN','PARTIAL_WINDOW_REPORTED')
        elif doc['turns']!=observed['turns']:
            independent=proof('MISMATCH','SUBMITTED_WINDOW_DIFFERS_FROM_HOST')
    else:
        independent=(visible_span(doc,host_span) if host_span is not None
                     else proof('UNKNOWN','INDEPENDENT_HOST_SOURCE_REQUIRED'))
    validate(doc)
    require(type(grace) is int and 0<=grace<=3600,'invalid receipt grace period')
    try:
        active,retro,owners,prepared,event=records(ledger)
        available=event is not None
    except (OSError,sqlite3.Error,ValueError,KeyError,TypeError,AttributeError,IndexError):
        active,retro,owners,prepared,event,available={},{},{},{},None,False
    counts=Counter({k:0 for k in (*COUNTS,'OPTED_OUT')})
    pairings=Counter({k:0 for k in PAIRINGS})
    rows=[]
    followups=Counter({'BEFORE_NEXT_REQUEST':0,'NOT_BEFORE_NEXT_REQUEST':0,
                      'NEXT_REQUEST_NOT_OBSERVED':0,'NO_TIMED_MATCH':0,'OPTED_OUT':0})
    seen_next=0
    owned_counts=Counter(dict.fromkeys(OWNED_OUTCOMES,0))
    owned_verified=independent['status']=='LOCAL_HOST_RANGE_VERIFIED'
    for i,row in enumerate(doc['turns']):
        req=row['request_id'];pairings[row['pairing']]+=1
        next_at=timestamp(doc['turns'][i+1]['request_at']) if i+1<len(doc['turns']) else None
        detail=owned_details.get(req) if owned_verified else None
        try:
            result,ref=classify(row,active.get(req,[]),retro.get(req,[]),owners,
                                prepared.get(req,[]),grace,host_body=detail[2] if detail else None)
        except (ValueError,KeyError,TypeError,AttributeError):
            result,ref='UNKNOWN',None
        if host_span is not None and any('host_source' in p and
                p['host_source']['room_id']!=host_span.get('room_id') for p,_ in prepared.get(req,[])):
            result,ref='UNKNOWN',None
        if not available and result!='OPTED_OUT':
            result,ref='UNKNOWN',None
        counts[result]+=1
        if result=='OPTED_OUT':
            relative='OPTED_OUT'
        elif next_at is None:
            relative='NEXT_REQUEST_NOT_OBSERVED'
        else:
            seen_next+=1
            if result=='TURN_WINDOW_MATCH':
                finish_time=timestamp(active[req][0][4]['time'])
                relative='BEFORE_NEXT_REQUEST' if finish_time<next_at else 'NOT_BEFORE_NEXT_REQUEST'
            else:
                relative='NO_TIMED_MATCH'
        followups[relative]+=1
        rows.append({'request_id':req,'reply_id':row['reply_id'],'pairing':row['pairing'],
                     'result':result,'event_ref':ref,'relative_to_next_request':relative})
        if detail:
            outcome=owned_outcome(*detail[:2],result,row['pairing']=='HOST_LINK')
            owned_counts[outcome]+=1
            rows[-1]['host_capture_outcome']=outcome
    denom=len(rows)-counts['OPTED_OUT']
    confirmed=counts['TURN_WINDOW_MATCH']
    return {'schema':'tracer-capture-window-report/v1','source':doc['source'],
            'bounded_complete_reported':doc['bounded_complete'],'completeness':independent,
            'ledger_status':'VERIFIED' if available else 'UNAVAILABLE','ledger_through_event':event,
            'eligible_observed':denom,'receipt_grace_seconds':grace,'pairings':dict(pairings),
            'counts':dict(counts),'turn_window_coverage':
            {'matches':confirmed,'eligible':denom} if available and independent['status'] in PROVED and denom else None,
            'owned_capture_outcomes':dict(owned_counts) if owned_verified and available else None,
            'next_request_timing':dict(followups),
            'before_next_request_coverage':
            {'matches':followups['BEFORE_NEXT_REQUEST'],'eligible':seen_next}
            if available and independent['status'] in PROVED and seen_next else None,
            'turns':rows}


def unavailable_owned(reason):
    return {'schema':'tracer-capture-window-report/v1',
            'completeness':proof('UNKNOWN',reason),'ledger_status':'UNVERIFIED',
            'turn_window_coverage':None,'owned_capture_outcomes':None,
            'before_next_request_coverage':None,'turns':[]}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db',required=True,type=Path)
    p.add_argument('--window',type=Path,help='metadata-only audit selection')
    x=p.add_mutually_exclusive_group()
    x.add_argument('--host-span',type=Path,help='independent bounded visible host readback metadata')
    x.add_argument('--owned-host',type=Path,help='local host workspace; reads visible.sqlite independently')
    p.add_argument('--first',help='first admitted request ID for owned host range')
    p.add_argument('--last',help='last admitted request ID for owned host range')
    p.add_argument('--receipt-grace-seconds',type=int,default=600)
    a=p.parse_args()
    def load(path,limit):
        if path is None:
            return None
        require(path.stat().st_size<=limit,'host input exceeds audit limit')
        return decode_json(path.read_text(encoding='utf-8'))
    try:
        require(a.window is not None or a.owned_host is not None,'need a window or owned host source')
        require(a.owned_host is not None or (a.first is None and a.last is None),
                'first/last apply only to an owned host')
        def run_audit():
            return audit(a.db,load(a.window,256_000),a.receipt_grace_seconds,
                         host_span=load(a.host_span,512_000),
                         owned_window=(a.owned_host/'visible.sqlite',a.first,a.last) if a.owned_host is not None else None)
        if a.owned_host is None:
            out=run_audit()
        elif a.db.resolve()!=(a.owned_host.resolve()/'ledger.sqlite').resolve():
            out=unavailable_owned('HOST_LEDGER_PATH_MISMATCH')
        else:
            # Reuse the host's existing exclusive-writer lock. The ordinary
            # local host already holds this lock when it calls audit().
            # A separate diagnostic should neither race nor stall indefinitely.
            try:
                with (a.owned_host/'handler.lock').open('rb') as lock:
                    fcntl.flock(lock,fcntl.LOCK_SH|fcntl.LOCK_NB)
                    out=run_audit()
            except BlockingIOError:
                out=unavailable_owned('HOST_BUSY')
            except OSError:
                out=unavailable_owned('HOST_LOCK_UNAVAILABLE')
    except (OSError,ValueError,TypeError,AttributeError) as exc:
        p.error(str(exc))
    print(json.dumps(out,indent=2))


if __name__=='__main__':
    main()
