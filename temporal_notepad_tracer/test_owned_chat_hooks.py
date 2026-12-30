import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest

from owned_chat_hooks import ChatHooks, ROOT, VisibleReply


class HooksTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.db = self.root / 'ledger.sqlite'
        subprocess.run([str(ROOT / 'tracer'), 'init', '--purpose', 'Synthetic hook test'],
                       env={**os.environ, 'TRACER_DB': str(self.db)}, check=True,
                       capture_output=True, text=True)
        self.hooks = ChatHooks(self.db, self.root / 'witness', run='test', enabled=True)
        self.hooks.initialize_witness()
        self.calls = []

    def turn(self, id, prompt='Where should this go?', *, answer='Draft', shown=None,
             hidden=False, wrong_binding=False, **options):
        host = {}
        def generate(text, card):
            self.calls.append(('generate', text, card))
            return answer if card is None else card['correction']['quote']
        def send(draft):
            self.calls.append(('send', draft))
            r = VisibleReply('wrong' if wrong_binding else id, 'reply-'+id,
                             draft if shown is None else shown,
                             '2026-01-01T00:00:00Z')
            host[r.reply_id] = r
            return r.reply_id
        def read(reply_id):
            self.calls.append(('read', reply_id))
            return None if hidden else host[reply_id]
        return self.hooks.handle(id, prompt, generate=generate, send=send,
                                 read_visible=read, **options)

    def test_exact_visible_reply_not_draft(self):
        r = self.turn('first', shown='Published content')
        self.assertEqual(r['status'], 'CAPTURED')
        self.assertFalse(r['draft_matches_visible'])
        self.assertEqual(r['capture']['status'], 'MATCH')
        self.assertEqual(self.hooks.report()['turns'], {'first': 'captured'})
        event = self.hooks._cli('event','--seq',r['capture']['finish_event'])
        self.assertEqual(event['response'], 'Published content')

    def test_identical_requests_deliver_selected_criterion_to_pair(self):
        inputs = []
        for i, value in enumerate(('Keep internal', 'Share with reviewers')):
            for step in ('declare', 'continue'):
                self.calls.clear()
                opts = {'criterion':value} if step == 'declare' else {'continue_ref':ref}
                result = self.turn(f'{i}-{step}', **opts)
                self.assertEqual(result['status'], 'CAPTURED')
                prompt = self.calls[0][1]
                packet = self.hooks._cli('packet','--turn',2*i+1)
                ref = packet['criterion_identity']['declaration_event_ref']
                self.assertEqual(packet['context'][0]['content'], 'Where should this go?')
                selected = json.loads(prompt.split('Governing criterion (prepared context):\n',1)[1]
                                      .split('\n\nUser request:',1)[0])
                self.assertEqual(selected['criterion']['value'],value)
                self.assertEqual(selected['criterion_identity']['declaration_event_ref'],ref)
                inputs.append(prompt)
        self.assertNotEqual(inputs[0],inputs[2])
        self.assertNotEqual(inputs[1],inputs[3])
        self.calls.clear()
        self.assertEqual(self.turn('ordinary')['status'],'CAPTURED')
        self.assertNotIn('Governing criterion (prepared context)',self.calls[0][1])

    def test_lost_context_holds_before_either_callback(self):
        self.turn('base',criterion='Keep internal')
        cli = self.hooks._cli
        def missing(command,*args):
            result = cli(command,*args)
            if command == 'chat-begin':
                result['criterion_projection'].pop('criterion')
            return result
        self.hooks._cli = missing
        def forbidden(*args):
            self.fail('called before required context was delivered')
        for key, opts in [('new',dict(criterion='New scope')),
                          ('carry',dict(continue_ref=2,with_projection=True))]:
            result = self.hooks.handle(key,'Same request',generate=forbidden,
                                       send=forbidden,read_visible=forbidden,**opts)
            self.assertEqual(result['status'],'HELD')
            self.assertTrue(result['witness_settled'])
            self.assertEqual(cli('view')['latest_preparation_closure_kind'],'abort')

    def test_projected_selection_is_current_and_preserves_the_preparation(self):
        text = '  Same request\r\n'
        prior = 'Internal reviewers only'
        for name, mode, opts in [
                ('declare', 'DECLARED', {'criterion':prior}),
                ('ordinary', 'CAPTURE_ONLY', {}),
                ('carry', 'EXPLICIT_CONTINUATION', {'continue_ref':2})]:
            seen = []
            def generate(request, card, view):
                self.assertEqual(request, text)
                self.assertIsNone(card)
                packet = self.hooks._cli('packet')
                seen.append(packet)
                self.assertEqual(view['criterion_selection'], packet['criterion_selection'])
                self.assertEqual(view['criterion_selection']['mode'], mode)
                raw = packet['criterion_projection']
                self.assertEqual(raw['criterion']['value'], prior)
                self.assertEqual(view['active_gate'], raw['active_gate'])
                if mode == 'CAPTURE_ONLY':
                    self.assertEqual(view['status'], 'CAPTURE_ONLY')
                    for field in ('criterion','criterion_identity','criterion_provenance'):
                        self.assertIsNone(view[field])
                    self.assertNotIn(prior, json.dumps(view))
                else:
                    self.assertEqual(view, dict(raw, criterion_selection=packet['criterion_selection']))
                    self.assertEqual(view['criterion']['event_ref'], 2)
                view['criterion_selection'].clear()
                view['active_gate'].clear()
                return 'Fixture'
            def admit(draft, witnessed, prep):
                self.assertEqual(prep, seen[0])
                return True
            r = self.hooks.handle(name, text, with_projection=True, generate=generate,
                                  before_send=admit, send=lambda draft: 'r-'+name,
                                  read_visible=lambda rid: VisibleReply(name, rid, 'Fixture'), **opts)
            self.assertEqual(r['status'], 'CAPTURED')
            self.assertTrue(r['witness_settled'])
            self.assertEqual(self.hooks._cli('packet','--turn',seen[0]['turn']), seen[0])

    def test_projected_capture_rejects_lost_or_substituted_mode(self):
        self.turn('prior',criterion='Private')
        cli = self.hooks._cli
        def forbidden(*args):
            self.fail('unverified selection crossed callback boundary')
        for fault in ('missing','substituted','wrong-command'):
            def changed(cmd,*args):
                if cmd == 'chat-begin' and fault == 'wrong-command':
                    args = (*args[:-1], '--continue-criterion', 2)
                result = cli(cmd,*args)
                if cmd == 'chat-begin' and fault == 'missing':
                    result.pop('criterion_selection')
                if cmd == 'chat-begin' and fault == 'substituted':
                    result['criterion_selection']['mode'] = 'EXPLICIT_CONTINUATION'
                return result
            self.hooks._cli = changed
            result = self.hooks.handle(fault,'Same request',with_projection=True,
                                       generate=forbidden,send=forbidden,read_visible=forbidden)
            self.assertEqual(result['status'],'HELD')
            self.assertTrue(result['witness_settled'])
            self.assertEqual(cli('view')['latest_preparation_closure_kind'],'abort')

    def test_lookup_before_generation_and_hold_on_wrong_scope(self):
        a = self.turn('mistake', answer='Share publicly', criterion='Private only')
        p = self.hooks._cli('packet', '--turn', 1)
        scope = {k:p['criterion_identity'][k] for k in ('id','revision','declaration_event_ref')}
        b = self.turn('correction', 'Private reviewers only.', continue_ref=scope['declaration_event_ref'])
        card = {'criterion': scope,
                'mistake': {'finish_event':a['capture']['finish_event'], 'role':'assistant',
                            'id':'reply-mistake','quote':'Share publicly'},
                'correction': {'finish_event':b['capture']['finish_event'], 'role':'user',
                               'id':'correction','quote':'Private reviewers only.'}}
        catalog = self.root/'catalog.json'
        catalog.write_text(json.dumps({'schema':'pre-reply/v2','cards':{'test':card}}))
        self.calls.clear()
        r = self.turn('successor', continue_ref=scope['declaration_event_ref'],
                      catalog=catalog, key='test', require_correction=True)
        self.assertEqual(r['pre_reply'],'SOURCE_VERIFIED')
        self.assertEqual(r['status'],'CAPTURED')
        self.assertEqual([c[0] for c in self.calls], ['generate','send','read'])
        self.assertEqual(self.calls[1], ('send','Private reviewers only.'))
        self.calls.clear()
        r = self.turn('wrong-scope', criterion='Choose public distribution',
                      catalog=catalog, key='test', require_correction=True)
        self.assertEqual(r['status'],'HELD')
        self.assertEqual(self.calls,[])
        self.assertEqual(self.hooks.report()['turns']['wrong-scope'], 'gap')

    def test_missing_and_misbound_readback_not_receipts(self):
        for name, options in [('missing', {'hidden':True}), ('misbound', {'wrong_binding':True})]:
            r = self.turn(name, **options)
            self.assertEqual(r['status'],'READBACK_UNKNOWN')
            self.assertEqual(self.hooks.report()['turns'][name], 'pending')
            self.assertFalse(self.hooks._cli('view')['pending'])

    def test_witness_survives_unavailable_tracer(self):
        temp = self.db.with_suffix('.away')
        self.db.rename(temp)
        r = self.turn('gap')
        self.assertEqual(r['status'],'HELD')
        self.assertEqual(r['pre_reply'],'PREPARATION_UNVERIFIED')
        self.assertEqual(self.calls,[])
        self.assertEqual(self.hooks.report()['turns'], {'gap':'unknown'})
        temp.rename(self.db)
        self.assertEqual(self.hooks.report()['turns'], {'gap':'gap'})

    def test_capture_off_rejected_before_any_action(self):
        before = self.db.read_bytes()
        with self.assertRaisesRegex(ValueError, 'capture required'):
            ChatHooks(self.db, self.root/'off-witness',run='off',enabled=False)
        self.assertFalse((self.root/'off-witness').exists())
        self.assertEqual(self.calls,[])
        self.assertEqual(before,self.db.read_bytes())

    def test_unavailable_witness_holds_before_generation(self):
        self.hooks.witness.rename(self.root/'away-witness')
        before=self.db.read_bytes()
        result=self.turn('no-witness')
        self.assertEqual(result,{'status':'HELD','pre_reply':'UNKNOWN_WITNESS'})
        self.assertEqual(self.calls,[])
        self.assertEqual(before,self.db.read_bytes())

    def test_repeated_host_id_does_not_send_twice(self):
        self.turn('once')
        with self.assertRaisesRegex(ValueError, 'do not resend'):
            self.turn('once')
        self.assertEqual(sum(t[0]=='send' for t in self.calls),1)

    def test_witness_stores_ids_not_transcript(self):
        self.turn('meta', 'SENSITIVE_SYNTHETIC_PROMPT', answer='SENSITIVE_SYNTHETIC_REPLY')
        data = (self.hooks.witness/'host.db').read_bytes()
        self.assertNotIn(b'SENSITIVE_SYNTHETIC',data)
        with sqlite3.connect(self.hooks.witness/'host.db') as db:
            self.assertEqual(db.execute('select id,settled from seen').fetchall(), [('meta',1)])


