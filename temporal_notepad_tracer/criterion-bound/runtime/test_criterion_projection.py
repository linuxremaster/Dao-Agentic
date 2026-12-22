import json
import tempfile
import unittest
from pathlib import Path
from notepad import Notepad, projection_ref

def block(key, text):
    return {'id': key, 'role': 'user', 'content': text}

class ProjectionTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.n = Notepad(Path(d.name) / 'ledger.sqlite')
        self.addCleanup(self.n.close)
        self.n.init('continuity across interruptions')
        self.n.begin([block('scope', 'Private review only'), block('unrelated', 'Weather')], 'Respect publication scope')
        self.n.finish(1, 'No release')
        self.before = [self.n.raw_event(i) for i in (1, 2, 3)]

    def test_exact_current_and_historical_source_with_same_revision(self):
        p = self.n.begin([block('next', 'Can we publish?')], continue_criterion_ref=2,
                         projection_sources=[projection_ref('2:scope')])
        v = p['criterion_projection']
        self.assertEqual(v['criterion']['event_ref'], 2)
        self.assertEqual(v['criterion_identity'], self.n.packet(1)['criterion_identity'])
        self.assertEqual(v['history_through_event'], 3)
        self.assertEqual(v['supplied_inputs'], [projection_ref('4:next')])
        self.assertEqual([e['source']['content'] for e in v['selected_history']], ['Private review only'])
        self.assertEqual(v['provider_use'], 'UNKNOWN')
        self.assertEqual(self.n.state()['pending_packet_relevance_status'], 'OPERATIONAL_PROJECTION')
        self.assertEqual(v['semantic_relevance'], 'NOT_EVALUATED')
        self.assertEqual(self.n.packet(2), p)
        self.n.finish(2, 'Keep it private')
        self.assertEqual(self.n.event(5)['criterion_projection_ref'], 4)
        self.assertEqual([self.n.raw_event(i) for i in (1, 2, 3)], self.before)

    def test_revision_and_finish_declaration_not_backdated(self):
        p = self.n.begin([block('next', 'Different scope')], 'Check separate approval', revise_criterion_ref=2,
                         projection_sources=[projection_ref('3')])
        v = p['criterion_projection']
        self.assertEqual(v['criterion_identity']['revision'], 2)
        self.assertEqual(v['criterion']['event_ref'], 4)
        self.n.finish(2, 'No separate approval', 'Next criterion')
        self.assertEqual(self.n.packet(2)['criterion_projection'], v)
        self.assertEqual(self.n.projection_audit()['rows'][-1]['status'], 'DECLARED_AT_FINISH_NOT_PREPARATION')

    def test_reject_stale_invalid_and_duplicate_without_writing(self):
        for refs in ['5', '2:missing', '2']:
            with self.assertRaises(ValueError):
                self.n.begin([block('next', 'Continue')], continue_criterion_ref=2,
                             projection_sources=[projection_ref(refs)])
        with self.assertRaises(ValueError):
            self.n.begin([block('next', 'Continue')], projection_sources=[projection_ref('3')]*2)
        self.assertEqual(self.n.history()[-1]['seq'], 3)

    def test_release_does_not_fabricate_a_selection(self):
        p = self.n.begin([block('unscoped','Release')], None)
        self.assertEqual(p['criterion_projection']['status'], 'NO_DECLARED_CRITERION')
        self.assertEqual(p['criterion_projection']['supplied_inputs'], [])
        self.n.abort(2, 'did not proceed')
        self.assertEqual(self.n.event(5)['criterion_projection_ref'], 4)

    def test_missing_history_is_not_assumed_consulted(self):
        p = self.n.begin([block('next', 'Continue')])
        self.assertEqual(p['criterion_projection']['history_selection'], 'NOT_RECORDED')

    def test_replay_rejects_altered_criterion_or_closure(self):
        self.n.begin([block('next', 'Continue')])
        self.n.finish(2, 'Done')
        body = json.loads(self.n.raw_event(4))
        body['criterion_projection']['criterion']['event_ref'] = 1
        self.n.db.execute('UPDATE events SET body=? WHERE seq=4', (json.dumps(body),))
        with self.assertRaisesRegex(ValueError, 'invalid criterion projection'):
            self.n.packet(2)

    def test_replay_rejects_wrong_closure_target(self):
        self.n.begin([block('next', 'Continue')])
        self.n.finish(2, 'Done')
        body = json.loads(self.n.raw_event(5))
        body['criterion_projection_ref'] = 2
        self.n.db.execute('UPDATE events SET body=? WHERE seq=5', (json.dumps(body),))
        with self.assertRaisesRegex(ValueError, 'closure is not bound'):
            self.n.state()
