import hashlib
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from notepad import Notepad, PIN, trace, manifest


def block(i, text, role='data'):
    return {'id': i, 'role': role, 'content': text}


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/'run.db'
        self.n = Notepad(self.path)
        self.n.init('Investigate reasoning continuity')

    def tearDown(self):
        self.n.close()
        self.tmp.cleanup()

    def test_purpose_and_prior(self):
        self.n.begin([], 'A'); self.n.finish(1, 'works')
        p = self.n.begin([])
        self.assertEqual(p['original_run_purpose'], 'Investigate reasoning continuity')
        self.assertIsNone(p['current_purpose'])
        self.assertEqual(p['prior_criterion']['value'], 'A')
        self.assertEqual(p['current_declaration']['status'], 'NO_NEW_DECLARATION')
        self.assertIsNone(p['current_declaration']['value'])

    def test_release(self):
        self.n.begin([], 'A'); self.n.finish(1, 'done', None)
        p = self.n.begin([])
        self.assertEqual(p['prior_criterion']['status'], 'RELEASED')
        self.assertIsNone(p['prior_criterion']['value'])

    def test_explicit_change(self):
        self.n.begin([], 'A'); self.n.finish(1, 'done', 'B')
        self.assertEqual(self.n.begin([])['prior_criterion']['value'], 'B')

    def test_trace(self):
        self.n.begin([block('a','1'),block('b','2'),block('c','3')]); self.n.finish(1,'ok')
        d = self.n.begin([block('c','3'),block('a','4'),block('d','5')])['comparisons']
        expected = {'added':['d'],'removed':['b'],'changed':['a'],'reordered':True}
        self.assertEqual(d['latest_preparation']['delta'], expected)
        self.assertEqual(d['last_completed_preparation']['delta'], expected)

    def test_no_feedback(self):
        self.n.begin([block('x','1')]); self.n.finish(1,'ok')
        self.assertIsNone(self.n.begin([block('y','1')],feedback=False)['comparisons'])
        self.assertEqual(self.n.history()[-1]['comparisons']['latest_preparation']['delta']['added'], ['y'])

    def test_pending_recovery(self):
        p = self.n.begin([], 'A'); self.n.close(); self.n = Notepad(self.path)
        self.assertEqual(p,self.n.packet()); self.n.finish(1,'ok')
        self.assertEqual(self.n.begin([])['turn'],2)
        self.assertEqual(self.n.packet(1),p)

    def test_reject_pending_or_wrong_turn(self):
        self.n.begin([]); before=self.n.history()
        with self.assertRaises(ValueError): self.n.begin([])
        with self.assertRaises(ValueError): self.n.finish(2,'wrong')
        self.assertEqual(before,self.n.history())

    def test_abort_only(self):
        self.n.begin([], 'A'); self.n.abort(1,'no response')
        p=self.n.begin([])
        self.assertIsNone(p['prior_criterion'])
        self.assertEqual(p['turn'],2)
        self.assertIsNone(p['comparisons']['last_completed_preparation']['event_ref'])
        self.assertIsNone(p['comparisons']['last_completed_preparation']['delta'])

    def test_readonly_resume(self):
        self.n.begin([], 'A'); self.n.finish(1,'ok')
        before=self.n.history(); raw=self.path.read_bytes()
        r=Notepad(self.path,readonly=True)
        try:
            s=r.resume(); self.assertIsNone(s['current_question']); self.assertIsNone(s['unresolved_distinction'])
            self.assertEqual(r.resume('question','distinction',3)['selected_source_ref'],3)
            with self.assertRaises(ValueError): r.resume(unresolved='no source')
            with self.assertRaises(ValueError): r.resume(source_seq=999)
            self.assertEqual(r.event(3)['response'],'ok')
            self.assertEqual(r.history(),before)
        finally: r.close()
        self.assertEqual(raw,self.path.read_bytes())

    def test_duplicate_ids(self):
        with self.assertRaises(ValueError): self.n.begin([block('x','1'),block('x','2')])
        self.assertEqual(len(self.n.history()),1)

    def test_purpose_cannot_be_overwritten(self):
        with self.assertRaises(ValueError): self.n.init('proxy')
        self.assertEqual(self.n.state()['original_run_purpose'],'Investigate reasoning continuity')

    def test_kernel_mismatch(self):
        f=Path(self.tmp.name)/'kernel'; f.write_text('wrong'); n=Notepad(Path(self.tmp.name)/'other.db')
        try:
            with self.assertRaises(ValueError): n.init('purpose',f)
            self.assertEqual(n.history(),[])
        finally: n.close()

    def test_unchanged_turn(self):
        self.n.begin([block('x','1')]); self.n.finish(1,'ok'); p=self.n.begin([block('x','1')])
        self.assertEqual(p['comparisons']['latest_preparation']['delta'],{'added':[],'removed':[],'changed':[],'reordered':False})
        self.assertEqual(p['last_output_ref'],3)

    def test_completed_a_abort_b_resume_a(self):
        a=[block('a','1')]; b=[block('a','2')]
        original=self.n.begin(a,'A'); self.n.finish(1,'ok')
        rejected=self.n.begin(b,'B'); self.n.abort(2,'not sent')
        before=self.n.resume()
        self.assertEqual(before['latest_preparation_declaration']['value'],'B')
        self.assertEqual(before['prior_criterion']['value'],'A')
        p=self.n.begin(a)
        self.assertEqual(p['current_declaration']['status'],'NO_NEW_DECLARATION')
        self.assertEqual(p['prior_criterion']['value'],'A')
        self.assertEqual(p['comparisons']['latest_preparation']['event_ref'],4)
        self.assertEqual(p['comparisons']['latest_preparation']['delta']['changed'],['a'])
        self.assertEqual(p['comparisons']['last_completed_preparation']['event_ref'],2)
        self.assertEqual(p['comparisons']['last_completed_preparation']['delta'],trace(manifest(a),manifest(a)))
        self.assertEqual(self.n.packet(1),original); self.assertEqual(self.n.packet(2),rejected)
        self.assertEqual(self.n.event(5)['reason_status'],'REPORTED')
        self.assertEqual(self.n.event(5)['external_effect'],'UNKNOWN')
        self.assertEqual(p['provider_delivery'],'UNKNOWN')

    def test_no_declaration_does_not_reaffirm(self):
        self.n.begin([], 'A'); self.n.finish(1,'ok')
        self.n.begin([]); self.n.finish(2,'ok')
        self.assertEqual(self.n.resume()['prior_criterion']['event_ref'],2)
        self.assertEqual(self.n.event(5)['declaration']['status'],'NO_NEW_DECLARATION')

    def test_legacy_readback(self):
        # Full event bodies from the actual v0.1 writer, not a partial shape.
        rows = [json.loads(line) for line in Path(__file__).with_name(
            'legacy_v01_fixture.jsonl').read_bytes().splitlines()]
        a = rows[1]['packet']['context']
        path=Path(self.tmp.name)/'legacy.db'; n=Notepad(path)
        try:
            n.db.executemany('INSERT INTO events(body) VALUES (?)',[(json.dumps(e),) for e in rows])
            before=n.history(); p=n.begin(a)
            self.assertEqual(p['prior_criterion']['status'],'LEGACY_DECLARATION_UNKNOWN')
            self.assertEqual(p['prior_criterion']['value'],'A')
            self.assertEqual(n.history()[:len(before)],before)
            self.assertEqual(n.packet(2),rows[3]['packet'])
        finally: n.close()

    def test_read_missing_path_does_not_create_db(self):
        path=Path(self.tmp.name)/'missing.db'
        with self.assertRaises(sqlite3.OperationalError): Notepad(path,readonly=True)
        self.assertFalse(path.exists())

    def test_kernel_stored_once(self):
        # Synthetic large payload, with a fixture-specific pin. Production PIN
        # is unchanged and independently checked against the predecessor blob.
        kernel=Path(self.tmp.name)/'kernel.txt'; raw=b'x'*50000; kernel.write_bytes(raw)
        fixture_pin=hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
        path=Path(self.tmp.name)/'kernel.db'; n=Notepad(path)
        try:
            with patch('notepad.PIN', fixture_pin):
                n.init('purpose',kernel); p=n.begin([]); n.finish(1,'ok'); q=n.begin([])
                self.assertEqual(p['kernel_ref'],q['kernel_ref'])
                self.assertEqual(p['kernel_ref']['git_blob'],fixture_pin)
                self.assertNotIn('kernel',p); self.assertNotIn('kernel',q)
                self.assertEqual(n.event(p['kernel_ref']['event_ref'])['kernel'].encode(),raw)
                self.assertEqual(n.packet(1),p)
                self.assertEqual(sum('kernel' in e for e in n.history()),1)
        finally: n.close()

if __name__=='__main__': unittest.main()