class OccurrenceTest(unittest.TestCase):
    setUp = HooksTest.setUp
    turn = HooksTest.turn

    def prepare_pair(self):
        a = self.turn('mistake', answer='Share publicly', criterion='Decide who may see it')
        scope = self.hooks._cli('packet', '--turn', 1)['criterion_identity']
        b = self.turn('correction', 'Reviewers only.', continue_ref=2)
        self.card = {
            'criterion': {k: scope[k] for k in ('id', 'revision', 'declaration_event_ref')},
            'mistake': {'finish_event': a['capture']['finish_event'], 'role': 'assistant',
                        'id': 'reply-mistake', 'quote': 'Share publicly'},
            'correction': {'finish_event': b['capture']['finish_event'], 'role': 'user',
                           'id': 'correction', 'quote': 'Reviewers only.'}}
        catalog = self.root / 'catalog.json'
        catalog.write_text(json.dumps({'schema': 'pre-reply/v2', 'cards': {'scope': self.card}}))
        self.options = dict(continue_ref=2, catalog=catalog, key='scope', require_correction=True)
        self.calls.clear()

    def dispute(self, *, bound=True, incomplete=False):
        from contextlib import closing
        from chat_feedback import Notepad, NAME, sha
        with closing(Notepad(self.db)) as n:
            p = n.begin([{'id': 'other', 'role': 'user', 'content': 'Different request'}])
            other = p['criterion_projection']['history_through_event'] + 1
            body = 'Different reply'
            s = n.import_action_start(other, NAME, {'request_id': 'other' if bound else 'wrong',
                                      'reply_id': 'reply-mistake', 'body_sha256': sha(body)})
            if not incomplete:
                n.import_action_result(s, 'RETURNED', {'message_id': 'reply-mistake', 'body_sha256': sha(body)})
            n.finish(p['turn'], body)

    def test_conflict_outside_denominator_blocks_current_credit_and_delivery(self):
        from runtime.integrations.capture_baseline.coverage_meter import reconcile
        self.prepare_pair()
        self.assertEqual(reconcile(self.db, ['mistake'])['counts']['captured'], 1)
        self.dispute()
        before = self.db.read_bytes()
        self.assertEqual(self.hooks.report()['turns']['mistake'], 'unknown')
        with self.subTest('meter'):
            rows = reconcile(self.db, ['mistake', 'correction', 'unseen'])['requests']
            self.assertEqual([r['status'] for r in rows], ['unknown', 'captured', 'not_captured'])
            self.assertNotIn('finish_event', rows[0])
        with self.subTest('delivery'):
            held = self.turn('next', **self.options)
            self.assertEqual(held['status'], 'HELD')
            self.assertNotEqual(held['pre_reply'], 'SOURCE_VERIFIED')
            self.assertEqual(self.calls, [])
            self.assertEqual(self.db.read_bytes(), before)

    def test_conflict_cannot_rewrite_history_or_requalify_on_reuse(self):
        from runtime.integrations.capture_baseline.coverage_meter import reconcile
        self.prepare_pair()
        self.assertEqual(self.turn('clean', **self.options)['pre_reply'], 'SOURCE_VERIFIED')
        old = self.hooks._cli('packet', '--turn', 3)
        self.dispute(incomplete=True)
        self.assertEqual(self.hooks._cli('packet', '--turn', 3), old)
        self.assertEqual(reconcile(self.db, ['mistake'])['requests'][0]['status'], 'unknown')
        self.calls.clear()
        self.assertEqual(self.turn('new', **self.options)['status'], 'HELD')
        self.assertEqual(self.calls, [])
        self.assertEqual(self.turn('unrelated')['status'], 'CAPTURED')

    def test_malformed_second_start_on_same_target_withholds_credit(self):
        from contextlib import closing
        from chat_feedback import Notepad, NAME, authority
        from runtime.integrations.capture_baseline.coverage_meter import reconcile
        from runtime.integrations.pre_reply.pre_reply import lookup
        self.prepare_pair()
        with closing(Notepad(self.db)) as n:
            n.import_action_start(2, NAME, {'reply_id': 'unrelated'})
            events = n.history()
            self.assertEqual(len(authority.occurrence_claims(events, 'reply-mistake')), 1)
            receipt = authority.receipt(events, events[1])
            self.assertEqual((receipt['status'], receipt['reason']),
                             ('INVALID', 'ambiguous receipt occurrence'))
        before = self.db.read_bytes()
        self.assertEqual(self.hooks.report()['turns']['mistake'], 'unknown')
        rows = reconcile(self.db, ['mistake', 'correction'])['requests']
        self.assertEqual(rows[0], {'request_id': 'mistake', 'status': 'unknown'})
        self.assertEqual(rows[1]['status'], 'captured')
        legacy = self.root / 'legacy.json'
        pair = {k: self.card[k] for k in ('mistake', 'correction')}
        legacy.write_text(json.dumps({'schema':'pre-reply/v1', 'cards':{'scope':pair}}))
        self.assertEqual(lookup(self.db, legacy, 'scope', 9)['status'], 'unverified')
        self.assertEqual(self.turn('next', **self.options)['status'], 'HELD')
        self.assertEqual(self.calls, [])
        self.assertEqual(self.db.read_bytes(), before)

    def test_unbound_reply_id_does_not_override_valid_occurrence(self):
        from runtime.integrations.capture_baseline.coverage_meter import reconcile
        self.prepare_pair()
        self.dispute(bound=False)
        self.assertEqual(reconcile(self.db, ['mistake'])['counts']['captured'], 1)
        self.assertEqual(self.turn('next', **self.options)['pre_reply'], 'SOURCE_VERIFIED')

    def test_late_dispute_stops_send_without_losing_historical_packet(self):
        from contextlib import closing
        from chat_feedback import Notepad, NAME, sha
        self.prepare_pair()
        def generate(prompt, card):
            self.assertEqual(card, self.card)
            with closing(Notepad(self.db)) as n:
                current = n.packet()
                n.import_action_start(6, NAME, {'request_id': 'correction',
                    'reply_id': 'reply-mistake', 'body_sha256': sha('Other body')})
                with self.assertRaisesRegex(ValueError, 'correction receipt unverified'):
                    n.packet()
                self.assertEqual(n.packet(3), current)
            return 'Draft'
        result = self.hooks.handle('pending', 'Where?', generate=generate,
                                   send=self.fail, read_visible=self.fail, **self.options)
        self.assertEqual(result['status'], 'HELD')
        self.assertEqual(result['pre_reply'], 'CORRECTION_UNVERIFIED')
        self.assertTrue(result['witness_settled'])


if __name__ == '__main__':
    unittest.main()
