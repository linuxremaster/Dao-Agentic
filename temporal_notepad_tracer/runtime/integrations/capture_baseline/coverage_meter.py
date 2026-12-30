#!/usr/bin/env python3
"""Reconcile independently observed Dot request IDs with qualified bridge receipts."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sqlite3
import sys

if __package__:
    from .baseline import ledger_receipts
else:
    from baseline import ledger_receipts


def read_ledger(path, ids, expected_through):
    tail, receipts = ledger_receipts(path, ids)
    if not tail or (expected_through is not None and tail < expected_through):
        return tail, {}, 'ledger_boundary_unconfirmed'
    classified = {}
    for rid in ids:
        if rid not in receipts:
            classified[rid] = ('not_captured', None)
        else:
            status, finish = receipts[rid]
            classified[rid] = ('captured', finish) if status == 'COMPLETE' else ('unknown', None)
    return tail, classified, None


def reconcile(path, ids, expected_through=None):
    if not isinstance(ids, list) or not ids or any(type(i) is not str or not i or len(i) > 512 or any(c.isspace() for c in i) for i in ids):
        raise ValueError('supply a nonempty JSON array of request IDs only')
    if len(ids) != len(set(ids)):
        raise ValueError('duplicate request IDs; denominator is ambiguous')
    try:
        tail, classified, reason = read_ledger(path, set(ids), expected_through)
    except (OSError, sqlite3.Error, ValueError, TypeError, KeyError, IndexError, AttributeError):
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
