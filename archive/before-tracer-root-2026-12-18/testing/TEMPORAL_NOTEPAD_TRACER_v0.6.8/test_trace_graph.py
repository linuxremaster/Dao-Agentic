import hashlib
import json
import sqlite3
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class CLI(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.db = self.dir / "trace #?.db"
        self.ctx = self.dir / "context.json"
        self.ctx.write_text('[{"id":"test","role":"data","content":"private fixture context"}]')
        self.reply = self.dir / "reply.txt"
        self.reply.write_text("private fixture reply")
        self.run_cli("notepad", "init", "--purpose", "private fixture purpose")
        self.run_cli("notepad", "begin", "--context", self.ctx, "--criterion", "A")
        self.run_cli("notepad", "finish", "--turn", 1, "--response", self.reply)
        self.run_cli("notepad", "begin", "--context", self.ctx, "--criterion", "B")
        self.run_cli("notepad", "abort", "--turn", 2, "--reason", "private fixture abort")

    def run_cli(self, name, *args, ok=True):
        result = subprocess.run([sys.executable, str(ROOT / f"{name}.py"), "--db",
                                 str(self.db), *map(str, args)], capture_output=True, text=True)
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
            return json.loads(result.stdout)
        self.assertEqual(result.returncode, 2, result.stderr)
        return result

    def check_baselines(self, graph):
        self.assertEqual({e["type"]: e["to"] for e in graph["edges"] if e["type"] in ("latest_prepared_baseline", "completed_baseline", "last_completed_output")}, {
            "latest_prepared_baseline": "event:4",
            "completed_baseline": "event:2",
            "last_completed_output": "event:3",
        })
        self.assertEqual(graph["provider_delivery"], "UNKNOWN")
        self.assertNotIn("private fixture", json.dumps(graph))

    def test_resume_after_abort_is_current_readback_not_event(self):
        before = self.db.read_bytes()
        graph = self.run_cli("trace_graph", "--resume")
        self.check_baselines(graph)
        self.assertFalse(graph["nodes"][0]["persisted"])
        self.assertFalse(graph["nodes"][0]["pending"])
        self.assertEqual(graph["selected_event_ids"], [])
        self.assertEqual(graph["coverage"]["local_event_tail"], 5)
        self.assertEqual({e["type"]: e["to"] for e in graph["edges"]}["latest_preparation_closure"], "event:5")
        self.assertEqual({e["type"]: e["to"] for e in graph["edges"]}["prior_criterion_source"], "event:2")
        self.assertEqual(graph, self.run_cli("trace_graph", "--resume"))
        self.assertEqual(before, self.db.read_bytes())

    def test_fresh_a_and_historical_projection_after_it_completes(self):
        self.run_cli("notepad", "begin", "--context", self.ctx, "--no-feedback")
        self.run_cli("notepad", "finish", "--turn", 3, "--response", self.reply)
        before = self.db.read_bytes()
        historical = self.run_cli("trace_graph", "--seq", 6)
        self.check_baselines(historical)
        self.assertEqual(historical["selected_event_ids"], ["event:6"])
        self.assertEqual(historical["nodes"][0]["declaration_status"], "NO_NEW_DECLARATION")
        self.assertTrue(all(e["disposition"] == "recorded_reference" for e in historical["edges"]))
        latest = self.run_cli("trace_graph", "--resume")
        self.assertEqual({e["type"]: e["to"] for e in latest["edges"]}["completed_baseline"], "event:6")
        self.assertEqual(before, self.db.read_bytes())

    def test_exact_source_hash_and_no_invented_edge(self):
        early = self.run_cli("trace_graph", "--seq", 2)
        self.assertFalse(early["edges"])
        self.assertEqual(len(early["coverage"]["relations_without_reference"]), 4)
        with sqlite3.connect(self.db) as db:
            raw = db.execute("SELECT body FROM events WHERE seq=2").fetchone()[0]
        self.assertEqual(early["nodes"][0]["source"]["body_sha256"],
                         hashlib.sha256(raw.encode("utf-8")).hexdigest())

    def test_missing_file_and_non_begin_selector_fail(self):
        self.run_cli("trace_graph", "--seq", 3, ok=False)
        self.db = self.dir / "typo.db"
        self.run_cli("trace_graph", "--resume", ok=False)
        self.assertFalse(self.db.exists())

    def test_inconsistent_reference_fails_closed(self):
        self.run_cli("notepad", "begin", "--context", self.ctx)
        with sqlite3.connect(self.db) as db:
            event = json.loads(db.execute("SELECT body FROM events WHERE seq=6").fetchone()[0])
            event["comparisons"]["latest_preparation"]["event_ref"] = 3  # wrong kind
            db.execute("UPDATE events SET body=? WHERE seq=6", (json.dumps(event),))
        result = self.run_cli("trace_graph", "--seq", 6, ok=False)
        self.assertFalse(result.stdout)
        self.assertIn("invalid recorded comparison baseline/delta", result.stderr)


if __name__ == "__main__":
    unittest.main()
