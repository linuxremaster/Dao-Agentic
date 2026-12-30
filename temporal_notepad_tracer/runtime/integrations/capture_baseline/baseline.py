"""Metadata-only, serial capture simulation. No Tracer or network access."""
import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

HOST = """
CREATE TABLE mode (seq INTEGER PRIMARY KEY, enabled INTEGER NOT NULL);
INSERT INTO mode(enabled) VALUES (1);
CREATE TABLE seen (id TEXT PRIMARY KEY, settled INTEGER NOT NULL DEFAULT 0, epoch INTEGER NOT NULL);
"""
RECEIPTS = "CREATE TABLE receipt (id TEXT PRIMARY KEY);"


def initialize(path, run, schema):
    # Do not overwrite or reopen a prior experiment for writes.
    path.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE identity (run TEXT NOT NULL)")
        db.execute("INSERT INTO identity VALUES (?)", (run,))
        db.executescript(schema)


def write(path, statement, args=()):
    with closing(sqlite3.connect(path.as_uri() + "?mode=rw", uri=True)) as db, db:
        db.execute(statement, args)


def read(path, checks):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db, db:
        # One coherent snapshot of this store, not a cross-store transaction.
        db.execute("BEGIN")
        (run,), = db.execute("SELECT run FROM identity").fetchall()
        return run, [db.execute(sql).fetchall() for sql in checks]


def simulate(root, events, run="demo"):
    root.mkdir(mode=0o700, exist_ok=False)
    host, receipts = root / "host.db", root / "receipts.db"
    initialize(host, run, HOST)
    initialize(receipts, run, RECEIPTS)
    enabled = True
    for kind, value in events:
        if kind == "mode":
            if not isinstance(value, bool):
                raise ValueError("mode must be a Boolean")
            if value != enabled:
                write(host, "INSERT INTO mode(enabled) VALUES (?)", (value,))
                enabled = value
        elif kind == "settle":
            # Acknowledged end of the observation window, not elapsed wall time.
            if enabled:
                write(host, "UPDATE seen SET settled=1 WHERE id=?", (value,))
        elif kind in ("turn", "drop", "blind", "receipt"):
            if not enabled:
                continue  # No durable off-turn ID, contents, count, or receipt.
            if kind in ("turn", "drop"):
                write(host, "INSERT OR IGNORE INTO seen(id,epoch) SELECT ?,max(seq) FROM mode", (value,))
            if kind in ("turn", "blind", "receipt"):
                write(receipts, "INSERT OR IGNORE INTO receipt(id) VALUES (?)", (value,))
        else:
            raise ValueError(f"Unknown event type: {kind}")


def reconcile(root, run="demo", ledger=None):
    try:
        host_run, (modes, seen) = read(root / "host.db", [
            "SELECT enabled FROM mode ORDER BY seq",
            "SELECT id, settled, epoch FROM seen ORDER BY id",
        ])
        if host_run != run or not modes:
            raise ValueError("invalid host run")
    except (sqlite3.Error, ValueError):
        return {"evidence": "unknown_host", "mode_history": [], "turns": {}}

    try:
        if ledger is not None:
            uncertain=set()
            saved = verified_ledger_receipts(ledger, {key for key, _, _ in seen}, uncertain=uncertain)
            evidence = "available"
        else:
            receipt_run, (rows,) = read(root / "receipts.db", [
                "SELECT id FROM receipt ORDER BY id",
            ])
            if receipt_run != run:
                raise ValueError("mismatched receipt run")
            saved = {row[0] for row in rows}
            evidence = "available"
    except (sqlite3.Error, ValueError, KeyError, TypeError, AttributeError, IndexError):
        saved = set()
        evidence = "unknown_receipts"

    turns = {
        key: ("unknown" if evidence != "available" or ledger is not None and key in uncertain else
              "captured" if key in saved else
              "gap" if settled else "pending")
        for key, settled, epoch in seen
    }
    for key in sorted(saved - turns.keys()):
        turns[key] = "unknown"  # Receipt without host witness, never infer coverage.
    return {"evidence": evidence, "mode_history": [
        "on" if enabled else "off" for enabled, in modes
    ], "turns": turns, "witness_epoch": {key: epoch for key, _, epoch in seen}}


def ledger_receipts(path, observed):
    """Classify the supplied IDs against one validated, read-only history.

    Keep the entire ledger in scope for competing claims. Never derive the
    denominator from it. Both reports use the same receipt authority.
    """
    import sys
    runtime = str(Path(__file__).resolve().parents[2])
    if runtime not in sys.path:
        sys.path.insert(0, runtime)
    from notepad import Notepad
    import evidence_authority as authority

    with closing(Notepad(path, readonly=True)) as n:
        events = n.history()
        if not events:
            return 0, {}
        n._replay(events)
    by_request = {}
    for e in events:
        if e['kind'] != 'begin':
            continue
        try:
            req = authority.request(e)
        except (ValueError, KeyError, TypeError, IndexError):
            continue
        if req in observed:
            by_request.setdefault(req, []).append(e)

    receipts = {}
    for req, preps in by_request.items():
        if len(preps) != 1:
            receipts[req] = ('INVALID', None)
            continue
        rec = authority.receipt(events, preps[0])
        finish = rec['closure']['seq'] if rec['status'] == 'COMPLETE' else None
        receipts[req] = (rec['status'], finish)
    # A stray mention is not ownership. Do not infer a definite miss from it.
    for start, _ in authority.pairs(events, authority.RECEIPT):
        args = start['action']['arguments']
        req = args.get('request_id') if isinstance(args, dict) else None
        if isinstance(req, str) and req in observed:
            receipts.setdefault(req, ('UNBOUND', None))
    return events[-1]['seq'], receipts


def verified_ledger_receipts(path, witnessed, *, uncertain=None):
    tail, receipts = ledger_receipts(path, witnessed)
    if not tail:
        raise ValueError('ledger has no initialization event')
    if uncertain is not None:
        uncertain.update(req for req, (status, _) in receipts.items() if status == 'INVALID')
    return {req for req, (status, _) in receipts.items() if status == 'COMPLETE'}


DEMO = [
    ("turn", "01-hit"), ("drop", "02-miss"), ("settle", "02-miss"),
    ("drop", "03-pending"), ("mode", False), ("mode", False),
    ("turn", "OFF-DO-NOT-STORE"), ("mode", True),
    ("turn", "04-resumed"), ("turn", "04-resumed"), ("blind", "05-receipt-only"),
]

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=["simulate", "report"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--run", default="demo")
    parser.add_argument("--ledger", type=Path, help="reconcile witness against a read-only Tracer ledger")
    args = parser.parse_args()
    root = args.directory.resolve()
    if args.command == "simulate":
        simulate(root, DEMO, args.run)
    else:
        print(json.dumps(reconcile(root, args.run, args.ledger), indent=2, sort_keys=True))
