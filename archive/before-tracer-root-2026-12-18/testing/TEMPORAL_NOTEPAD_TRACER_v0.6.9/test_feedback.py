"""Mechanical feedback recovery tests, not judgment assays."""
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from notepad import Notepad
from trace_graph import project


def block(i, text):
    return {'id': i, 'role': 'user', 'content': text}


class Feedback(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'trace.db'
        self.n = Notepad(self.path)
        self.addCleanup(self.n.close)
        self.n.init('original research purpose')

    def fixture(self):
        self.n.begin([block('p','Continue ordinary work')], 'Finish development first',
                     purpose='Continue ordinary work', purpose_source='p')
        self.n.finish(1, 'Then return to ordinary work')
        self.n.begin([block('f','Development is ordinary work')],
                     observations=[{'target_ref':3,'source_block_id':'f'}])
        self.n.finish(2,'Correction acknowledged', 'Respond to current needs')

    def test_feedback_roundtrip(self):
        self.fixture()
        f = self.n.feedback(4,1)
        self.assertEqual(f['target_purpose']['value'],'Continue ordinary work')
        self.assertEqual(f['target_prepared_criterion']['value'],'Finish development first')
        self.assertEqual(f['target_visible_response'],'Then return to ordinary work')
        self.assertEqual(f['source_block']['content'],'Development is ordinary work')
        p = self.n.begin([], recover=[{'event_ref':4,'index':1}])
        self.assertEqual(p['recovered_feedback'], [f])
        self.assertEqual(p, self.n.packet(3))
        self.assertIsNone(p['current_purpose'])
        self.assertEqual(p['current_declaration']['status'],'NO_NEW_DECLARATION')
        self.assertEqual(p['prior_criterion']['value'],'Respond to current needs')

    def test_ordinary_work_no_mandatory_feedback(self):
        self.fixture()
        p = self.n.begin([])
        self.assertEqual(p['recovered_feedback'], [])
        self.assertEqual(p['observations'], [])
        self.assertIsNone(p['current_purpose'])
        self.assertIsNone(self.n.resume()['current_purpose'])

    def test_invalid_links_and_selectors_atomic(self):
        self.fixture(); before = self.n.history()
        for ref in (True, 3.0, 99, 2):
            with self.assertRaises(ValueError):
                self.n.begin([block('f','x')], observations=[{'target_ref':ref,'source_block_id':'f'}])
        for ref,idx in [(4,0),(4,True),(4,2),(99,1),(3,1)]:
            with self.assertRaises(ValueError):
                self.n.begin([], recover=[{'event_ref':ref,'index':idx}])
        with self.assertRaises(ValueError): self.n.begin([], purpose='x', purpose_source='missing')
        with self.assertRaises(ValueError): self.n.begin([], purpose='x')
        self.assertEqual(before,self.n.history())

    def test_aborted_purpose_not_completed_or_current(self):
        self.fixture()
        self.n.begin([block('p','new')], purpose='new', purpose_source='p')
        self.n.abort(3,'not sent')
        s=self.n.resume()
        self.assertEqual(s['latest_preparation_purpose']['value'],'new')
        self.assertIsNone(s['last_completed_preparation_purpose'])
        self.assertIsNone(s['current_purpose'])
        self.n.begin([block('a','abort reported')], observations=[{'target_ref':7,'source_block_id':'a'}])
        f=self.n.feedback(8,1)
        self.assertEqual(f['target_closure_kind'],'abort')
        self.assertIsNone(f['target_visible_response'])
        self.assertEqual(f['external_effect'],'UNKNOWN')

    def test_readonly_prefix(self):
        self.fixture(); f=self.n.feedback(4,1)
        self.n.begin([])
        self.n.db.execute("UPDATE events SET body='invalid json' WHERE seq=6")
        before=self.path.read_bytes()
        r=Notepad(self.path,readonly=True)
        try: self.assertEqual(f,r.feedback(4,1))
        finally: r.close()
        self.assertEqual(before,self.path.read_bytes())

    def test_replay_detects_feedback_packet_corruption(self):
        self.fixture(); self.n.begin([],recover=[{'event_ref':4,'index':1}])
        e=self.n.event(6);e.pop('seq');e['packet']['recovered_feedback'][0]['target_visible_response']='invented'
        self.n.db.execute('UPDATE events SET body=? WHERE seq=6',(json.dumps(e),))
        with self.assertRaisesRegex(ValueError,'packet/event mismatch'): self.n.state()

    def test_graph_stays_metadata_only(self):
        self.fixture(); self.n.begin([], recover=[{'event_ref':4,'index':1}])
        g=project(self.path,6)
        self.assertNotIn('Development is ordinary work',json.dumps(g))

    def test_bool_turn_not_written(self):
        self.n.begin([])
        for fn,arg in ((self.n.finish,'response'),(self.n.abort,'reason')):
            with self.assertRaises(ValueError): fn(True,arg)
        self.assertTrue(self.n.state()['pending'])

if __name__ == '__main__': unittest.main()
