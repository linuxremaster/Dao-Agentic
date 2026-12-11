"""Mechanical regression probes. No reasoning or participant scoring."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from notepad import Notepad, PIN, manifest, kernel_blob
from trace_graph import project

class Recovery(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'trace.db'
        self.n = Notepad(self.path)
        self.addCleanup(self.n.close)
        self.n.init('purpose', Path(__file__).with_name('DAO_ENVIRONMENT_PLUS_NOTEPAD.md'))

    def mutate(self, seq, fn):
        e = self.n.event(seq)
        e.pop('seq')
        fn(e)
        self.n.db.execute('UPDATE events SET body=? WHERE seq=?', (json.dumps(e), seq))

    def test_actual_kernel_binding(self):
        self.assertEqual(self.n.resume()['kernel_ref']['git_blob'], PIN)
        self.assertEqual(kernel_blob(self.n.event(1)['kernel']), PIN)
        self.mutate(1, lambda e: e.update(kernel='wrong'))
        with self.assertRaisesRegex(ValueError, 'retained kernel pin mismatch'):
            self.n.resume()

    def test_kernel_claim_mismatch(self):
        self.mutate(1, lambda e: e.update(kernel_git_blob='wrong'))
        with self.assertRaisesRegex(ValueError, 'retained kernel binding mismatch'):
            self.n.resume()

    def test_init_format(self):
        self.mutate(1, lambda e: e.update(format_version='999'))
        with self.assertRaisesRegex(ValueError, 'unknown init format'):
            self.n.resume()

    def test_unknown_event(self):
        self.n.append('unknown', {})
        with self.assertRaisesRegex(ValueError, 'unknown event kind'):
            self.n.resume()

    def test_impossible_finish(self):
        self.n.begin([])
        self.n.finish(1, 'done')
        self.mutate(3, lambda e: e.update(turn=999))
        with self.assertRaisesRegex(ValueError, 'invalid closure transition'):
            self.n.resume()

    def test_packet_event_mismatch(self):
        self.n.begin([])
        self.mutate(2, lambda e: e['packet'].update(current_declaration={'status':'DECLARED','value':'different'}))
        with self.assertRaisesRegex(ValueError, 'packet/event mismatch'):
            self.n.packet(1)

    def test_aborted_baseline_rejected(self):
        self.n.begin([], 'A'); self.n.finish(1, 'done', 'C')
        self.n.begin([], 'B'); self.n.abort(2, 'not sent')
        self.n.begin([])
        self.mutate(6, lambda e: e['comparisons']['last_completed_preparation'].update(event_ref=4))
        with self.assertRaisesRegex(ValueError, 'invalid recorded comparison baseline/delta'):
            project(self.path, 6)

    def test_prior_and_closure(self):
        self.n.begin([], 'A'); self.n.finish(1, 'done', 'C')
        self.n.begin([], 'B'); self.n.abort(2, 'not sent')
        s = self.n.resume()
        self.assertEqual(s['latest_preparation_closure_ref'], 5)
        self.assertEqual(s['latest_preparation_closure_kind'], 'abort')
        self.assertEqual(s['prior_criterion']['event_ref'], 3)
        g = project(self.path)
        self.assertEqual({e['type']:e['to'] for e in g['edges']}['prior_criterion_source'], 'event:3')
        self.n.begin([])
        self.assertIsNone(self.n.resume()['latest_preparation_closure_ref'])
        self.assertEqual({e['type']:e['to'] for e in project(self.path, 6)['edges']}['prior_criterion_source'], 'event:3')

    def test_payload_identity(self):
        a,b = manifest([{'id':'a','role':'data','content':'same'},{'id':'b','role':'data','content':'same'}])
        self.assertEqual(a['payload_hash'], b['payload_hash'])
        self.assertNotEqual(a['hash'], b['hash'])

    def test_serialization(self):
        p = self.n.begin([])
        self.assertEqual(json.dumps(p, sort_keys=True), json.dumps(self.n.packet(1), sort_keys=True))

    def test_historical_boundary(self):
        self.n.begin([]); self.n.finish(1,'ok'); self.n.begin([])
        before=project(self.path,4); self.n.abort(2,'not sent'); after=project(self.path,4)
        self.assertEqual(before['nodes'],after['nodes'])
        self.assertEqual(before['edges'],after['edges'])
        self.assertEqual(before['coverage']['selection_event_boundary'],after['coverage']['selection_event_boundary'])
        self.assertNotEqual(before['coverage']['local_event_tail'],after['coverage']['local_event_tail'])

if __name__ == '__main__': unittest.main()
