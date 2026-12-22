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

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / 'runtime'))
from notepad import KEEP, Notepad, projection_source, projection_ref, select_correction

NAME = 'chatgpt_visible_reply'
PROPOSAL = 'dot_criterion_proposal_v1'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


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
    if projection.get('schema') == 2:
        require(start['action']['arguments'].get('criterion_identity') == identity and identity,
                'proposal does not match the prepared criterion and revision')
        allowed = projection['current_inputs'] + projection['historical_sources']
        correction = projection.get('correction')
        if correction is not None:
            for part in ('mistake','correction'):
                entry = correction[part]
                if entry['role'] == 'user':
                    number = n.event(entry['finish_event'])['evidence_binding']['preparation_ref']
                    allowed.append({'event_ref': number, 'block_id': entry['id']})
                else:
                    allowed.append({'event_ref': entry['finish_event'], 'block_id': None})
        require(ref in allowed, 'review source is not part of this prepared view')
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


def review_readback(n, prep, body, observed_time):
    _, start, end = proposal(n, prep)
    match = 'NOT_RECORDED' if start is None else 'UNREVIEWED' if end is None else (
        'MATCH' if end['action']['result']['selected_reply'] == body else 'MISMATCH')
    t = timestamp(end.get('time')) if end else None
    timing = ('BEFORE_HOST_SEND_REPORTED' if t < observed_time else 'NOT_BEFORE_HOST_SEND'
              ) if t is not None and observed_time is not None else 'UNVERIFIED'
    unknown = {'criterion': None, 'relationship': 'UNASSESSED'}
    result = end['action']['result'] if end else {}
    comparison = result.get('comparison', {'proposed': unknown, 'selected': unknown})
    # A comparison of other text is not an assessment of the actual reply.
    applied = comparison['selected'] if match == 'MATCH' else unknown
    return {'criterion_review': match, 'review_timing': timing,
            'review_ref': end['seq'] if end else None, 'applied_criterion': applied,
            'proposed_criterion': comparison['proposed'], 'review_disposition': result.get('disposition')}


def criterion_close(n, prep, body, observed_time):
    _, start, end = proposal(n, prep)
    if start is None:
        return KEEP, [], 'NOT_RECORDED'
    refs = [{'event_ref': start['seq'], 'block_id': None}]
    if end is None:
        decision = 'Reply observed without a completed pre-send criterion review'
        return KEEP, [{'decision': decision, 'rationale': 'Only the proposal was preserved.',
                       'evidence': refs, 'status': 'INSUFFICIENT_EVIDENCE'}], 'UNREVIEWED'
    result = end['action']['result']
    refs += [{'event_ref': end['seq'], 'block_id': None}, result['source']]
    # De-duplicate without losing the source reference.
    refs = [ref for i, ref in enumerate(refs) if ref not in refs[:i]]
    if body != result['selected_reply']:
        return KEEP, [{'decision': 'Delivered reply differs from the selected pre-send reply',
                       'rationale': 'Do not credit the review or install its criterion revision.',
                       'evidence': refs, 'status': 'INSUFFICIENT_EVIDENCE'}], 'MISMATCH'
    verification = review_readback(n, prep, body, observed_time)
    comparison = verification['applied_criterion']
    rationale = result['basis']
    if comparison['relationship'] != 'UNASSESSED':
        rationale += f" Applied criterion ({comparison['relationship']}): {comparison['criterion']}"
    revise = (result['disposition'] == 'revise' and verification['review_timing'] == 'BEFORE_HOST_SEND_REPORTED'
              and comparison['relationship'] == 'DIFFERENT_REPORTED'
              and comparison['criterion'] == result['revised_criterion'])
    decision = 'Reported comparison, not verified semantic agreement'
    if result['disposition'] == 'revise' and not revise:
        decision = 'Proposed criterion revision not installed: timing or applied-criterion binding unverified'
    return (result['revised_criterion'] if revise else KEEP,
            [{'decision': f"{decision}; disposition={result['disposition']}",
              'rationale': rationale, 'evidence': refs, 'status': 'JUSTIFICATION_REPORTED'}], 'MATCH')


