"""C2 behavioral controls. Use only disposable ledgers and synthetic host records."""
import hashlib
import json
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

import test_repair140 as fixtures
import test_140_controls as controls
from chat_feedback import Notepad, finish, readback, NAME
from turn_collector import snapshot
from runtime.integrations.chat_feedback import chat_feedback as portable
import evidence_authority as authority
import protocol_bridge


class Repairs(unittest.TestCase):
    def manual(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        t = fixtures.Manual()
        t.start(Path(temp.name))
        return t

    def stored(self, path):
        raw = path.read_bytes()
        key = hashlib.sha256(raw).hexdigest()
        copy = path.parent/'evidence'/'imports'/(key+'.bin')
        self.assertEqual(copy.read_bytes(), raw)
        self.assertEqual(copy.stat().st_mode & 0o077, 0)

    def test_optional_time_preserves_capture_and_cannot_be_repaired_on_retry(self):
        for bad in (False, 47, 1.5, {'value':'x'}, [], 'not-a-time'):
            with self.subTest(bad=bad):
                t = self.manual()
                original = t.a.read_bytes()
                data = json.loads(original)
                data['message']['sent_at'] = bad
                t.a.write_text(json.dumps(data))
                out = t.call()
                self.stored(t.a)
                self.assertEqual((out['status'],out['criterion_review'],out['receipt_status']),
                                 ('MATCH','MATCH','COMPLETE'))
                self.assertEqual((out['review_timing'],out['review_timing_reason']),
                                 ('UNVERIFIED',authority.INVALID_TIME))
                with closing(Notepad(t.db,readonly=True)) as n:
                    prefix = fixtures.raw(n)
                    self.assertEqual(len(prefix),7)
                    self.assertEqual(n.event(7)['response'],'Wait.')
                    self.assertNotIn('host_sent_at',n.event(6)['action']['result'])
                for phase in ('recover','after'):
                    if phase=='after':
                        t.a.write_bytes(original)
                    r = t.call(phase)
                    self.assertEqual((r['finish_event'],r['review_timing'],r['review_timing_reason']),
                                     (7,'UNVERIFIED',authority.INVALID_TIME))
                with closing(Notepad(t.db,readonly=True)) as n:
                    self.assertEqual(fixtures.raw(n),prefix)
                    self.assertEqual(n.state()['active_criterion_identity']['revision'],1)
                    self.assertEqual(len(authority.pairs(n.history(),NAME)),1)

    def test_malformed_timing_isolated_from_structural_errors(self):
        t = self.manual()
        original = t.a.read_bytes()
        for bad in (b'{"sent_at":true,"sent_at":false}', b'{"x":NaN}', b'[1e999]'):
            t.a.write_bytes(original.replace(b'"sent_at":', b'"sent_at":'+bad+b',"fixture":'))
            r = t.call('after','--keep-open')
            self.assertEqual(r['status'],'PAIRING_UNRESOLVED')
            self.stored(t.a)
            with closing(Notepad(t.db,readonly=True)) as n:
                self.assertEqual(len(n.history()),4)
        t.a.write_bytes(original)
        self.assertEqual(t.call()['review_timing'],'BEFORE_HOST_SEND_REPORTED')

    def test_parked_reply_with_bad_time_is_retrospective_only(self):
        t = self.manual()
        self.assertEqual(t.cli('park','--ticket',t.ticket)['status'],'PARKED')
        data = json.loads(t.a.read_bytes())
        data['message']['sent_at'] = True
        t.a.write_text(json.dumps(data))
        r = t.call('recover')
        self.assertEqual(r['status'],'RECOVERED_RETROSPECTIVELY')
        self.assertEqual(t.call('recover')['recovery_ref'],r['recovery_ref'])
        with closing(Notepad(t.db,readonly=True)) as n:
            self.assertEqual(n.event(5)['kind'],'abort')
            result = n.event(r['recovery_ref'])['action']['result']
            self.assertEqual((result['visible_text'],result['host_sent_at']),('Wait.',None))
            self.assertEqual(authority.pairs(n.history(),NAME),[])

    def test_send_and_accounting_scope_are_checked_independently(self):
        t = self.manual()
        send, usage = t.a.parent/'send', t.a.parent/'usage'
        minimal = dict(channel='chatgpt',message_id='r')
        for extra in ({},{'room_id':'A','request_id':'q'},{'request_id':'other'},
                      {'room_id':'B'},{'room_id':'A','request_id':'other'},
                      {'request_id':'q','room_id':'B'},{'room_id':False},{'request_id':None}):
            for side in ('send','accounting'):
                with self.subTest(extra=extra,side=side):
                    send.write_text(json.dumps(dict(minimal,status='sent',
                                                    **(extra if side=='send' else {}))))
                    usage.write_text(json.dumps(dict(minimal,usage={'total_tokens':7},
                                                     **(extra if side=='accounting' else {}))))
                    out = t.call('after','--send-receipt',send,'--accounting',usage,original=False)
                    self.assertEqual((out['status'],out['finish_event']),('MATCH',7))
                    self.stored(send)
                    self.stored(usage)
                    steps = out['evidence_index']['steps']
                    again = snapshot(t.db,'q',sent=send,accounting=usage,visible=t.a)['steps']
                    bad = extra.get('room_id','A')!='A' or extra.get('request_id','q')!='q'
                    for key,good in [('send','ACCEPTED_REPORTED'),('accounting','ADAPTER_REPORTED')]:
                        self.assertEqual(again[key],steps[key])
                        if bad and side==key:
                            self.assertNotEqual(steps[key].get('id_binding'),'MATCH')
                            self.assertNotIn('usage',steps[key])
                            self.assertIn(steps[key]['status'],('UNVERIFIED','INVALID_ACCOUNTING',
                                                                'INVALID_AUXILIARY_RECEIPT'))
                            if all(isinstance(v,str) for v in extra.values()):
                                self.assertEqual(steps[key]['id_binding'],'CONFLICT')
                        else:
                            self.assertEqual((steps[key]['status'],steps[key]['id_binding']),(good,'MATCH'))
        with closing(Notepad(t.db,readonly=True)) as n:
            self.assertEqual(len(n.history()),7)
            self.assertEqual(n.state()['active_criterion_identity']['revision'],2)

    def test_unscoped_receipt_cannot_establish_auxiliary_room(self):
        ctx = controls.Clock()
        self.addCleanup(ctx.doCleanups)
        f = ctx.build()
        ctx.close(f,1,fixtures.now())
        ack = f.root/'ack'
        ack.write_text(json.dumps(dict(channel='chatgpt',message_id='r',room_id='A',status='sent')))
        report = snapshot(f.root/'ledger.sqlite','q',sent=ack,expected_room='A')['steps']['send']
        self.assertEqual((report['status'],report['id_binding']),('UNVERIFIED','UNBOUND'))

    def test_portable_serialized_capture_cannot_adopt_timely_revision(self):
        ctx = controls.Clock()
        self.addCleanup(ctx.doCleanups)
        f = ctx.build()
        fixtures.c2.C2Review.envelope(f,'r',fixtures.now())
        seen = []
        original = protocol_bridge.criterion_close
        def check(n,*args,**kwargs):
            self.assertTrue(n.db.in_transaction)
            seen.append(kwargs.get('closing_time'))
            return original(n,*args,**kwargs)
        with patch.object(protocol_bridge,'criterion_close',check):
            r = portable.finish(f.n,f.args)
        e = f.n.event(7)
        self.assertEqual(seen,[e['time']])
        self.assertEqual(e['observed_reply_id'],'r')
        self.assertEqual(r['review_timing'],'BEFORE_HOST_SEND_REPORTED')
        self.assertEqual(e['declaration']['status'],'NO_NEW_DECLARATION')
        self.assertEqual(f.n.state()['active_criterion_identity']['revision'],1)

    def test_portable_keep_requires_observed_id_after_reopen(self):
        for rid in ('r3','other'):
            with self.subTest(receipt=rid):
                ctx = controls.Clock()
                self.addCleanup(ctx.doCleanups)
                f = ctx.build()
                ctx.disputed(f)
                review = ctx.renewed(f,3)
                when = fixtures.now()
                fixtures.c2.C2Review.receipt_at(f,'q3',rid,when)
                before = fixtures.raw(f.n)
                args = NS(reply=f.reply,turn=3,request_id='q3',next_inference_note=None)
                fixtures.c2.C2Review.envelope(f,'r3',when)
                r = portable.finish(f.n,args)
                expected = 'MATCH' if rid=='r3' else 'CAPTURED_UNVERIFIED'
                self.assertEqual(r['status'],expected)
                with closing(Notepad(f.root/'ledger.sqlite',readonly=True)) as n:
                    self.assertEqual(fixtures.raw(n)[:len(before)],before)
                    self.assertEqual(n.history()[-1]['observed_reply_id'],'r3')
                    self.assertEqual(n.history()[-1]['response'],f.body)
                    self.assertEqual(portable.readback(n,args)['status'],expected)
                    fixtures.c2.C2Review.envelope(f,rid,when)
                    self.assertEqual(portable.readback(n,args)['status'],expected)
                    support = n.state()['criterion_provenance']
                    self.assertEqual(support.get('support_ref'),review if rid=='r3' else None)
                    self.assertEqual(support['status'],'CURRENT_KEEP_REPORTED' if rid=='r3'
                                     else 'REVIEW_PROVENANCE_UNRESOLVED')
                view = f.n.begin([dict(id='q4',role='user',content='Continue')],continue_criterion_ref=7)
                self.assertEqual(view['criterion_provenance'],support)
                self.assertEqual(view['criterion_identity']['revision'],2)

    def test_keep_with_bad_time_cannot_borrow_stored_clock_or_retry(self):
        for writer in (finish,portable.finish):
            for prior_receipt in (False,True):
                with self.subTest(portable=writer is portable.finish,prior=prior_receipt):
                    ctx = controls.Clock()
                    self.addCleanup(ctx.doCleanups)
                    f = ctx.build()
                    ctx.disputed(f)
                    ctx.renewed(f,3)
                    when = fixtures.now()
                    if prior_receipt:
                        fixtures.c2.C2Review.receipt_at(f,'q3','r3',when)
                    args = NS(reply=f.reply,turn=3,request_id='q3',next_inference_note=None)
                    fixtures.c2.C2Review.envelope(f,'r3',{'bad':True})
                    prior = fixtures.raw(f.n)
                    out = writer(f.n,args)
                    self.assertEqual((out['status'],out['review_timing']),('MATCH','UNVERIFIED'))
                    rows = fixtures.raw(f.n)
                    self.assertEqual(rows[:len(prior)],prior)
                    fixtures.c2.C2Review.envelope(f,'r3',when)
                    self.assertEqual(writer(f.n,args)['review_timing'],'UNVERIFIED')
                    with closing(Notepad(f.root/'ledger.sqlite',readonly=True)) as n:
                        self.assertEqual(readback(n,args)['review_timing_reason'],authority.INVALID_TIME)
                        self.assertEqual(n.state()['criterion_provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')
                        self.assertEqual(fixtures.raw(n),rows)
                    view = f.n.begin([dict(id='q4',role='user',content='Continue')],continue_criterion_ref=7)
                    self.assertEqual(view['criterion_provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')
                    self.assertEqual(view['criterion_identity']['revision'],2)

if __name__=='__main__':
    unittest.main()
