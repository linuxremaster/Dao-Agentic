"""Synthetic regression checks; no live ledger or external service access."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from notepad import Notepad
import operational_handoff as handoff

RUNTIME = Path(__file__).resolve().parent


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.db = self.root / "state.sqlite"
        self.n = Notepad(self.db)
        self.addCleanup(self.n.close)
        self.n.init("synthetic handoff regression")

    def begin(self):
        return self.n.begin([{"id": "request", "role": "user", "content": "synthetic source"}], "test criterion")

    def test_null_empty_and_exact_note(self):
        for note, status in [(None, "NOT_SUPPLIED"), ("", "EMPTY"), ("  exact note\n", "SUPPLIED")]:
            packet = self.begin()
            self.n.finish(packet["turn"], "synthetic reply", next_inference_note=note)
            view = handoff.state(self.db)
            self.assertEqual(view["next_inference_note"], note)
            self.assertEqual(view["next_inference_note_status"], status)

    def test_abort_closes_and_preserves_last_success_separately(self):
        self.begin()
        self.n.finish(1, "reply", next_inference_note="old")
        successful = self.n.state()["last_output_ref"]
        self.begin()
        self.n.abort(2, "actual abort", next_inference_note="abort note")
        view = handoff.state(self.db)
        self.assertEqual(view["closed_turns"], 2)
        self.assertIsNone(view["pending_begin_ref"])
        self.assertEqual(view["latest_closure_kind"], "abort")
        self.assertEqual(view["latest_finish_ref"], successful)
        self.assertEqual(view["next_inference_note"], "abort note")
        self.begin()
        pending = handoff.state(self.db)
        self.assertEqual(pending["pending_begin_ref"], self.n.state()["pending_packet_ref"])
        self.assertEqual(pending["next_inference_note"], "abort note")
        self.assertEqual(pending["inference_note_source_ref"], view["latest_closure_ref"])

    def test_constraints_are_explicit_reports_without_implied_authority(self):
        self.assertEqual(handoff.state(self.db)["constraint_status"], "NOT_SUPPLIED")
        self.assertEqual(handoff.state(self.db)["constraints"], [])
        path = self.root / "constraints.json"
        report = {"text": "retain an applicable hold", "source_ref": "operator directive in this invocation"}
        path.write_text(json.dumps([report]), encoding="utf-8")
        view = handoff.state(self.db, path)
        self.assertEqual(view["constraint_sources"], [report])
        self.assertEqual(view["constraint_status"], "PARTICIPANT_SUPPLIED_NOT_VERIFIED")
        path.write_text('[{"text":"unbound"}]', encoding="utf-8")
        with self.assertRaises(ValueError):
            handoff.state(self.db, path)

    def test_cli_modes_are_readonly_after_abort_with_null_note(self):
        self.begin()
        self.n.abort(1, "actual abort")
        before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        for mode in ("state", "csv", "emergency"):
            r = subprocess.run([sys.executable, "-B", str(RUNTIME / "operational_handoff.py"), mode,
                                "--db", str(self.db)], capture_output=True, text=True, check=True)
            self.assertTrue(r.stdout)
        self.assertEqual(hashlib.sha256(self.db.read_bytes()).hexdigest(), before)

    def test_plain_python_import_paths_do_not_generate_runtime_cache(self):
        copy = self.root / "runtime"
        shutil.copytree(RUNTIME, copy)
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")}
        message = self.root / "reply.json"
        message.write_text(json.dumps({"channel": "chatgpt", "author": "aeon", "message_id": "synthetic",
                                       "content": {"text": "synthetic reply"}}), encoding="utf-8")
        commands = [
            [str(copy / "notepad.py"), "--db", str(self.db), "view"],
            [str(copy / "integrations/chat_feedback/chat_feedback.py"), "--tracer-dir", str(copy),
             "--db", str(self.db), "chat-readback", "--reply", str(message)],
            [str(copy / "operational_handoff.py"), "state", "--db", str(self.db)],
            [str(copy / "trace_graph.py"), "--db", str(self.db), "--resume"],
        ]
        for args in commands:
            subprocess.run([sys.executable, *args], env=env, check=True, capture_output=True, text=True)
        self.assertEqual(list(copy.rglob("*.pyc")), [])


if __name__ == "__main__":
    unittest.main()
