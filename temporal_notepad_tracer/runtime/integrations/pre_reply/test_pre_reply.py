import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from pre_reply import lookup


class LookupTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.db = Path(t.name) / "events.db"
        self.catalog = Path(t.name) / "cards.json"
        mistake = "I would not call it the only reason."
        correction = "I said common, not only."
        h = hashlib.sha256(mistake.encode()).hexdigest()
        def begin(turn, uid, content):
            return {"kind":"begin","turn":turn,"manifest":[{"id":uid,"role":"user"}],
                    "packet":{"context":[{"id":uid,"role":"user","content":content}]}}
        events = [
            {"kind":"init"}, begin(1,"prompt-1","not selected"),
            {"kind":"action_start","action":{"name":"chatgpt_visible_reply","turn":1,
             "origin":"PARTICIPANT_IMPORTED","target_preparation_ref":2,
             "arguments":{"request_id":"prompt-1","reply_id":"reply-1","body_sha256":h}}},
            {"kind":"action_result","action":{"start_ref":3,"turn":1,
             "origin":"PARTICIPANT_IMPORTED","target_preparation_ref":2,"status":"RETURNED",
             "result":{"message_id":"reply-1","body_sha256":h}}},
            {"kind":"finish","turn":1,"observed_reply_id":"reply-1","response":mistake,"evidence_binding":{"preparation_ref":2}},
            begin(2,"prompt-2",correction + " OTHER TEXT NOT SELECTED"),
            {"kind":"finish","turn":2,"response":"Other reply","evidence_binding":{"preparation_ref":6}},
        ]
        with sqlite3.connect(self.db) as db:
            db.execute("CREATE TABLE events (seq INTEGER PRIMARY KEY, body TEXT)")
            db.executemany("INSERT INTO events VALUES (?,?)",
                           [(i, json.dumps(x)) for i, x in enumerate(events, 1)])
        self.data = {"schema":"pre-reply/v1","cards":{"scope":{
            "mistake":{"finish_event":5,"role":"assistant","id":"reply-1","quote":mistake},
            "correction":{"finish_event":7,"role":"user","id":"prompt-2","quote":correction}}}}
        self.save()

    def save(self):
        self.catalog.write_text(json.dumps(self.data))

    def run_lookup(self, key="scope", floor=7):
        return lookup(self.db, self.catalog, key, floor)

    def test_exact_and_no_extra_text(self):
        result = self.run_lookup()
        self.assertEqual(result["status"], "verified_excerpt_pair")
        self.assertEqual(result["correction"]["quote"], "I said common, not only.")
        self.assertNotIn("OTHER TEXT", json.dumps(result))

    def test_repeatable_and_read_only(self):
        before = self.db.read_bytes()
        self.assertEqual(self.run_lookup(), self.run_lookup())
        self.assertEqual(before, self.db.read_bytes())

    def test_no_unrelated_fallback(self):
        self.assertEqual(self.run_lookup("irrelevant"), {"status":"no_selection","key":"irrelevant"})

    def test_competition_after_floor_counts_even_without_a_result(self):
        # The floor limits excerpt selection. It cannot hide a known dispute.
        with sqlite3.connect(self.db) as db:
            other = json.loads(db.execute("SELECT body FROM events WHERE seq=3").fetchone()[0])
            a = other["action"]
            a.update(turn=2, target_preparation_ref=6)
            a["arguments"].update(request_id="prompt-2", body_sha256="1" * 64)
            db.execute("INSERT INTO events VALUES (8, ?)", (json.dumps(other),))
        before = self.db.read_bytes()
        self.assertEqual(self.run_lookup(floor=7)["status"], "unverified")
        self.assertEqual(self.db.read_bytes(), before)

    def test_boundary_both_ways(self):
        for floor in (6,8):
            self.assertEqual(self.run_lookup(floor=floor)["status"], "unverified")

    def test_wrong_source_id(self):
        self.data["cards"]["scope"]["correction"]["id"] = "prompt-1"
        self.save()
        self.assertEqual(self.run_lookup()["status"], "unverified")

    def test_changed_excerpt(self):
        self.data["cards"]["scope"]["correction"]["quote"] = "I said only."
        self.save()
        self.assertEqual(self.run_lookup()["status"], "unverified")

    def test_invalid_receipt(self):
        with sqlite3.connect(self.db) as db:
            b = json.loads(db.execute("SELECT body FROM events WHERE seq=4").fetchone()[0])
            b["action"]["result"]["body_sha256"] = "wrong"
            db.execute("UPDATE events SET body=? WHERE seq=4", (json.dumps(b),))
        self.assertEqual(self.run_lookup()["status"], "unverified")

    def test_duplicate_catalog_keys_rejected(self):
        self.catalog.write_text('{"schema":"pre-reply/v1","cards":{},"cards":{}}')
        self.assertEqual(self.run_lookup()["status"], "unverified")

    def test_missing_db_not_created(self):
        self.db.unlink()
        self.assertEqual(self.run_lookup()["status"], "unverified")
        self.assertFalse(self.db.exists())

    def test_cli(self):
        args = [sys.executable, "-B", "pre_reply.py", "--db", str(self.db),
                "--catalog", str(self.catalog), "--through", "7", "--key"]
        good = subprocess.run(args + ["scope"], capture_output=True, check=True)
        self.assertEqual(json.loads(good.stdout), self.run_lookup())
        miss = subprocess.run(args + ["other"], capture_output=True)
        self.assertEqual(miss.returncode, 2)
        self.assertEqual(json.loads(miss.stdout)["status"], "no_selection")


if __name__ == "__main__":
    unittest.main()
