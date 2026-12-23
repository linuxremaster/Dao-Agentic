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


if __name__ == '__main__':
    unittest.main()
