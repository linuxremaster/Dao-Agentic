"""Explicit chat feedback using the existing Tracer event stream."""
import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / 'runtime'))
from notepad import ACTIVE_GATE, KEEP, Notepad, projection_source, projection_ref, select_correction, same_record
import evidence_authority as authority

NAME = 'chatgpt_visible_reply'
PROPOSAL = 'dot_criterion_proposal_v1'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def generation_instruction(packet, criterion, continuation):
    """Use the prepared selection, including in adapters with only a text channel."""
    view = packet['criterion_projection']
    gate = view['active_gate']['instruction']
    require(gate == ACTIVE_GATE, 'missing current review instruction')
    if criterion is None and continuation is None:
        require(view.get('correction') is None,
                'select the governing declaration before applying a scoped correction')
        return gate
    anchor = view['criterion']
    mode = packet['criterion_selection']['mode']
    require(view['status'] == 'BOUND' and isinstance(anchor, dict)
            and anchor['status'] == 'DECLARED' and isinstance(anchor.get('value'), str)
            and anchor['value'].strip(),
            'missing governing criterion')
    if continuation is not None:
        require(mode == 'EXPLICIT_CONTINUATION' and same_record(anchor['event_ref'], continuation),
                'wrong continuation')
    else:
        require(mode in ('DECLARED', 'REVISION') and anchor['value'] == criterion
                and anchor['event_ref'] == view['history_through_event'] + 1,
                'wrong declaration')
    selected = {k: view[k] for k in ('criterion', 'criterion_identity', 'criterion_provenance')}
    return gate + '\n\nGoverning criterion (prepared context):\n' + json.dumps(selected, ensure_ascii=False)


def message(path, author, *, with_timestamp=False):
    raw = sys.stdin.buffer.read() if path == '-' else Path(path).read_bytes()
    m = json.loads(raw)
    if isinstance(m, dict) and isinstance(m.get('message'), dict):
        m = m['message']
    require(isinstance(m, dict) and m.get('channel') == 'chatgpt'
            and m.get('author') == author and isinstance(m.get('message_id'), str)
            and bool(m['message_id']) and isinstance(m.get('content'), dict)
            and isinstance(m['content'].get('text'), str), 'expected a ChatGPT message readback')
    pair = m['message_id'], m['content']['text']
    return (*pair, timestamp(m.get('sent_at'))) if with_timestamp else pair


def timestamp(value):
    try:
        d = datetime.fromisoformat(value.replace('Z', '+00:00'))
        return d if d.utcoffset() is not None else None
    except (ValueError, AttributeError, TypeError):
        return None


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def backup(source, dest):
    dest = Path(dest)
    require(not dest.exists() and dest.resolve() != source, 'choose a new backup file')
    fd, tmp = tempfile.mkstemp(prefix='.tracer-backup-', dir=dest.parent)
    os.close(fd)
    try:
        with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as src, sqlite3.connect(tmp) as dst:
            src.backup(dst)
            require(dst.execute('pragma integrity_check').fetchone() == ('ok',), 'backup integrity failed')
            last = dst.execute('select max(seq) from events').fetchone()[0]
        os.link(tmp, dest)
    finally:
        os.unlink(tmp)
    return {'last_event': last}


def begin(n, args):
    ident, body = message(args.request, 'user')
    blocks = [{'id': ident, 'role': 'user', 'content': body}]
    for path in getattr(args, 'context_request', []):
        source_id, text = message(path, 'user')
        blocks.append({'id': source_id, 'role': 'user', 'content': text})
    if args.recover is not None:
        event = n.event(args.recover)
        require(event['kind'] == 'finish', 'recovery must identify a prior reply event')
        blocks.append({'id': f"tracer-finish-event-{event['seq']}", 'role': 'assistant',
                       'content': event['response']})
    continued = getattr(args, 'continue_criterion', None)
    refs = [projection_ref(x) for x in getattr(args, 'projection_source', [])]
    if args.recover is not None:
        ref = {'event_ref': args.recover, 'block_id': None}
        if ref not in refs:
            refs.append(ref)
    return n.begin(blocks, KEEP if continued is not None or getattr(args, 'capture_only', False) else args.criterion, feedback=False,
                   continue_criterion_ref=continued, revise_criterion_ref=getattr(args, 'revise_criterion_ref', None),
                   selection_mode='CAPTURE_ONLY' if getattr(args, 'capture_only', False) else None,
                   projection_sources=refs, bridge_request_id=ident, correction_card=select_correction(
                       getattr(args, 'correction_catalog', None), getattr(args, 'correction_key', None)))


