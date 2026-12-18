"""Disposable regression fixtures for the Dot v0.3 recovery branch."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest

from notepad import Notepad
from trace_graph import project

ROOT = Path(__file__).resolve().parent


class CohortRecovery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'test.db'
        self.n = Notepad(self.path)
        self.addCleanup(self.n.close)
        self.n.init('synthetic fixture')

    def mutate(self, seq, fn):
        e = self.n.event(seq)
        e.pop('seq')
        fn(e)
        self.n.db.execute('UPDATE events SET body=? WHERE seq=?', (json.dumps(e), seq))

    def test_exact_turn_type_before_mutation(self):
        self.n.begin([])
        before = self.path.read_bytes()
        for turn in (True, 1.0, '1', 0):
            for call in (self.n.finish, self.n.abort):
                with self.subTest(turn=turn, call=call), self.assertRaisesRegex(ValueError, 'invalid turn'):
                    call(turn, 'fixture')
        self.assertTrue(self.n.resume()['pending'])
        self.assertEqual(self.path.read_bytes(), before)
        self.n.finish(1, 'legitimate response')
        self.assertFalse(self.n.resume()['pending'])

    def test_replay_and_graph_reject_float_ref(self):
        self.n.begin([])
        self.n.finish(1, 'done')
        self.n.begin([])
        def alter(e):
            e['comparisons']['latest_preparation']['event_ref'] = 2.0
            e['packet']['comparisons']['latest_preparation']['event_ref'] = 2.0
        self.mutate(4, alter)
        for read in (self.n.resume, lambda: self.n.packet(2), lambda: project(self.path, 4)):
            with self.subTest(read=read), self.assertRaisesRegex(ValueError, 'invalid recorded comparison'):
                read()

    def test_packet_only_reference_type_mismatch(self):
        self.n.begin([])
        self.n.finish(1, 'done', 'C')
        self.n.begin([])
        self.mutate(4, lambda e: e['packet']['prior_criterion'].update(event_ref=3.0))
        with self.assertRaisesRegex(ValueError, 'packet/event mismatch'):
            self.n.packet(2)

    def test_historical_prefix_read_survives_later_corruption(self):
        expected = self.n.begin([])
        self.n.finish(1, 'done')
        malformed = 'not JSON\n  original spacing '
        self.n.db.execute('INSERT INTO events(body) VALUES (?)', (malformed,))
        before = self.path.read_bytes()
        self.assertEqual(self.n.packet(1), expected)
        graph = project(self.path, 2)
        self.assertEqual(graph['coverage']['selection_event_boundary'], 2)
        self.assertEqual(graph['coverage']['local_event_tail'], 4)
        for read in (self.n.resume, self.n.packet, lambda: self.n.packet(2)):
            with self.subTest(read=read), self.assertRaises(json.JSONDecodeError):
                read()
        self.assertEqual(self.n.raw_event(4), malformed.encode())
        cli = [sys.executable, str(ROOT/'notepad.py'), '--db', str(self.path)]
        parsed = subprocess.run(cli + ['packet', '--turn', '1'], capture_output=True, check=True)
        self.assertEqual(json.loads(parsed.stdout), expected)
        raw = subprocess.run(cli + ['raw-event', '--seq', '4'], capture_output=True, check=True)
        self.assertEqual(raw.stdout, malformed.encode())
        self.assertEqual(self.path.read_bytes(), before)

    def test_time_diagnostics_do_not_invent_time_or_block_recovery(self):
        self.n.begin([])
        self.n.finish(1, 'done')
        self.mutate(2, lambda e: e.update(time='no timezone or date'))
        self.mutate(3, lambda e: e.pop('time'))
        self.assertEqual(self.n.resume()['recorded_time_issues'],
                         [{'event_ref': 2, 'status': 'INVALID'}, {'event_ref': 3, 'status': 'MISSING'}])
        g = project(self.path)
        states = {n['id']: n['recorded_time_status'] for n in g['nodes'] if 'seq' in n}
        self.assertEqual(states, {'event:2': 'INVALID', 'event:3': 'MISSING'})
        self.assertNotIn('time', self.n.event(3))

    @unittest.skipUnless(os.name == 'posix', 'POSIX mode bits only')
    def test_private_creation_does_not_chmod_existing_database(self):
        dst = self.path.with_name('permissions.db')
        old = os.umask(0)
        try:
            with closing(Notepad(dst)) as n:
                n.init('fixture')
            self.assertEqual(stat.S_IMODE(dst.stat().st_mode), 0o600)
            dst.chmod(0o640)
            with closing(Notepad(dst)) as n:
                self.assertEqual(n.resume()['turn'], 0)
            self.assertEqual(stat.S_IMODE(dst.stat().st_mode), 0o640)
        finally:
            os.umask(old)

    def test_sqlite_snapshot_recovers_exact_prefix_in_fresh_directory(self):
        packet = self.n.begin([], 'A')
        self.n.finish(1, 'done', 'C')
        self.n.begin([], 'B')
        self.n.abort(2, 'not submitted')
        before = self.path.read_bytes()
        dst = self.path.parent / 'fresh' / 'restored.db'
        dst.parent.mkdir()
        with closing(sqlite3.connect(dst)) as d:
            self.n.db.backup(d)
            self.assertEqual(d.execute('PRAGMA integrity_check').fetchone()[0], 'ok')
        with closing(Notepad(dst, readonly=True)) as restored:
            self.assertEqual(restored.packet(1), packet)
            self.assertEqual(restored.resume()['prior_criterion']['event_ref'], 3)
            self.assertEqual(restored.resume()['latest_preparation_closure_ref'], 5)
            for seq in range(1, 6):
                self.assertEqual(restored.raw_event(seq), self.n.raw_event(seq))
        self.assertEqual(self.path.read_bytes(), before)
