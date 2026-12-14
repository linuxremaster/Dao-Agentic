"""Structural exposure checks; no claim about model judgment."""
import unittest
from pathlib import Path
from notepad import Notepad, epistemic_gate, require_epistemic_gate

class ConsolidatedExposureTests(unittest.TestCase):
    def test_prepared_gate_once_and_explicit_readback(self):
        n = Notepad(':memory:')
        self.addCleanup(n.close)
        n.init('Synthetic test')
        self.assertNotIn('epistemic_gate', n.state())
        p = n.begin([], feedback=False)
        self.assertEqual(p['epistemic_gate'], epistemic_gate())
        self.assertEqual(p['epistemic_gate']['formula'], 'r_t = P(X_t, B_t)')
        self.assertNotIn(p['epistemic_gate']['formula'], p['epistemic_gate']['requirement'])
        self.assertEqual(p['epistemic_gate']['requirement'], (Path(__file__).parent / 'ACTIVE_GATE.txt').read_text().strip())
        self.assertNotIn('epistemic_gate', n.state())
        self.assertEqual(n.packet(), p)
        self.assertNotIn('epistemic_gate', n.finish(1, 'Historical response'))
        rich = n.resume()
        self.assertEqual(rich['history_review']['last_completed_turn']['response'], 'Historical response')
        self.assertEqual(rich['epistemic_gate'], epistemic_gate())

    def test_previous_gate_cannot_be_relabelled(self):
        with self.assertRaisesRegex(ValueError, 'required epistemic gate'):
            require_epistemic_gate({'epistemic_gate': epistemic_gate('0.6.9')})
        require_epistemic_gate({'epistemic_gate': epistemic_gate('0.6.9')}, '0.6.9')

if __name__ == '__main__':
    unittest.main()
