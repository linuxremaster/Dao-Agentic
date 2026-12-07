#!/usr/bin/env python3
"""Turn memory + passive trace; not the full Dao semantic mutation gate."""
import argparse
import hashlib
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

KEEP = object()
PIN = '881ef1d3fc7bbd098b6763d88aa7c501b683f4dd'

def encode(x):
    return json.dumps(x, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False)

def digest(x):
    return hashlib.sha256(encode(x).encode()).hexdigest()

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def criterion(x):
    check(x is None or isinstance(x, str) and bool(x.strip()), 'criterion must be text or null')
    return x

def manifest(blocks):
    check(isinstance(blocks, list), 'context must be an ordered list')
    seen = set()
    out = []
    for b in blocks:
        check(isinstance(b, dict) and set(b) == {'id', 'role', 'content'}, 'block requires id, role, content')
        check(all(isinstance(v, str) for v in b.values()), 'block values must be text')
        check(b['id'].strip() and b['id'] not in seen, 'duplicate or empty block id')
        seen.add(b['id'])
        out.append({'id': b['id'], 'role': b['role'], 'hash': digest(b)})
    return out

def trace(old, new):
    # Same stable-ID comparison as the original inverse harness.
    a, b = ({v['id']: v for v in seq} for seq in (old, new))
    return {'added': [k for k in b if k not in a],
            'removed': [k for k in a if k not in b],
            'changed': [k for k in b if k in a and a[k] != b[k]],
            'reordered': [k for k in a if k in b] != [k for k in b if k in a]}

class Notepad:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.execute('PRAGMA synchronous=FULL')
        self.db.execute('CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, body TEXT NOT NULL)')

    def close(self): self.db.close()

    @contextmanager
    def atomic(self):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            yield
            self.db.execute('COMMIT')
        except BaseException:
            self.db.execute('ROLLBACK')
            raise

    def history(self):
        return [dict(seq=n, **json.loads(body)) for n, body in self.db.execute('SELECT seq, body FROM events ORDER BY seq')]

    def append(self, kind, data):
        body = {'kind': kind, 'time': datetime.now(timezone.utc).isoformat(), **data}
        return self.db.execute('INSERT INTO events(body) VALUES (?)', (encode(body),)).lastrowid

    def init(self, purpose, kernel=None):
        check(isinstance(purpose, str) and purpose.strip(), 'purpose required')
        text = None
        if kernel is not None:
            raw = Path(kernel).read_bytes()
            check(hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest() == PIN, 'kernel pin mismatch')
            text = raw.decode('utf-8')
        with self.atomic():
            check(not self.history(), 'already initialized; use a new run for a new purpose')
            self.append('init', {'purpose': purpose, 'kernel': text})

    def state(self):
        events = self.history()
        check(events and events[0]['kind'] == 'init', 'initialize first')
        s = {'purpose': events[0]['purpose'], 'criterion': None, 'turn': 0,
             'pending': False, 'manifest': [], 'last_output_ref': None}
        for e in events[1:]:
            if e['kind'] == 'begin':
                s.update(turn=e['turn'], pending=True, criterion=e['criterion'], manifest=e['manifest'])
            elif e['kind'] == 'finish':
                s.update(pending=False, criterion=e['criterion'], last_output_ref=e['seq'])
            elif e['kind'] == 'abort':
                s['pending'] = False
        return s

    def begin(self, blocks, current=KEEP, feedback=True):
        m = manifest(blocks)
        with self.atomic():
            s = self.state()
            check(not s['pending'], 'unfinished turn; recover or explicitly abort')
            c = s['criterion'] if current is KEEP else criterion(current)
            d = trace(s['manifest'], m)
            packet = {'turn': s['turn']+1, 'purpose': s['purpose'], 'criterion': c,
                      'kernel': self.history()[0]['kernel'], 'context': blocks,
                      'last_output_ref': s['last_output_ref'],
                      'trace': d if feedback else None,
                      'coverage': 'HOST_PREPARED_CONTEXT_ONLY'}
            self.append('begin', {'turn': packet['turn'], 'criterion': c, 'manifest': m,
                                  'trace': d, 'packet': packet})
            return packet

    def finish(self, turn, response, current=KEEP):
        check(isinstance(response, str), 'visible response text required')
        with self.atomic():
            s = self.state()
            check(s['pending'] and s['turn'] == turn, 'wrong/no pending turn')
            c = s['criterion'] if current is KEEP else criterion(current)
            self.append('finish', {'turn': turn, 'criterion': c, 'response': response})
            return self.state()

    def abort(self, turn, reason):
        check(isinstance(reason, str) and reason.strip(), 'reason required')
        with self.atomic():
            s = self.state()
            check(s['pending'] and s['turn'] == turn, 'wrong/no pending turn')
            self.append('abort', {'turn': turn, 'reason': reason})

    def packet(self):
        with self.atomic():
            events = self.history()
            check(self.state()['pending'], 'no pending turn')
            return next(e['packet'] for e in reversed(events) if e['kind'] == 'begin')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', default='notepad.db')
    sub = p.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('init'); a.add_argument('--purpose', required=True); a.add_argument('--kernel')
    a = sub.add_parser('begin'); a.add_argument('--context', required=True); a.add_argument('--no-feedback', action='store_true')
    b = sub.add_parser('finish'); b.add_argument('--turn', type=int, required=True); b.add_argument('--response', required=True)
    for x in (a,b):
        g=x.add_mutually_exclusive_group(); g.add_argument('--criterion', default=KEEP); g.add_argument('--release', action='store_true')
    a = sub.add_parser('abort'); a.add_argument('--turn', type=int, required=True); a.add_argument('--reason', required=True)
    for name in ('view','history','packet'): sub.add_parser(name)
    a = p.parse_args(); n = Notepad(a.db)
    try:
        if a.cmd == 'init': n.init(a.purpose,a.kernel); out=n.state()
        elif a.cmd == 'begin': out=n.begin(json.loads(Path(a.context).read_text(encoding='utf-8')), None if a.release else a.criterion, not a.no_feedback)
        elif a.cmd == 'finish': out=n.finish(a.turn,Path(a.response).read_bytes().decode('utf-8'),None if a.release else a.criterion)
        elif a.cmd == 'abort': n.abort(a.turn,a.reason); out=n.state()
        elif a.cmd == 'view': out=n.state()
        elif a.cmd == 'history': out=n.history()
        else: out=n.packet()
        print(json.dumps(out,ensure_ascii=True,indent=2))
    except (ValueError, OSError, sqlite3.Error) as e: p.exit(2, f'{e}\n')
    finally: n.close()

if __name__ == '__main__': main()
