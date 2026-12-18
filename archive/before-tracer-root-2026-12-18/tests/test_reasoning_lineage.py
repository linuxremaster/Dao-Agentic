import hashlib
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from verify_reasoning_lineage import parse, verify


class LineageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.repo = Path(self.tmp.name)
        self.git("init", "-q")
        self.git("config", "user.name", "Fixture")
        self.git("config", "user.email", "fixture@example.invalid")
        self.git("config", "commit.gpgsign", "false")
        self.record = {"schema": "dao-reasoning-lineage-v0.1", "mode": "DECLARED",
                       "x": [self.write("x", b"source")], "b": self.write("b", b"criterion"),
                       "p": self.write("p", b"mapping"), "r": self.write("r", b"view"),
                       "k": None, "parent": None}
        self.first = self.commit(self.record)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], stderr=subprocess.PIPE).decode().strip()

    def write(self, path, raw):
        (self.repo / path).write_bytes(raw)
        return {"commit": "self", "path": path, "sha256": hashlib.sha256(raw).hexdigest()}

    def commit(self, record):
        ref = self.write("record.json", json.dumps(record).encode())
        self.git("add", ".")
        self.git("commit", "-qm", "record")
        ref["commit"] = self.git("rev-parse", "HEAD")
        return ref

    def test_genesis_and_successor(self):
        self.assertEqual(verify(self.repo, self.first)["records"], 1)
        self.record["parent"] = self.first
        self.assertEqual(verify(self.repo, self.commit(self.record))["records"], 2)

    def test_each_bound_role_detects_wrong_bytes(self):
        for field in ("x", "b", "p", "r", "k"):
            with self.subTest(field=field):
                bad = {**self.record, field: [{**self.record["x"][0], "sha256": "0" * 64}] if field == "x"
                       else {**self.record["p"], "sha256": "0" * 64}}
                with self.assertRaises(ValueError):
                    verify(self.repo, self.commit(bad))

    def test_rewritten_head_fails_old_checkpoint(self):
        changed = {**self.record, "r": self.write("r", b"changed view")}
        rewritten = self.commit(changed)
        self.assertTrue(verify(self.repo, rewritten)["ok"])
        with self.assertRaises(ValueError):
            verify(self.repo, {**self.first, "commit": rewritten["commit"]})
        self.assertTrue(verify(self.repo, self.first)["ok"])

    def test_previous_checkpoint_required_in_candidate_lineage(self):
        self.record["parent"] = self.first
        second = self.commit(self.record)
        self.assertTrue(verify(self.repo, second, self.first)["ok"])
        with self.assertRaises(ValueError):
            verify(self.repo, self.first, second)
        fresh = self.commit({**self.record, "parent": None})
        with self.assertRaises(ValueError):
            verify(self.repo, fresh, second)

    def test_wrong_parent_digest(self):
        with self.assertRaises(ValueError):
            verify(self.repo, self.commit({**self.record, "parent": {**self.first, "sha256": "0" * 64}}))

    def test_nonancestor_parent(self):
        other = self.commit({**self.record, "k": self.record["p"]})
        self.git("checkout", "--detach", self.first["commit"])
        with self.assertRaises(subprocess.CalledProcessError):
            verify(self.repo, self.commit({**self.record, "parent": other}))

    def test_missing_source(self):
        with self.assertRaises(subprocess.CalledProcessError):
            verify(self.repo, self.commit({**self.record, "b": {**self.record["b"], "path": "missing"}}))

    def test_duplicate_json(self):
        with self.assertRaises(ValueError):
            parse(b'{"x":1,"x":2}')

    def test_checkpoint_self_or_null_fails(self):
        for checkpoint in ({**self.first, "commit": "self"}, None):
            with self.assertRaises(ValueError):
                verify(self.repo, checkpoint)


if __name__ == "__main__":
    unittest.main()