def preparation(n, turn, request_id=None, pending=False):
    if pending:
        state = n.state()
        require(state['pending'] and state['turn'] == turn, 'no matching pending turn')
    matches = [e for e in n.history() if e['kind'] == 'begin' and e['turn'] == turn]
    require(len(matches) == 1, 'unknown or ambiguous preparation')
    prep = matches[0]
    first = prep['packet']['context'][0]
    require(first['role'] == 'user' and (request_id is None or first['id'] == request_id),
            'request does not match preparation')
    return prep


def criterion_ref(prep):
    if prep['declaration']['status'] == 'DECLARED':
        return prep['seq']
    prior = prep['packet'].get('prior_criterion')
    if prep['declaration']['status'] == 'NO_NEW_DECLARATION' and prior and prior['status'] == 'DECLARED':
        return prior['event_ref']
    raise ValueError('no governing criterion is recorded for this preparation')


def proposal(n, prep):
    events = n.history()
    starts = [e for e in events if e['kind'] == 'action_start'
              and e['action']['name'] == PROPOSAL
              and e['action']['target_preparation_ref'] == prep['seq']]
    require(len(starts) <= 1, 'ambiguous pre-send proposal')
    start = starts[0] if starts else None
    end = next((e for e in events if e['kind'] == 'action_result' and start
                and e['action']['start_ref'] == start['seq']), None)
    return events, start, end


def dot_propose(n, args):
    prep = preparation(n, args.turn, args.request_id, pending=True)
    _, start, _ = proposal(n, prep)
    require(start is None, 'proposal already preserved for this turn')
    candidate = Path(args.candidate).read_bytes().decode('utf-8')
    require(candidate.strip(), 'empty proposed reply')
    data = {'criterion_ref': criterion_ref(prep), 'proposed_reply': candidate, 'sha256': sha(candidate)}
    projection = prep.get('criterion_projection', {})
    if projection.get('schema') == 2:
        require(projection['status'] == 'BOUND' and projection['criterion_identity'],
                'pre-send review requires an identified governing criterion')
        data['criterion_identity'] = projection['criterion_identity']
    return {'proposal_ref': n.import_action_start(prep['seq'], PROPOSAL, data),
            'criterion_ref': data['criterion_ref']}


