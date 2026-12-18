"""Regression checks for the active requirement, not semantic judgment tests."""
import json
import unittest
from pathlib import Path
from notepad import Notepad, epistemic_gate, require_epistemic_gate

ROOT = Path(__file__).resolve().parent

class RelevanceGateTests(unittest.TestCase):
    def setUp(self):
        self.n = Notepad(':memory:')
        self.addCleanup(self.n.close)
        self.n.init('Audit evidence and remediation')

    def test_observed_failure_explicitly_prohibited(self):
        p = self.n.begin([dict(id='q',role='user',content='Audit screenshots for evidence and remediation')], feedback=False)
        g = p['epistemic_gate']['requirement']
        for text in ('Before committing to a load-bearing decision or response', 'material qualifications, caveats',
                     'Do not introduce propositions merely to state that evidence does not establish them',
                     'Omit qualifications and uncertainties that do not materially affect',
                     'Preserve material uncertainty', 'do not weaken relevant adverse evidence'):
            self.assertIn(text,epistemic_gate('0.6.9')['requirement'])
        self.assertNotIn('Every turn and every decision', g)
        self.assertIn('State qualifications only when material', g)
        self.assertIn('preserve material uncertainty', g)
        self.assertEqual(g, (ROOT/'ACTIVE_GATE.txt').read_text().strip())
        self.assertEqual(p['epistemic_gate']['formula'], 'r_t = P(X_t, B_t)')
        self.assertEqual(self.n.resume()['pending_packet_relevance_status'], 'PRESENT_IN_RECORDED_PACKET')

    def test_old_gate_rejected_for_new_preparation(self):
        p = self.n.begin([])
        p['epistemic_gate'] = epistemic_gate('0.6.3')
        with self.assertRaisesRegex(ValueError, 'required epistemic gate'):
            require_epistemic_gate(p)
        e = json.loads(self.n.raw_event(2)); e['packet'] = p
        self.n.db.execute('UPDATE events SET body=? WHERE seq=2',(json.dumps(e),))
        with self.assertRaisesRegex(ValueError, 'required epistemic gate'):
            self.n.state()

    def test_correction_survives_criterion_revision_and_release(self):
        a = self.n.begin([], 'evidence')
        self.n.finish(1,'Evidence and remediation', 'different criterion')
        b = self.n.begin([], None, feedback=False)
        self.assertEqual(a['epistemic_gate'],b['epistemic_gate'])
        self.assertEqual(b['current_declaration']['status'],'RELEASED')

    def test_actual_failure_not_erased_by_gate(self):
        self.n.begin([])
        failure = 'What the evidence does not establish: unrelated propositions.'
        self.n.finish(1,failure)
        self.assertEqual(self.n.event(3)['response'],failure)
        self.n.begin([])
        self.assertEqual(self.n.resume()['history_review']['last_completed_turn']['response'],failure)

    def test_v063_exact_replay_and_new_gate(self):
        self.n.db.execute('DELETE FROM events')
        rows=(ROOT/'legacy_v063_fixture.jsonl').read_bytes().splitlines()
        self.n.db.executemany('INSERT INTO events(body) VALUES (?)',[(r.decode(),) for r in rows])
        old=self.n.packet()
        self.assertEqual(old['epistemic_gate'],epistemic_gate('0.6.3'))
        state=self.n.state()
        self.assertEqual(state['pending_packet_evidence_status'],'PRESENT_IN_RECORDED_PACKET')
        self.assertEqual(state['pending_packet_relevance_status'],'LEGACY_PACKET_NO_REQUIRED_RELEVANCE_CORRECTION')
        self.n.finish(2,'Actual old closure')
        new=self.n.begin([])
        self.assertEqual(new['epistemic_gate'],epistemic_gate())
        self.assertEqual(new['evidence_history']['closure_count'],2)
        self.assertEqual(self.n.resume()['evidence_history'][0]['status'],'PARTICIPANT_REPORTED')
        self.assertEqual(self.n.packet(2),old)
        self.assertEqual([self.n.raw_event(i) for i in range(1,5)],rows)

if __name__=='__main__': unittest.main()
