"""Mechanical checks for semantics/criterion/action non-substitution."""
import unittest
from pathlib import Path
from notepad import VERSION, epistemic_gate, require_epistemic_gate

ROOT = Path(__file__).resolve().parent

class SemanticActionBoundaryTests(unittest.TestCase):
    def test_historical_gate_preserved_and_candidate_boundary(self):
        g = epistemic_gate("0.6.9")["requirement"]
        self.assertEqual(VERSION, "0.6.10")
        for phrase in (
            "are not B_t",
            "are not the objective",
            "are not action authorization",
            "are not action selection",
            "do not supply, replace, or stabilize that criterion",
            "standing boilerplate",
            "a recurring closing paragraph",
            "a ritual disclaimer",
            "a substitute objective",
            "only when it is load-bearing to the current judgment or action",
            "Semantics constrain representation and recovery; they do not determine what action should be taken",
        ):
            self.assertIn(phrase, g)
        self.assertEqual(g, (ROOT.parent / "TEMPORAL_NOTEPAD_TRACER_v0.6.9" / "ACTIVE_GATE.txt").read_text().strip())
        self.assertIn("not the objective or action selection", epistemic_gate()["requirement"])
        self.assertIn("not action authorization", epistemic_gate()["requirement"])

    def test_v068_gate_is_exact_replay_target(self):
        old = epistemic_gate("0.6.8")
        new = epistemic_gate()
        self.assertNotEqual(old, new)
        self.assertIn("search or recover relevant evidence before relying on it", old["requirement"])
        self.assertNotIn("standing boilerplate", old["requirement"])
        require_epistemic_gate({"epistemic_gate": old}, "0.6.8")

    def test_current_gate_rejects_v068_packet_gate(self):
        with self.assertRaisesRegex(ValueError, "required epistemic gate"):
            require_epistemic_gate({"epistemic_gate": epistemic_gate("0.6.8")})

if __name__ == "__main__":
    unittest.main()