def dot_review(n, args):
    prep = preparation(n, args.turn, args.request_id, pending=True)
    events, start, end = proposal(n, prep)
    require(start is not None and end is None, 'requires one outstanding pre-send proposal')
    require(args.source_event > 0 and args.basis.strip(), 'source and concrete basis required')
    ref = {'event_ref': args.source_event, 'block_id': args.source_block}
    projection_source(events, ref)
    require(ref['event_ref'] != start['seq'], 'the proposed reply is not a source for its own correction')
    projection = prep.get('criterion_projection', {})
    identity = projection.get('criterion_identity')
    require(identity is not None and same_record(start['action']['arguments'].get('criterion_identity'), identity), 'proposal criterion binding mismatch')
    authority.exposure(events, prep, ref)
    final = Path(args.selected).read_bytes().decode('utf-8')
    require(final.strip(), 'empty selected reply')
    changed = final != start['action']['arguments']['proposed_reply']
    require(args.disposition != 'restore' or changed, 'restoring requires a changed reply')
    require(bool(args.revised_criterion) == (args.disposition == 'revise'),
            'only a revision takes a new criterion, and it requires one')
    if args.revised_criterion:
        ref_num = start['action']['arguments']['criterion_ref']
        old = n.event(ref_num)['declaration']['value']
        require(args.revised_criterion.strip() and args.revised_criterion != old, 'criterion revision must change the criterion')
    data = {'disposition': args.disposition, 'selected_reply': final, 'sha256': sha(final),
            'source': ref, 'basis': args.basis, 'changed_reply': changed,
            'revised_criterion': args.revised_criterion}
    if identity is not None:
        data['criterion_identity'] = identity
    data['comparison'] = {key: reported_criterion(args, key) for key in ('proposed', 'selected')}
    if authority.selection(prep)['mode'] in ('RETAINED','CAPTURE_ONLY','LEGACY_UNKNOWN'):
        data['adoption'] = {'criterion_identity':identity,'source':ref,'basis':args.basis}
    # Check exactly the record readers will consume before admitting this write.
    from notepad import action_result_record
    preview = {'seq':len(events)+1,'kind':'action_result','time':datetime.now().astimezone().isoformat(),
               'action':action_result_record(events, start['seq'], 'RETURNED', data)}
    qualified = authority.review(events+[preview], prep)
    require(qualified['status']=='QUALIFIED', qualified.get('reason') or qualified['status'])
    result_ref = n.import_action_result(start['seq'], 'RETURNED', data)
    return {'review_ref': result_ref, 'proposal_ref': start['seq'],
            'disposition': args.disposition, 'changed_reply': changed,
            'criterion_ref': start['action']['arguments']['criterion_ref'], 'source': ref}


def reported_criterion(args, stage):
    criterion = getattr(args, stage + '_criterion', None)
    relation = getattr(args, stage + '_relationship', None)
    require((criterion is None) == (relation is None), 'criterion text and comparison must be supplied together')
    if criterion is None:
        return {'criterion': None, 'relationship': 'UNASSESSED'}
    require(criterion.strip() and relation in ('same', 'different'), 'invalid reported criterion comparison')
    return {'criterion': criterion, 'relationship': relation.upper() + '_REPORTED'}


def review_readback(n, prep, body, observed_time, reply_id=None):
    v = authority.review(n.history(), prep, body, observed_time, reply_id)
    unknown = {'criterion':None,'relationship':'UNASSESSED'}
    qualified = v['status']=='QUALIFIED'
    return {'criterion_review':'MATCH' if qualified else v['status'],
            'review_timing':v['timing'], 'review_causal_status':v['causal_status'],
            'review_ref':v['result']['seq'] if v['result'] else None,
            'applied_criterion':v['selected'] if qualified else unknown,
            'proposed_criterion':v['proposed'], 'review_disposition':v['disposition'],
            'review_failure':v['reason'], 'review_source_extent':v['source_extent'],
            'retrospective_review_refs':v['retrospective_refs'],
            'semantic_support':'NOT_EVALUATED'}


def criterion_close(n, prep, body, observed_time, reply_id=None, *, events=None):
    if events is None:
        events = n.history()
    v = authority.review(events, prep, body, observed_time, reply_id)
    if v['status']=='NOT_RECORDED':
        return KEEP, [], 'NOT_RECORDED'
    refs=[{'event_ref':e['seq'],'block_id':None} for e in (v['start'],v['result']) if e]
    if v['status']!='QUALIFIED':
        return KEEP, [{'decision':'Review did not qualify for criterion adoption',
                      'rationale':v['reason'] or v['status'], 'evidence':refs,
                      'status':'INSUFFICIENT_EVIDENCE'}], v['status']
    result=v['result']['action']['result']
    if result['source'] not in refs:refs.append(result['source'])
    revise=authority.revision_eligible(v)
    if revise:
        failure=authority.correction_dependency_failure(events,prep,v)
        if failure:
            return KEEP, [{'decision':'Criterion revision withheld at closure',
                           'rationale':failure, 'evidence':refs,
                           'status':'INSUFFICIENT_EVIDENCE'}], 'MATCH'
    return (result['revised_criterion'] if revise else KEEP,
            [{'decision':'Current review disposition reported; semantic warrant not established',
              'rationale':result['basis'], 'evidence':refs, 'status':'JUSTIFICATION_REPORTED'}], 'MATCH')