def bindings(events):
    results = {e['action']['start_ref']: e for e in events if e['kind'] == 'action_result'}
    for event in events:
        if event['kind'] == 'action_start' and event['action']['name'] == NAME:
            yield event, results.get(event['seq'])


def finish(n, args):
    ident, body, host_time = message(args.reply, 'aeon', with_timestamp=True)
    events = n.history()
    prep = preparation(n, args.turn, args.request_id)
    pairs = list(bindings(events))
    matching = [(a, b) for a, b in pairs if a['action']['arguments'].get('reply_id') == ident
                or a['action']['target_preparation_ref'] == prep['seq']]
    refs = {'request_id': args.request_id, 'reply_id': ident, 'body_sha256': sha(body)}
    require(len(matching) <= 1, 'ambiguous reply binding')
    if matching:
        start, result = matching[0]
        require(start['action']['arguments'] == refs and start['action']['target_preparation_ref'] == prep['seq'],
                'reply ID or body conflicts with the recorded binding')
    else:
        require(n.state()['pending'] and n.state()['turn'] == args.turn, 'no matching pending turn')
        start = {'seq': n.import_action_start(prep['seq'], NAME, refs)}
        result = None
    expected = {'message_id': ident, 'body_sha256': sha(body)}
    if result is None:
        if host_time is not None:
            expected['host_sent_at'] = host_time.isoformat()
        n.import_action_result(start['seq'], 'RETURNED', expected)
    else:
        reported = result['action']['result']
        require(result['action']['status'] == 'RETURNED'
                and {k: v for k, v in reported.items() if k != 'host_sent_at'} == expected,
                'stored result conflicts with supplied reply')
        stored_time = timestamp(reported.get('host_sent_at'))
        require(stored_time is None or host_time is None or stored_time == host_time,
                'stored host timestamp conflicts with supplied reply')
        host_time = stored_time
    completed = [e for e in n.history() if e['kind'] == 'finish' and e['turn'] == args.turn]
    current, decisions, _ = criterion_close(n, prep, body, host_time)
    if not completed:
        ref = criterion_ref(prep) if current is not KEEP else None
        identified_ref = ref if ref is not None and n.event(ref).get('criterion_identity') else None
        n.finish(args.turn, body, current, decisions=decisions, revise_criterion_ref=identified_ref,
                 next_inference_note=getattr(args, "next_inference_note", None))
        completed = [e for e in n.history() if e['kind'] == 'finish' and e['turn'] == args.turn]
    require(len(completed) == 1 and completed[0]['response'] == body, 'recorded finish differs from reply')
    return readback(n, args, observed=(ident, body, host_time))


def readback(n, args, observed=None):
    ident, body, host_time = observed if observed is not None else message(args.reply, 'aeon', with_timestamp=True)
    events = n.history()
    starts = [(a,b) for a,b in bindings(events) if a['action']['arguments'].get('reply_id') == ident]
    if not starts:
        return {'reply_id': ident, 'status': 'NO_BOUND_RECORD'}
    require(len(starts) == 1, 'ambiguous reply binding')
    start, result = starts[0]
    turn = start['action']['turn']
    ends = [e for e in events if e['kind'] == 'finish' and e['turn'] == turn]
    if not result or not ends:
        return {'reply_id': ident, 'status': 'INCOMPLETE'}
    require(len(ends) == 1 and start['action']['arguments']['body_sha256'] == sha(body)
            and result['action']['status'] == 'RETURNED'
            and {k: v for k, v in result['action']['result'].items() if k != 'host_sent_at'}
            == {'message_id': ident, 'body_sha256': sha(body)}
            and ends[0]['response'] == body, 'record differs from supplied reply')
    stored_time = timestamp(result['action']['result'].get('host_sent_at'))
    require(stored_time is None or host_time is None or stored_time == host_time,
            'stored host timestamp conflicts with supplied reply')
    prep = n.event(start['action']['target_preparation_ref'])
    return {'reply_id': ident, 'request_id': start['action']['arguments']['request_id'],
            'finish_event': ends[0]['seq'], 'status': 'MATCH',
            **review_readback(n, prep, body, stored_time)}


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
