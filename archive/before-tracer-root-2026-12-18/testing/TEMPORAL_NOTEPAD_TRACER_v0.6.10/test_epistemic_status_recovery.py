"""Mechanical checks for load-bearing epistemic-status recovery semantics."""
import unittest
from pathlib import Path
from notepad import VERSION, epistemic_gate, require_epistemic_gate

ROOT = Path(__file__).resolve().parent

class EpistemicStatusRecoveryTests(unittest.TestCase):
    def test_historical_trigger_and_consolidated_scope(self):
        g = epistemic_gate("0.6.9")["requirement"]
        self.assertEqual(VERSION, "0.6.10")
        for label in ("UNKNOWN", "INFERRED", "HYPOTHETICAL", "UNVERIFIED", "ASSUMED"):
            self.assertIn(label, g)
        for phrase in (
            "load-bearing to the next material judgment or action",
            "search or recover relevant evidence before relying on it",
            "supporting, narrowing, contradicting, invalidating, or leaving the proposition unresolved",
            "do not search only for confirmation",
            "update the proposition's reported epistemic status and evidence binding",
            "Non-load-bearing uncertainty does not create a search, update, citation, or recording duty",
            "does not determine semantic sufficiency or truth",
        ):
            self.assertIn(phrase, g)
        self.assertEqual(g, (ROOT.parent / "TEMPORAL_NOTEPAD_TRACER_v0.6.9" / "ACTIVE_GATE.txt").read_text().strip())
        current = epistemic_gate()["requirement"]
        self.assertIn("resolution of an empirical premise is requisite", current)
        self.assertIn("only if worth total intervention burden", current)
        self.assertIn("Established contextual support may justify defeasible inference", current)
        self.assertNotIn("INFERRED", current)

    def test_v068_gate_is_preserved_as_distinct_replay_target(self):
        old = epistemic_gate("0.6.8")
        new = epistemic_gate()
        self.assertNotEqual(old, new)
        self.assertIn("search or recover relevant evidence before relying on it", old["requirement"])
        self.assertNotIn("are not action selection", old["requirement"])
        require_epistemic_gate({"epistemic_gate": old}, "0.6.8")

    def test_current_gate_rejects_v068_gate(self):
        with self.assertRaisesRegex(ValueError, "required epistemic gate"):
            require_epistemic_gate({"epistemic_gate": epistemic_gate("0.6.8")})

    def test_trigger_does_not_install_confirmation_or_truth_oracle(self):
        g = epistemic_gate("0.6.9")["requirement"]
        self.assertIn("do not search only for confirmation", g)
        self.assertIn("preserve the unresolved status", g)
        self.assertIn("does not determine semantic sufficiency or truth", g)

if __name__ == "__main__":
    unittest.main()