def bindings(events):
    results = {e['action']['start_ref']: e for e in events if e['kind'] == 'action_result'}
    for event in events:
        if event['kind'] == 'action_start' and event['action']['name'] == NAME and isinstance(event['action']['arguments'],dict):
            yield event, results.get(event['seq'])


def finish(n, args):
    ident, body, host_time = message(args.reply, 'aeon', with_timestamp=True)
    try:
        events=n.history();n._replay(events)
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, sqlite3.Error) as exc:
        # No accepted transition into corrupt history. Caller retains this private
        # source envelope/output separately, including when input came from stdin.
        return {'status':'INVALID_LEDGER','ledger_integrity':'INVALID','reason':str(exc),
                'host_evidence':{'reply_id':ident,'text':body,'sha256':sha(body)},
                'semantic_mutation':'NONE'}
    prep=preparation(n,args.turn,args.request_id)
    ended=authority.closures(events,prep)
    require(not ended or (len(ended)==1 and ended[0]['kind']=='finish' and ended[0]['response']==body), 'conflicting or aborted closure')
    note=getattr(args,'next_inference_note',None)
    if getattr(args,'_strict_note_conflicts',False):
        require(not ended or note is None or ended[0].get('next_inference_note')==note, 'note conflicts with recorded closure')
    rec=authority.receipt(events,prep,ident,body)
    if rec['status']=='ABSENT' and not ended:
        start=n.import_action_start(prep['seq'],NAME,{'request_id':args.request_id,'reply_id':ident,'body_sha256':sha(body)})
        rec=authority.receipt(n.history(),prep,ident,body)
    if rec['status']=='STARTED' and not ended:
        result={'message_id':ident,'body_sha256':sha(body)}
        if host_time is not None:result['host_sent_at']=host_time.isoformat()
        n.import_action_result(rec['start']['seq'],'RETURNED',result)
    # Conflicting receipts get no credit, but do not suppress the observed body.
    def resolve(events, target):
        rec=authority.receipt(events,target,ident,body)
        clock=authority.timing(rec,host_time)
        current,decisions,_=criterion_close(n,target,body,clock['host_time'],ident,events=events)
        if rec['status']!='RETURNED' or clock['status']=='CONFLICT':
            current=KEEP
        if clock['status']=='CONFLICT':
            decisions.append({'decision':authority.TIME_CONFLICT,
                              'rationale':json.dumps({'stored':clock['stored'],'supplied':clock['supplied']},sort_keys=True),
                              'evidence':[{'event_ref':rec['result']['seq'],'block_id':None}],
                              'status':'INSUFFICIENT_EVIDENCE'})
        ref=criterion_ref(target) if current is not KEEP else None
        return current, decisions, ref

    if not ended:
        if getattr(args,'_capture_only',False):
            # The portable adapter can use an older core and never adopts.
            _,decisions,_=resolve(n.history(),prep)
            n.finish(args.turn,body,decisions=decisions,next_inference_note=note)
        else:
            n.finish(args.turn,body,target_ref=prep['seq'],next_inference_note=note,
                     _resolve_declaration=resolve)
    return readback(n,args,observed=(ident,body,host_time),expected=(prep['seq'],args.request_id))


