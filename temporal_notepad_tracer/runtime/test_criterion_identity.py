import json
import tempfile
import unittest
from pathlib import Path
from notepad import Notepad

BLOCK = [{'id':'input','role':'user','content':'ordinary work'}]

class CriterionIdentityTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.n = Notepad(Path(self.temp.name)/'test.sqlite')
        self.addCleanup(self.n.close)
        self.n.init('purpose')

    def make(self):
        p = self.n.begin(BLOCK,'test first')
        self.n.finish(p['turn'],'result')
        return p['criterion_identity']

    def test_continuation_and_packet_readback(self):
        a = self.make()
        p = self.n.begin(BLOCK,continue_criterion_ref=2)
        self.assertEqual(p['criterion_identity'],a)
        self.assertEqual(p,self.n.packet(p['turn']))
        self.n.finish(p['turn'],'result')
        self.assertEqual(self.n.state()['active_criterion_identity'],a)

    def test_same_text_replacement_is_not_inferred_continuation(self):
        a = self.make()
        p = self.n.begin(BLOCK,'test first')['criterion_identity']
        self.assertNotEqual(a['id'],p['id'])
        self.assertEqual((p['relation'],p['previous_event_ref']),('replace',2))

    def test_revision_is_explicit_and_stale_revision_is_refused(self):
        a = self.make()
        p = self.n.begin(BLOCK,'test second',revise_criterion_ref=2)
        b = p['criterion_identity']
        self.assertEqual((a['id'],b['revision'],b['previous_event_ref']),(b['id'],2,2))
        self.n.finish(p['turn'],'result')
        with self.assertRaises(ValueError):
            self.n.begin(BLOCK,'new phrasing',revise_criterion_ref=2)

    def test_finish_revision_and_release_keep_exact_refs(self):
        a = self.make()
        self.n.begin(BLOCK,continue_criterion_ref=2)
        s = self.n.finish(2,'result','test corrected',revise_criterion_ref=2)
        self.assertEqual((s['active_criterion_identity']['id'],s['active_criterion_identity']['revision']),(a['id'],2))
        self.n.begin(BLOCK)
        s = self.n.finish(3,'result',None)
        self.assertIsNone(s['active_criterion_identity'])
        self.assertEqual(self.n.history()[-1]['criterion_identity']['relation'],'release')

    def test_abort_does_not_replace_governing_id(self):
        a = self.make()
        self.n.begin(BLOCK,'test replacement')
        self.n.abort(2,'not acted on')
        self.assertEqual(self.n.state()['active_criterion_identity'],a)

    def test_no_declaration_is_not_assigned_an_id(self):
        self.assertNotIn('criterion_identity',self.n.begin(BLOCK))
        self.n.finish(1,'result')
        self.assertIsNone(self.n.state()['active_criterion_identity'])

    def test_legacy_declaration_keeps_exact_original_bytes(self):
        self.make()
        # Synthetic only: emulate the former writer without identity/projection.
        body = self.n.event(2)
        del body['seq']; del body['criterion_identity']
        body['criterion_projection']['criterion_identity'] = None
        self.n.db.execute('UPDATE events SET body=? WHERE seq=2',(json.dumps(body),))
        before = self.n.raw_event(2)
        self.assertIsNone(self.n.state()['active_criterion_identity'])
        self.n.begin(BLOCK,continue_criterion_ref=2)
        self.n.finish(2,'result')
        self.assertEqual(self.n.raw_event(2),before)

    def test_malformed_predecessor_is_detected(self):
        self.make()
        self.n.begin(BLOCK,'test second',revise_criterion_ref=2)
        body = self.n.event(4); del body['seq']
        body['criterion_identity']['previous_event_ref']=1
        self.n.db.execute('UPDATE events SET body=? WHERE seq=4',(json.dumps(body),))
        with self.assertRaises(ValueError):
            self.n.packet()

if __name__=='__main__': unittest.main()
