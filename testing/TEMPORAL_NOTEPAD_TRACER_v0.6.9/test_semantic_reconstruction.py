"""Stewardship reconstruction checks for semantic ACTIVE_GATE transitions."""
import hashlib
import json
import unittest
from pathlib import Path
from notepad import epistemic_gate

ROOT = Path(__file__).resolve().parent

def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()

def load_spec(name):
    return json.loads((ROOT / name).read_text(encoding="utf-8"))

def endpoint_bytes(spec, key):
    return (ROOT / spec[key]["path"]).resolve().read_bytes()

def apply_forward(predecessor, spec):
    remove = spec["remove_suffix"].encode("utf-8")
    append = spec["append_suffix"].encode("utf-8")
    if not predecessor.endswith(remove):
        raise AssertionError("predecessor suffix mismatch")
    return predecessor[:-len(remove)] + append

def apply_reverse(successor, spec):
    remove = spec["remove_suffix"].encode("utf-8")
    append = spec["append_suffix"].encode("utf-8")
    if not successor.endswith(append):
        raise AssertionError("successor suffix mismatch")
    return successor[:-len(append)] + remove

class SemanticReconstructionTests(unittest.TestCase):
    SPECS = (
        "SEMANTIC_RECONSTRUCTION_v0.6.7_TO_v0.6.8.json",
        "SEMANTIC_RECONSTRUCTION_v0.6.8_TO_v0.6.9.json",
    )

    def test_forward_and_reverse_exact_endpoint_reconstruction(self):
        for name in self.SPECS:
            with self.subTest(name=name):
                spec = load_spec(name)
                old = endpoint_bytes(spec, "from")
                new = endpoint_bytes(spec, "to")
                self.assertEqual(sha256_bytes(old), spec["from"]["sha256"])
                self.assertEqual(sha256_bytes(new), spec["to"]["sha256"])
                self.assertEqual(len(old) - len(spec["remove_suffix"].encode("utf-8")),
                                 spec["common_prefix_utf8_bytes"])
                self.assertEqual(apply_forward(old, spec), new)
                self.assertEqual(apply_reverse(new, spec), old)

    def test_reconstruction_tracks_runtime_gate_bytes(self):
        for version in ("0.6.7", "0.6.8", "0.6.9"):
            with self.subTest(version=version):
                if version == "0.6.9":
                    path = ROOT / "ACTIVE_GATE.txt"
                else:
                    path = ROOT.parent / ("TEMPORAL_NOTEPAD_TRACER_v" + version) / "ACTIVE_GATE.txt"
                self.assertEqual(
                    epistemic_gate(version)["requirement"],
                    path.read_text(encoding="utf-8").strip(),
                )

if __name__ == "__main__":
    unittest.main()
