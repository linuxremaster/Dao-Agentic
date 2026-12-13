"""Synthetic mechanical tests; no evidence of hidden inference or improvement."""
import json
from pathlib import Path
import unittest
from notepad import Notepad, epistemic_gate

ROOT = Path(__file__).resolve().parent

def block(i, text):
    return {'id': i, 'role': 'user', 'content': text}

class HistoryGateTests(unittest.TestCase):
    def setUp(self):
        self.n = Notepad(':memory:')
        self.addCleanup(self.n.close)

    def test_first_turn_explicit_unknown_not_fabricated(self):
        self.n.init('Investigate judgment')
        p = self.n.begin([], feedback=False)
        h = p['history_review']
        self.assertEqual(h['original_purpose_ref'], 1)
        self.assertEqual(h['through_event_ref'], 1)
        self.assertIsNone(h['last_completed_turn'])
        self.assertEqual(h['participant_reported_feedback_count'], 0)
        self.assertEqual(h['review_performed'], 'UNKNOWN')
        self.assertEqual(h['external_history_coverage'], 'UNKNOWN')
        self.assertIsNone(p['current_purpose'])
        self.assertNotIn('The coin must not be forgotten', p['epistemic_gate']['requirement'])
        self.assertIn('Recover the current purpose', p['epistemic_gate']['requirement'])
        self.assertEqual(self.n.packet(), p)

    def test_history_and_feedback_automatic_even_when_optional_feedback_off(self):
        self.n.init('Improve judgment')
        self.n.begin([block('q','Find equivalent prior work')], 'equivalence',
                     purpose='Find equivalent prior work', purpose_source='q')
        self.n.finish(1, 'Replace the formula')
        p = self.n.begin([block('f','I asked for evidence, not replacement')],
                         observations=[{'target_ref':3,'source_block_id':'f'}], feedback=False)
        h = p['history_review']
        self.assertEqual(h['last_completed_turn']['closure_ref'], 3)
        self.assertNotIn('response', h['last_completed_turn'])
        self.assertNotIn('context', h['last_completed_turn'])
        self.assertEqual(h['current_reported_feedback_refs'][0]['target_ref'], 3)
        self.assertEqual(self.n.resume()['history_review']['last_completed_turn']['response'], 'Replace the formula')
        self.n.finish(2, 'Correction acknowledged')
        self.n.begin([], None, feedback=False); self.n.finish(3, 'Unrelated output')
        p = self.n.begin([], feedback=False)
        h = p['history_review']
        self.assertEqual(h['last_completed_turn']['closure_ref'], 7)
        self.assertEqual(self.n.resume()['history_review']['last_completed_turn']['response'], 'Unrelated output')
        self.assertEqual(h['participant_reported_feedback_count'], 1)
        self.assertEqual(p['recovered_feedback'], [])
        self.assertIsNone(p['comparisons'])
        self.assertEqual(h['review_performed'], 'UNKNOWN')
        self.assertEqual(p, self.n.packet())

    def test_aborted_preparation_not_completed_or_current(self):
        self.n.init('purpose')
        self.n.begin([block('a','A')], 'A'); self.n.finish(1, 'answer A')
        self.n.begin([block('b','B')], 'B'); self.n.abort(2, 'unsent')
        p = self.n.begin([], None)
        h = p['history_review']
        self.assertEqual(h['last_completed_turn']['closure_ref'], 3)
        self.assertEqual(h['other_latest_preparation']['closure_ref'], 5)
        self.assertEqual(self.n.resume()['history_review']['last_completed_turn']['response'], 'answer A')
        self.assertEqual(h['other_latest_preparation']['closure_kind'], 'abort')
        self.assertEqual(p['current_declaration']['status'], 'RELEASED')
        self.assertIsNone(p['current_purpose'])
        self.assertEqual(self.n.resume()['pending_packet_history_status'], 'PRESENT_IN_RECORDED_PACKET')

    def test_missing_or_falsified_history_rejected_without_new_write(self):
        self.n.init('purpose'); self.n.begin([]); self.n.finish(1,'source answer')
        self.n.begin([]); raw = self.n.raw_event(4)
        for change in ('missing','answer','review','reference'):
            e = json.loads(raw)
            if change == 'missing': del e['packet']['history_review']
            elif change == 'answer': e['packet']['history_review']['last_completed_turn']['closure_ref'] = 999
            elif change == 'review': e['packet']['history_review']['review_performed'] = 'VERIFIED'
            else: e['packet']['history_review']['through_event_ref'] = 1
            self.n.db.execute('UPDATE events SET body=? WHERE seq=4',(json.dumps(e),))
            with self.assertRaisesRegex(ValueError,'required compact history review missing or altered'):
                self.n.finish(2,'response')
            self.assertEqual(len(self.n.history()),4)
        self.n.db.execute('UPDATE events SET body=? WHERE seq=4',(raw.decode(),))
        self.n.finish(2,'unjustified recurrence')
        self.assertEqual(self.n.event(5)['response'],'unjustified recurrence')

    def test_v061_real_writer_pending_preserved_and_new_gate(self):
        rows = (ROOT/'legacy_v061_fixture.jsonl').read_bytes().splitlines()
        self.n.db.executemany('INSERT INTO events(body) VALUES (?)', [(r.decode(),) for r in rows])
        old = self.n.packet()
        self.assertEqual(old['epistemic_gate'], epistemic_gate('0.6.1'))
        self.assertNotIn('history_review',old)
        self.assertEqual(self.n.resume()['pending_packet_history_status'],'LEGACY_PACKET_NO_REQUIRED_HISTORY_REVIEW')
        self.n.finish(2,'actual closure')
        p = self.n.begin([])
        self.assertEqual(p['history_review']['participant_reported_feedback_count'],1)
        self.assertEqual(self.n.resume()['history_review']['participant_reported_feedback'][0]['source_block']['content'],'You substituted the question.')
        self.assertEqual(self.n.resume()['history_review']['last_completed_turn']['response'],'actual closure')
        self.assertEqual(self.n.packet(2),old)
        self.assertEqual([self.n.raw_event(i) for i in range(1,len(rows)+1)],rows)

    def test_historical_readback_cannot_gain_later_feedback(self):
        self.n.init('purpose'); a = self.n.begin([]); self.n.finish(1,'response')
        b = self.n.begin([block('f','correction')],observations=[{'target_ref':3,'source_block_id':'f'}]); self.n.finish(2,'revised')
        c = self.n.begin([])
        self.assertEqual(self.n.packet(1),a)
        self.assertEqual(self.n.packet(2),b)
        self.assertEqual(a['history_review']['participant_reported_feedback_count'],0)
        self.assertEqual(c['history_review']['participant_reported_feedback_count'],1)
        self.assertEqual(c['history_review']['review_performed'],'UNKNOWN')

if __name__ == '__main__': unittest.main()
