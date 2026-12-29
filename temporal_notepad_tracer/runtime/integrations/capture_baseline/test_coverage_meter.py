import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

SCRIPT = Path(__file__).with_name('coverage_meter.py')
USER = 'r1'
D = hashlib.sha256(b'PRIVATE FIXTURE').hexdigest()


class MeterTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = Path(self.temp.name) / 'ledger.sqlite'
        with sqlite3.connect(self.db) as db:
            db.execute('CREATE TABLE events(seq INTEGER PRIMARY KEY, body TEXT NOT NULL)')
        self.add({'kind':'init'})
        self.assertEqual(self.go()['requests'][0]['status'], 'not_captured')

    def add(self, *events):
        with sqlite3.connect(self.db) as db:
            db.executemany('INSERT INTO events(body) VALUES (?)', [(json.dumps(e),) for e in events])

    def run_cli(self, ids=None, *args):
        before = self.db.read_bytes() if self.db.exists() else None
        p = subprocess.run([sys.executable, '-B', str(SCRIPT), '--db', str(self.db), *args],
                           input=json.dumps([USER] if ids is None else ids), capture_output=True, text=True)
        self.assertEqual(self.db.read_bytes() if self.db.exists() else None, before)
        return p

    def go(self, ids=None, *args):
        p = self.run_cli(ids, *args)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn('PRIVATE FIXTURE', p.stdout)
        return json.loads(p.stdout)

    def begin(self):
        self.add({'kind':'begin','turn':1,'manifest':[{'id':USER,'role':'user'}],
                  'packet':{'context':[{'content':'PRIVATE FIXTURE'}]}})

    def receipt(self, match=True, body_match=True):
        digest = D if body_match else hashlib.sha256(b'WRONG BODY').hexdigest()
        common = {'origin':'PARTICIPANT_IMPORTED','target_preparation_ref':2,'turn':1}
        self.add({'kind':'action_start','action':{**common,'name':'chatgpt_visible_reply',
                   'arguments':{'request_id':USER,'reply_id':'reply','body_sha256':digest}}},
                 {'kind':'action_result','action':{**common,'start_ref':3,'status':'RETURNED',
                   'result':{'message_id':'reply' if match else 'other','body_sha256':digest}}},
                 {'kind':'finish','turn':1,'response':'PRIVATE FIXTURE'})

    def test_exact_bound_receipt_and_gap(self):
        self.begin()
        self.receipt()
        r = self.go([USER,'r2'],'--expected-through','5')
        self.assertEqual(r['counts'], {'captured':1,'not_captured':1,'unknown':0})
        self.assertEqual(r['requests'][0]['finish_event'], 5)

    def test_agreeing_receipts_with_wrong_response_digest_unknown(self):
        self.begin()
        self.receipt(body_match=False)
        r=self.go()
        self.assertEqual(r['counts']['captured'],0)
        self.assertEqual(r['counts']['unknown'],1)

    def test_pending_unknown(self):
        self.begin()
        self.assertEqual(self.go()['requests'][0]['status'], 'unknown')

    def test_unbound_finish_unknown(self):
        self.begin()
        self.add({'kind':'finish','turn':1})
        self.assertEqual(self.go()['requests'][0]['status'], 'unknown')

    def test_conflicting_receipt_unknown(self):
        self.begin()
        self.receipt(match=False)
        self.assertEqual(self.go()['requests'][0]['status'], 'unknown')

    def test_stale_snapshot_unknown(self):
        self.assertEqual(self.go([USER], '--expected-through','2')['reason'], 'ledger_boundary_unconfirmed')
        self.assertEqual(self.go([USER], '--expected-through','2')['counts']['unknown'], 1)

    def test_missing_does_not_create_database(self):
        self.db.unlink()
        self.assertEqual(self.go()['counts']['unknown'], 1)
        self.assertFalse(self.db.exists())

    def test_malformed_ledger_unknown(self):
        with sqlite3.connect(self.db) as db:
            db.execute("INSERT INTO events(body) VALUES ('{invalid')")
        self.assertEqual(self.go()['counts']['unknown'], 1)

    def test_duplicate_denominator_rejected(self):
        self.assertEqual(self.run_cli([USER,USER]).returncode, 2)


if __name__ == '__main__':
    unittest.main()
