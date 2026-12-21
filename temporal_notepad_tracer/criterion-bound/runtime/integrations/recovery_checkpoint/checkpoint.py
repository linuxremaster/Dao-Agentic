# SPDX-License-Identifier: MPL-2.0
"""Count recorded closures and retain recovery checkpoint receipts."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import zipfile

PERIOD = 10
RUNTIME = Path(__file__).resolve().parents[2]


def rows(db, check=False):
    with sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True) as c:
        if check and c.execute('pragma integrity_check').fetchone() != ('ok',):
            raise ValueError('SQLite integrity check failed')
        return c.execute('select seq,cast(body as blob) from events order by seq').fetchall()


def prefix_digest(records):
    h = hashlib.sha256()
    for seq, body in records:
        h.update(seq.to_bytes(8, 'big') + len(body).to_bytes(8, 'big') + body)
    return h.hexdigest()


def closed(records):
    return sum(json.loads(body)['kind'] in ('finish', 'abort') for _, body in records)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def status(db, receipts):
    records = rows(db)
    n = closed(records)
    covered = 0
    ignored = []
    for p in sorted(receipts.glob('*.json')):
        try:
            r = json.loads(p.read_bytes())
            prefix = [row for row in records if row[0] <= r['last_event']]
            if (not prefix or prefix[-1][0] != r['last_event']
                    or prefix_digest(prefix) != r['prefix_sha256']
                    or closed(prefix) != r['closed_turns']
                    or not r['external_ref'] or not r['archive_sha256']):
                raise ValueError('receipt does not match this run')
            covered = max(covered, closed(prefix) // PERIOD * PERIOD)
        except (OSError, ValueError, TypeError, KeyError, OverflowError) as exc:
            ignored.append({'file': p.name, 'reason': str(exc)})
    milestone = n // PERIOD * PERIOD
    return {'closed_turns': n, 'last_event': records[-1][0] if records else None,
            'covered_milestone': covered, 'due_milestone': milestone if milestone > covered else None,
            'next_milestone': (n // PERIOD + 1) * PERIOD, 'ignored_receipts': ignored}


def acknowledge(db, receipts, archive, readback, external_ref, handoff):
    sha = digest(archive)
    if sha != digest(readback) or not external_ref.strip() or archive.resolve() == readback.resolve():
        raise ValueError('independent archive readback and external reference required')
    with tempfile.TemporaryDirectory() as t, zipfile.ZipFile(readback) as z:
        names = z.namelist()
        inventory = {}
        for line in z.read('BUNDLE_SHA256SUMS.txt').decode('utf-8').splitlines():
            expected, name = line.split('  ', 1)
            if name in inventory or hashlib.sha256(z.read(name)).hexdigest() != expected:
                raise ValueError('invalid archived inventory: ' + name)
            inventory[name] = expected
        if len(names) != len(set(names)) or set(names) != set(inventory) | {'BUNDLE_SHA256SUMS.txt'}:
            raise ValueError('archive fileset mismatch')
        handoff_path = 'snapshot/evidence/' + handoff
        if handoff_path not in z.namelist() or not z.read(handoff_path).strip():
            raise ValueError('handoff missing from archived evidence')
        snap = Path(t) / 'state.sqlite'
        snap.write_bytes(z.read('snapshot/state.sqlite'))
        archived = rows(snap, check=True)
    live = rows(db, check=True)
    if not archived or live[:len(archived)] != archived:
        raise ValueError('archive is not an exact prefix of this run')
    receipt = {'last_event': archived[-1][0], 'closed_turns': closed(archived),
               'prefix_sha256': prefix_digest(archived), 'archive_sha256': sha,
               'external_ref': external_ref, 'handoff': handoff_path}
    receipts.mkdir(parents=True, exist_ok=True)
    path = receipts / (str(receipt['last_event']) + '-' + sha + '.json')
    payload = json.dumps(receipt, sort_keys=True, indent=2) + '\n'
    if path.exists():
        if path.read_text() != payload:
            raise ValueError('conflicting receipt')
    else:
        with tempfile.TemporaryDirectory(dir=receipts) as t:
            temp = Path(t) / 'receipt.json'
            temp.write_text(payload)
            os.link(temp, path)
    return receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', required=True, type=Path)
    p.add_argument('--receipts', required=True, type=Path)
    sub = p.add_subparsers(dest='cmd', required=True)
    sub.add_parser('status')
    q = sub.add_parser('ack'); q.add_argument('--archive', required=True, type=Path)
    q.add_argument('--readback', required=True, type=Path); q.add_argument('--external-ref', required=True)
    q.add_argument('--handoff', required=True, help='path relative to snapshot/evidence')
    q = sub.add_parser('run'); q.add_argument('--bridge', action='store_true')
    q.add_argument('command', nargs=argparse.REMAINDER)
    a = p.parse_args()
    if a.cmd == 'run':
        print(json.dumps(status(a.db, a.receipts)), file=sys.stderr, flush=True)
        script = RUNTIME / ('integrations/chat_feedback/chat_feedback.py' if a.bridge else 'notepad.py')
        cmd = [sys.executable, '-B', str(script), '--db', str(a.db)]
        if a.bridge:
            cmd += ['--tracer-dir', str(RUNTIME)]
        result = subprocess.run(cmd + a.command)
        print(json.dumps(status(a.db, a.receipts)), file=sys.stderr, flush=True)
        sys.exit(result.returncode)
    result = status(a.db, a.receipts) if a.cmd == 'status' else acknowledge(
        a.db, a.receipts, a.archive, a.readback, a.external_ref, a.handoff)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