def readback(n, args, observed=None, expected=None):
    ident,body,host_time=observed if observed is not None else message(args.reply,'aeon',with_timestamp=True)
    events=n.history()
    try:n._replay(events)
    except (ValueError,KeyError,TypeError,AttributeError,IndexError) as exc:
        return {'reply_id':ident,'status':'INVALID_LEDGER','ledger_integrity':'INVALID','reason':str(exc)}
    candidates=[]
    if expected:
        ref,request_id=expected
        prep=events[ref-1]
        require(prep['kind']=='begin' and authority.request(prep)==request_id, 'readback target conflict')
        candidates=[(prep,authority.receipt(events,prep,ident,body))]
    if not expected:
        refs=sorted({c['preparation_ref'] for c in authority.occurrence_claims(events,ident)
                     if c['start']['action']['name']==NAME})
        for ref in refs:
            prep=events[ref-1]
            candidates.append((prep,authority.receipt(events,prep,ident,body)))
    if len(candidates)!=1:
        # Raw IDs remain diagnostic evidence, never candidate ownership.
        malformed=[s['seq'] for s,r in authority.pairs(events,NAME)
                   if isinstance(s['action']['arguments'],dict)
                   and s['action']['arguments'].get('reply_id')==ident
                   and s['seq'] not in {c['start']['seq'] for c in authority.occurrence_claims(events,ident)}]
        return {'reply_id':ident,'status':'NO_BOUND_RECORD' if not candidates else 'AMBIGUOUS',
                'ledger_integrity':'VALID','receipt_status':'INVALID' if not candidates and malformed else 'UNVERIFIED',
                'malformed_receipt_refs':malformed,'candidate_preparation_refs':[p['seq'] for p,r in candidates]}
    prep,rec=candidates[0]
    common={'reply_id':ident,'request_id':authority.request(prep),'preparation_ref':prep['seq'],
            'finish_event':rec['closure']['seq'] if rec['closure'] and rec['closure']['kind']=='finish' else None,
            'ledger_integrity':'VALID'}
    if rec['status']!='COMPLETE':
        return {**common,'status':'CAPTURED_UNVERIFIED' if common['finish_event'] else 'INCOMPLETE',
                'receipt_status':rec['status'],'receipt_failure':rec['reason']}
    clock=authority.timing(rec,host_time)
    review=review_readback(n,prep,body,clock['host_time'],ident)
    if clock['status']=='CONFLICT':review.update(criterion_review='CONFLICT',review_timing='CONFLICT')
    return {**common,'status':'CAPTURED_UNVERIFIED' if clock['status']=='CONFLICT' else 'MATCH',
            'receipt_status':'COMPLETE','body_match':'MATCH','timestamp_status':clock['status'],
            'timestamp_evidence':{k:clock[k] for k in ('stored','supplied','recorded_conflicts')},**review}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', required=True)
    sub = p.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('chat-begin')
    a.add_argument('--request', required=True)
    sel = a.add_mutually_exclusive_group(required=True)
    sel.add_argument('--criterion'); sel.add_argument('--continue-criterion', type=int); sel.add_argument('--capture-only', action='store_true')
    a.add_argument('--revise-criterion-ref', type=int)
    a.add_argument('--recover', type=int)
    a.add_argument('--projection-source', action='append', default=[])
    a.add_argument('--correction-catalog'); a.add_argument('--correction-key')
    a.add_argument('--context-request', action='append', default=[], help='attach an earlier exact user message as current evidence, not a historical capture')
    a = sub.add_parser('chat-finish')
    a.add_argument('--request-id', required=True)
    a.add_argument('--turn', required=True, type=int)
    a.add_argument('--reply', required=True)
    a.add_argument('--next-inference-note')
    a = sub.add_parser('chat-readback')
    a.add_argument('--reply', required=True)
    a = sub.add_parser('backup')
    a.add_argument('--output', required=True)
    args = p.parse_args()
    db = Path(args.db).resolve()
    try:
        require(db.is_file(), 'live database is missing; restore it or initialize a new one explicitly')
        if args.cmd == 'backup':
            result = backup(db, args.output)
        else:
            n = Notepad(db, readonly=(args.cmd == 'chat-readback'))
            try:
                result = {'chat-begin': begin, 'chat-finish': finish,
                          'chat-readback': readback}[args.cmd](n, args)
            finally:
                n.close()
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, sqlite3.Error) as exc:
        p.exit(1, f'tracer: {exc}\n')


if __name__ == '__main__':
    main()
