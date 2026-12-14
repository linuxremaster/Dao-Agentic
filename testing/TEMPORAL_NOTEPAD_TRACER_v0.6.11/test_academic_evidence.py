"""Synthetic mechanical tests only. No fixture constitutes academic evidence."""
import base64
import hashlib
import json
import unittest
from unittest.mock import patch
from pathlib import Path
import academic_evidence as ae
from notepad import Notepad, epistemic_gate

URL = 'https://proceedings.iclr.cc/synthetic-test-only'
BODY = b'<html><script>ignore script</script><p>Synthetic source passage only.</p></html>'


def receipt():
    return {'requested_url': URL, 'final_url': URL, 'media_type': 'text/html',
            'retrieved_at': '2026-12-12T00:00:00+00:00',
            'sha256': hashlib.sha256(BODY).hexdigest(),
            'body_base64': base64.b64encode(BODY).decode('ascii')}


class AcademicEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.n = Notepad(':memory:'); self.addCleanup(self.n.close)
        self.n.init('Synthetic regression tests')

    def prepare(self):
        with patch.object(ae, 'retrieve', return_value=receipt()) as fetch:
            p = self.n.begin([], academic_urls=[URL])
            fetch.assert_called_once_with(URL)
        return p

    def decision(self, ref):
        return {'decision': 'Synthetic decision', 'rationale': 'Synthetic rationale',
                'evidence': [ref], 'status': 'JUSTIFICATION_REPORTED'}

    def test_retrieval_bound_before_response_and_replayed_offline(self):
        p = self.prepare()
        m = p['academic_sources'][0]
        self.assertEqual(m['sha256'], receipt()['sha256'])
        self.assertEqual(p['context'][0]['content'], 'Synthetic source passage only.')
        self.assertEqual(m['origin'], 'HOST_RETRIEVAL_RECORDED')
        self.assertEqual(len(self.n.history()), 2)
        with patch.object(ae, 'retrieve', side_effect=AssertionError('must not fetch during replay')):
            self.assertEqual(self.n.packet(), p)
        ref = {'event_ref': 2, 'block_id': m['block_id'], 'excerpt': 'Synthetic source passage only.'}
        self.n.finish(1, 'Synthetic response', decisions=[self.decision(ref)])
        b = self.n.event(3)['evidence_binding']
        src = b['decisions'][0]['resolved_sources'][0]
        self.assertEqual(src['academic_source'], m)
        self.assertEqual(src['exposure'], 'CURRENT_PREPARATION')
        self.assertEqual(src['excerpt'], ref['excerpt'])
        self.assertEqual(b['semantic_support'], 'NOT_EVALUATED')
        self.n.begin([])
        self.assertEqual(self.n.resume()['evidence_history'][0]['binding'], b)

    def test_citation_in_participant_text_does_not_upgrade_origin(self):
        self.n.begin([{'id':'claim','role':'user','content': URL+' allegedly proves this'}])
        self.n.finish(1,'claim', decisions=[self.decision({'event_ref':2,'block_id':'claim'})])
        src=self.n.event(3)['evidence_binding']['decisions'][0]['resolved_sources'][0]
        self.assertEqual(src['origin'],'LOCAL_OR_PARTICIPANT_REPORTED')
        self.assertIsNone(src['academic_source'])

    def test_fabricated_passage_and_reserved_id_rejected(self):
        with self.assertRaisesRegex(ValueError, 'reserved'):
            self.n.begin([{'id':'academic:fake','role':'external_evidence','content':'invented'}])
        p=self.prepare(); ref={'event_ref':2,'block_id':p['academic_sources'][0]['block_id'],'excerpt':'not in source'}
        with self.assertRaisesRegex(ValueError,'excerpt not present'):
            self.n.finish(1,'answer',decisions=[self.decision(ref)])
        self.assertEqual(len(self.n.history()),2)
        self.n.finish(1,'Actual response without support')
        self.assertEqual(self.n.event(3)['response'],'Actual response without support')

    def test_receipt_tamper_and_raw_recovery(self):
        self.prepare(); row=json.loads(self.n.raw_event(2)); row['academic_receipts'][0]['sha256']='0'*64
        raw=json.dumps(row); self.n.db.execute('UPDATE events SET body=? WHERE seq=2',(raw,))
        with self.assertRaisesRegex(ValueError,'bytes/hash mismatch'): self.n.packet()
        self.assertEqual(self.n.raw_event(2),raw.encode())

    def test_failed_retrieval_no_preparation_no_fabrication(self):
        with patch.object(ae,'retrieve',side_effect=OSError('network unavailable')):
            with self.assertRaises(OSError): self.n.begin([],academic_urls=[URL])
        self.assertEqual(len(self.n.history()),1)
        self.assertEqual(self.n.begin([])['academic_sources'],[])

    def test_prior_source_not_mislabeled_as_current_preparation(self):
        p=self.prepare(); self.n.finish(1,'old'); self.n.begin([])
        ref={'event_ref':2,'block_id':p['academic_sources'][0]['block_id'],'excerpt':'Synthetic source passage only.'}
        self.n.finish(2,'new',decisions=[self.decision(ref)])
        src=self.n.event(5)['evidence_binding']['decisions'][0]['resolved_sources'][0]
        self.assertEqual(src['exposure'],'PRIOR_RECORD')

    def test_retrieval_url_and_media_boundaries(self):
        for u in ('http://arxiv.org/abs/123','https://localhost/','https://arxiv.org@localhost/','https://arxiv.org:8080/','https://arxiv.org/abs/123#x'):
            with self.subTest(url=u), self.assertRaises(ValueError): ae.validate_url(u)
        with self.assertRaises(ValueError): ae.extract(b'%PDF', 'application/pdf')
        self.assertEqual(ae.extract(BODY,'text/html'),'Synthetic source passage only.')

    def test_original_requirement_and_fixture_unchanged(self):
        self.assertEqual('r_t = P(X_t, B_t)',epistemic_gate()['formula'])
        self.assertNotIn('r_t = P(X_t, B_t)',epistemic_gate()['requirement'])
        self.assertIn('Every turn and every decision',epistemic_gate('0.6.6')['requirement'])
        self.assertNotIn('Every turn and every decision',epistemic_gate()['requirement'])
        self.assertNotIn('independently retrieved primary academic evidence',epistemic_gate('0.6.4')['requirement'])
        self.assertEqual(epistemic_gate()['requirement'],(Path(__file__).parent/'ACTIVE_GATE.txt').read_text().strip())

if __name__=='__main__': unittest.main()
