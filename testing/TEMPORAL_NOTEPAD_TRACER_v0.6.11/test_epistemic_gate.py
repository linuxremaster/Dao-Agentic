"""Mechanical packet gate tests. No inference or behavioral claim."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from notepad import Notepad, epistemic_gate, require_epistemic_gate
from trace_graph import project

ROOT = Path(__file__).resolve().parent

class EpistemicGateTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'run.db'
        self.n = Notepad(self.path)
        self.addCleanup(self.n.close)

    def test_active_even_without_kernel_criterion_or_feedback(self):
        self.n.init('work')
        p = self.n.begin([], feedback=False)
        self.assertEqual(p['epistemic_gate'], epistemic_gate())
        self.assertEqual(p['epistemic_gate']['formula'], 'r_t = P(X_t, B_t)')
        self.assertIn('Do not infer source absence', p['epistemic_gate']['requirement'])
        self.assertIn('The outcome remains open', p['epistemic_gate']['requirement'])
        self.assertIsNone(p['kernel_ref'])
        self.assertIsNone(p['comparisons'])
        self.assertIsNone(p['current_declaration']['value'])
        self.assertEqual(self.n.packet(), p)
        self.assertEqual(self.n.resume()['pending_packet_gate_status'], 'PRESENT_IN_RECORDED_PACKET')

    def test_criterion_changes_and_release_do_not_remove_invariant(self):
        self.n.init('work')
        a = self.n.begin([], 'white visible')
        self.n.finish(1, 'white', 'another criterion')
        b = self.n.begin([], None)
        self.assertEqual(a['epistemic_gate'], b['epistemic_gate'])
        self.assertEqual(b['current_declaration']['status'], 'RELEASED')
        self.n.finish(2, 'any outcome, no required recitation')
        self.assertEqual(self.n.resume()['pending_packet_gate_status'], 'NO_PENDING_PACKET')

    def test_gate_rejects_missing_or_changed_packet(self):
        self.n.init('work'); self.n.begin([])
        raw = self.n.raw_event(2)
        for change in ('missing', 'different_formula', 'different_requirement'):
            with self.subTest(change=change):
                e = json.loads(raw)
                if change == 'missing': del e['packet']['epistemic_gate']
                elif change == 'different_formula': e['packet']['epistemic_gate']['formula'] = 'J ~ K'
                else: e['packet']['epistemic_gate']['requirement'] = 'optional'
                self.n.db.execute('UPDATE events SET body=? WHERE seq=2', (json.dumps(e),))
                with self.assertRaisesRegex(ValueError, 'required epistemic gate missing or altered'): self.n.packet()
                with self.assertRaisesRegex(ValueError, 'required epistemic gate missing or altered'): self.n.finish(1, 'text')
                self.assertEqual(len(self.n.history()), 2)
        self.n.db.execute('UPDATE events SET body=? WHERE seq=2', (raw.decode(),))
        self.n.finish(1, 'text')

    def test_gate_is_not_a_semantic_validator(self):
        with self.assertRaises(ValueError): require_epistemic_gate({})
        self.n.init('work'); self.n.begin([])
        self.n.finish(1, 'White visible, therefore black absent.')
        self.assertEqual(self.n.event(3)['response'], 'White visible, therefore black absent.')
        self.assertEqual(self.n.state()['provider_delivery'], 'UNKNOWN')

    def test_real_v06_pending_recovery_and_old_bytes(self):
        rows = (ROOT / 'legacy_v06_fixture.jsonl').read_bytes().splitlines()
        self.n.db.executemany('INSERT INTO events(body) VALUES (?)', [(r.decode(),) for r in rows])
        pending = self.n.packet()
        self.assertNotIn('epistemic_gate', pending)
        self.assertEqual(self.n.resume()['pending_packet_gate_status'], 'LEGACY_PACKET_NOT_GATED')
        self.assertEqual(self.n.resume()['epistemic_gate'], epistemic_gate())
        self.n.finish(2, 'historical pending completed')
        p = self.n.begin([], cycles=[5])
        self.assertEqual(p['epistemic_gate'], epistemic_gate())
        self.assertEqual(p['recovered_cycles'][0]['cycle']['representation_status'], 'NOT_EVALUATED')
        self.assertEqual(self.n.packet(2), pending)
        self.assertEqual([self.n.raw_event(i) for i in range(1, len(rows)+1)], rows)
        self.assertEqual(project(self.path, 7)['coverage']['selection_event_boundary'], 7)

    def test_cli_packet_and_resume_gate(self):
        self.n.init('work')
        context = self.path.with_name('context.json'); context.write_text('[]')
        def cli(*args):
            r = subprocess.run([sys.executable, str(ROOT/'notepad.py'), '--db', str(self.path), *args], capture_output=True, check=True)
            return json.loads(r.stdout)
        p = cli('begin', '--context', str(context), '--release', '--no-feedback')
        self.assertEqual(p['epistemic_gate'], epistemic_gate())
        self.assertEqual(cli('packet'), p)
        self.assertEqual(cli('resume')['epistemic_gate'], epistemic_gate())

if __name__ == '__main__': unittest.main()
