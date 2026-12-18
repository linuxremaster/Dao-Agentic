"""Mechanical audit-reconciliation regressions."""
import json, unittest
from notepad import Notepad, epistemic_gate

class AuditReconciliation(unittest.TestCase):
    def setUp(self):
        self.n=Notepad(':memory:'); self.addCleanup(self.n.close); self.n.init('Improve judgment')

    def test_gate_scope_and_v066_replay_gate(self):
        self.assertIn('Load-bearing claims and decisions',epistemic_gate()['requirement'])
        self.assertNotIn('Every turn and every decision',epistemic_gate()['requirement'])
        self.assertIn('Every turn and every decision',epistemic_gate('0.6.6')['requirement'])

    def test_compact_auto_exposure_rich_explicit_readback(self):
        source={'id':'source-1','role':'external_evidence','content':json.dumps({'source_url':'https://example.org/paper','citation':'Author (2026)'})}
        self.n.begin([source])
        self.n.finish(1,'VISIBLE_UNIQUE_PAYLOAD',decisions=[{'decision':'bounded','rationale':'source','evidence':[{'event_ref':2,'block_id':'source-1'}],'status':'JUSTIFICATION_REPORTED'}])
        p=self.n.begin([])
        encoded=json.dumps(p,sort_keys=True)
        self.assertNotIn('VISIBLE_UNIQUE_PAYLOAD',encoded)
        self.assertEqual(p['evidence_history']['closure_count'],1)
        self.assertNotIn('binding',p['evidence_history']['latest_closure'])
        rich=self.n.resume()
        self.assertEqual(rich['history_review']['last_completed_turn']['response'],'VISIBLE_UNIQUE_PAYLOAD')
        self.assertEqual(rich['evidence_history'][0]['binding']['decisions'][0]['decision'],'bounded')

    def test_history_payload_does_not_accumulate(self):
        for turn in range(1,6):
            self.n.begin([]); self.n.finish(turn,'UNIQUE_%d'%turn)
        p=self.n.begin([])
        encoded=json.dumps(p,sort_keys=True)
        for turn in range(1,6): self.assertNotIn('UNIQUE_%d'%turn,encoded)
        self.assertEqual(p['evidence_history']['closure_count'],5)

if __name__=='__main__': unittest.main()
