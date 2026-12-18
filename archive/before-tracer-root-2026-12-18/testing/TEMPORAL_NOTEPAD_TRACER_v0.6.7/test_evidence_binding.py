"""Mechanical evidence provenance tests, not cognitive evaluation."""
import json
import unittest
from pathlib import Path
from notepad import Notepad, epistemic_gate

ROOT = Path(__file__).resolve().parent

def block(i, text):
    return {'id': i, 'role': 'user', 'content': text}

class EvidenceBindingTests(unittest.TestCase):
    def setUp(self):
        self.n = Notepad(':memory:')
        self.addCleanup(self.n.close)
        self.n.init('Improve judgment')

    def report(self, status='JUSTIFICATION_REPORTED', evidence=None):
        return {'decision': 'Retain candidate provisionally',
                'rationale': 'The request establishes the objective; effectiveness is unresolved.',
                'status': status,
                'evidence': [{'event_ref': 2, 'block_id': 'q'}] if evidence is None else evidence}

    def test_gate_and_source_bound_closure_recovered(self):
        a = self.n.begin([block('q','Every decision must be evidence-bound')])
        self.assertIn('Distinguish the criterion from the objective', a['epistemic_gate']['requirement'])
        self.assertEqual(a['evidence_history']['closure_count'], 0)
        self.n.finish(1,'Retain provisionally',decisions=[self.report()])
        b = self.n.event(3)['evidence_binding']
        self.assertEqual(b['preparation_ref'],2)
        self.assertEqual(b['decisions'][0]['resolved_sources'][0]['source'],a['context'][0])
        self.assertEqual(b['semantic_support'],'NOT_EVALUATED')
        self.assertEqual(b['decision_coverage'],'UNKNOWN')
        p=self.n.begin([],feedback=False)
        self.assertEqual(p['evidence_history']['latest_closure']['closure_ref'],3)
        self.assertEqual(self.n.resume()['evidence_history'][0]['binding'],b)
        self.assertEqual(self.n.packet(1),a)

    def test_unbound_response_preserved_and_visible_next_turn(self):
        self.n.begin([]); self.n.finish(1,'A method is its own justification')
        b = self.n.event(3)['evidence_binding']
        self.assertEqual(b['status'],'NOT_RECORDED')
        self.assertEqual(self.n.event(3)['response'],'A method is its own justification')
        self.assertEqual(self.n.begin([])['evidence_history']['latest_closure']['status'],'NOT_RECORDED')

    def test_insufficient_evidence_not_fabricated_and_abort_bound(self):
        self.n.begin([])
        self.n.abort(1,'No sufficient evidence',decisions=[self.report('INSUFFICIENT_EVIDENCE',[])])
        b = self.n.event(3)['evidence_binding']
        self.assertEqual(b['decisions'][0]['resolved_sources'],[])
        self.assertEqual(b['decisions'][0]['status'],'INSUFFICIENT_EVIDENCE')
        self.assertEqual(self.n.begin([])['evidence_history']['latest_closure']['kind'],'abort')

    def test_invalid_and_future_references_fail_without_write(self):
        self.n.begin([block('q','request')])
        for refs in ([], [{'event_ref':3,'block_id':None}], [{'event_ref':2,'block_id':'missing'}], [{'event_ref':1,'block_id':'invalid'}]):
            with self.assertRaises(ValueError): self.n.finish(1,'answer',decisions=[self.report(evidence=refs)])
            self.assertEqual(len(self.n.history()),2)
        self.n.finish(1,'answer',decisions=[self.report(evidence=[{'event_ref':1,'block_id':None}])])
        self.assertEqual(self.n.event(3)['evidence_binding']['decisions'][0]['resolved_sources'][0]['source'],'Improve judgment')

    def test_binding_tampering_detected(self):
        self.n.begin([block('q','request')]); self.n.finish(1,'answer',decisions=[self.report()])
        raw = self.n.raw_event(3)
        for change in ('missing','source','status'):
            e=json.loads(raw)
            if change=='missing': del e['evidence_binding']
            elif change=='source': e['evidence_binding']['decisions'][0]['resolved_sources'][0]['source']['content']='invented'
            else: e['evidence_binding']['semantic_support']='VERIFIED'
            self.n.db.execute('UPDATE events SET body=? WHERE seq=3',(json.dumps(e),))
            with self.assertRaises(ValueError): self.n.state()
        self.n.db.execute('UPDATE events SET body=? WHERE seq=3',(raw.decode(),))
        self.n.begin([]); e=json.loads(self.n.raw_event(4)); e['packet']['evidence_history']={}
        self.n.db.execute('UPDATE events SET body=? WHERE seq=4',(json.dumps(e),))
        with self.assertRaisesRegex(ValueError,'required compact evidence history'): self.n.state()

    def test_real_v062_writer_fixture_and_pending_exposure(self):
        self.n.db.execute('DELETE FROM events')
        rows=(ROOT/'legacy_v062_fixture.jsonl').read_bytes().splitlines()
        self.n.db.executemany('INSERT INTO events(body) VALUES (?)',[(r.decode(),) for r in rows])
        old=self.n.packet()
        self.assertEqual(old['epistemic_gate'],epistemic_gate('0.6.2'))
        self.assertNotIn('evidence_history',old)
        self.assertEqual(self.n.state()['pending_packet_evidence_status'],'LEGACY_PACKET_NO_REQUIRED_EVIDENCE_BINDING')
        self.n.finish(2,'Actual legacy closure')
        p=self.n.begin([])
        self.assertEqual(p['evidence_history']['closure_count'],2)
        self.assertEqual(p['evidence_history']['latest_closure']['status'],'NOT_RECORDED')
        self.assertEqual(self.n.resume()['evidence_history'][0]['status'],'LEGACY_NOT_RECORDED')
        self.assertEqual([self.n.raw_event(i) for i in range(1,5)],rows)
        self.assertEqual(self.n.packet(2),old)

if __name__=='__main__': unittest.main()
