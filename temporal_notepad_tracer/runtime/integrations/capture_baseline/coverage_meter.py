#!/usr/bin/env python3
"""Reconcile independently observed Dot request IDs with r10 bridge receipts."""
import argparse
import hashlib
from collections import Counter, defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

QUERY = """
SELECT seq, json_extract(body,'$.kind'),
       coalesce(json_extract(body,'$.turn'),json_extract(body,'$.action.turn')),
       json_extract(body,'$.manifest[0].id'), json_extract(body,'$.manifest[0].role'),
       json_extract(body,'$.action.name'),json_extract(body,'$.action.origin'),
       json_extract(body,'$.action.target_preparation_ref'),
       json_extract(body,'$.action.arguments.request_id'),
       json_extract(body,'$.action.arguments.reply_id'),
       json_extract(body,'$.action.arguments.body_sha256'),
       json_extract(body,'$.action.start_ref'),json_extract(body,'$.action.status'),
       json_extract(body,'$.action.result.message_id'),
       json_extract(body,'$.action.result.body_sha256'),
       CASE WHEN json_extract(body,'$.kind')='finish' THEN json_extract(body,'$.response') END
FROM events ORDER BY seq
"""


def read_ledger(path, ids, expected_through):
    captured, requests, endings, starts, results, prep = {}, defaultdict(list), defaultdict(list), defaultdict(list), defaultdict(list), {}
    tail = 0
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        for row in db.execute(QUERY):
            seq, kind, turn, rid, role, name, origin, target, request, reply, digest, start, status, result_reply, result_digest, response = row
            if seq != tail + 1 or not isinstance(kind, str) or (seq == 1 and kind != 'init'):
                raise ValueError('invalid ledger boundary')
            tail = seq
            if kind == 'begin':
                prep[seq] = (turn, rid, role)
                if role == 'user' and isinstance(rid, str) and rid in ids:
                    requests[rid].append((seq, turn))
            elif kind in ('finish', 'abort'):
                endings[turn].append((seq, kind, hashlib.sha256(response.encode('utf-8')).hexdigest() if isinstance(response, str) else None))
            elif kind == 'action_start' and name == 'chatgpt_visible_reply':
                if isinstance(request, str) and request in ids:
                    starts[request].append((seq, target, turn, reply, digest, origin))
            elif kind == 'action_result' and type(start) is int:
                results[start].append((seq, target, turn, status, result_reply, result_digest, origin))
    if not tail or (expected_through is not None and tail < expected_through):
        return tail, {}, 'ledger_boundary_unconfirmed'
    for rid in ids:
        links = requests[rid]
        rs = starts[rid]
        if len(links) == 1 and len(rs) == 1:
            begin, turn = links[0]
            s, target, action_turn, reply, digest, origin = rs[0]
            end = endings[turn]
            rr = results[s]
            if (type(turn) is int and target == begin and turn == action_turn
                    and origin == 'PARTICIPANT_IMPORTED'
                    and prep[target] == (turn, rid, 'user')
                    and isinstance(reply, str) and reply and isinstance(digest, str)
                    and len(digest) == 64 and all(c in '0123456789abcdef' for c in digest)
                    and len(end) == 1 and len(rr) == 1):
                f, ending, finish_digest = end[0]
                a, rt, at, status, rply, d, result_origin = rr[0]
                if (begin < s < a < f and ending == 'finish' and rt == begin
                        and at == turn and status == 'RETURNED' and (rply,d) == (reply,digest)
                        and finish_digest == digest
                        and result_origin == origin):
                    captured[rid] = ('captured', f)
                    continue
        captured[rid] = ('unknown', None) if links or rs else ('not_captured', None)
    return tail, captured, None


def reconcile(path, ids, expected_through=None):
    if not isinstance(ids, list) or not ids or any(type(i) is not str or not i or len(i) > 512 or any(c.isspace() for c in i) for i in ids):
        raise ValueError('supply a nonempty JSON array of request IDs only')
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate request IDs; denominator is ambiguous')
    try:
        tail, classified, reason = read_ledger(path, set(ids), expected_through)
    except (OSError, sqlite3.Error, ValueError, TypeError):
        tail, classified, reason = None, {}, 'ledger_unavailable_or_invalid'
    rows = []
    for rid in ids:
        status, finish = classified.get(rid, ('unknown', None))
        row = {'request_id': rid, 'status': status}
        if finish is not None:
            row['finish_event'] = finish
        rows.append(row)
    counts = Counter(row['status'] for row in rows)
    return {'scope': 'supplied_observed_dot_requests_only', 'ledger_through': tail,
            'observed': len(ids), 'counts': {k: counts[k] for k in ('captured','not_captured','unknown')},
            'reason': reason, 'requests': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--db', required=True, type=Path)
    parser.add_argument('--expected-through', type=int, help='independently known minimum event boundary')
    args = parser.parse_args()
    if args.expected_through is not None and args.expected_through < 1:
        parser.error('--expected-through must be positive')
    try:
        report = reconcile(args.db, json.load(sys.stdin), args.expected_through)
    except ValueError:
        parser.error('stdin must be a nonempty JSON array of distinct request IDs only')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
