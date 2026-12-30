import sqlite3
import tempfile
import unittest
from pathlib import Path

from baseline import DEMO, reconcile, simulate, write


class BaselineTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "run"
        simulate(self.root, DEMO)

    def test_distinguishes_capture_gap_pending_and_unwitnessed(self):
        self.assertEqual(reconcile(self.root)["turns"], {
            "01-hit": "captured", "02-miss": "gap", "03-pending": "pending",
            "04-resumed": "captured", "05-receipt-only": "unknown",
        })

    def test_toggle_is_recorded_once_and_off_id_is_absent(self):
        report = reconcile(self.root)
        self.assertEqual(report["mode_history"], ["on", "off", "on"])
        self.assertNotIn("OFF-DO-NOT-STORE", report["turns"])
        for path in self.root.iterdir():
            self.assertNotIn(b"OFF-DO-NOT-STORE", path.read_bytes())

    def test_witness_places_capture_before_or_after_pause(self):
        epochs = reconcile(self.root)["witness_epoch"]
        self.assertEqual(epochs["01-hit"], 1)
        self.assertEqual(epochs["04-resumed"], 3)
        self.assertNotIn("05-receipt-only", epochs)

    def test_duplicate_delivery_keeps_one_receipt(self):
        with sqlite3.connect(self.root / "receipts.db") as db:
            total, = db.execute("SELECT count(*) FROM receipt").fetchone()
        self.assertEqual(total, 3)

    def test_late_receipt_resolves_gap_in_new_snapshot(self):
        self.assertEqual(reconcile(self.root)["turns"]["02-miss"], "gap")
        write(self.root / "receipts.db", "INSERT INTO receipt VALUES (?)", ("02-miss",))
        self.assertEqual(reconcile(self.root)["turns"]["02-miss"], "captured")

    def test_unreadable_receipts_is_unknown_not_gap(self):
        (self.root / "receipts.db").write_bytes(b"not sqlite")
        result = reconcile(self.root)
        self.assertEqual(result["evidence"], "unknown_receipts")
        self.assertEqual(set(result["turns"].values()), {"unknown"})

    def test_empty_ledger_cannot_establish_a_witness_gap(self):
        ledger = self.root.parent / "empty.sqlite"
        with sqlite3.connect(ledger) as db:
            db.execute("CREATE TABLE events(seq INTEGER PRIMARY KEY,body TEXT)")
        before = ledger.read_bytes()
        result = reconcile(self.root, ledger=ledger)
        self.assertEqual(result["evidence"], "unknown_receipts")
        self.assertEqual(result["turns"]["02-miss"], "unknown")
        self.assertEqual(ledger.read_bytes(), before)

    def test_wrong_receipt_run_is_unknown(self):
        write(self.root / "receipts.db", "UPDATE identity SET run='wrong'")
        self.assertEqual(reconcile(self.root)["evidence"], "unknown_receipts")

    def test_no_witness_database_is_unknown_not_clean(self):
        (self.root / "host.db").unlink()
        self.assertEqual(reconcile(self.root), {
            "evidence": "unknown_host", "mode_history": [], "turns": {},
        })

    def test_reporting_does_not_change_databases(self):
        before = {p.name: p.read_bytes() for p in self.root.iterdir()}
        self.assertEqual(reconcile(self.root), reconcile(self.root))
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.root.iterdir()})

    def test_nothing_in_either_stream_is_not_detectable(self):
        empty = self.root.parent / "empty"
        simulate(empty, [])
        result = reconcile(empty)
        self.assertEqual(result["turns"], {})
        self.assertEqual(result["evidence"], "available")  # Not a completeness claim.


if __name__ == "__main__":
    unittest.main()
