"""Synthetic controls for portable denials, source binding and distribution identity."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace as NS
import tempfile
import unittest

from chat_feedback import Notepad, NAME, finish, readback, sha
from runtime.integrations.chat_feedback import chat_feedback as portable
from runtime.integrations.capture_baseline.baseline import verified_ledger_receipts
from capture_window import records
import evidence_authority as au
import install
import test_repair140 as fx
import test_140_controls as controls


class PortableDenial(unittest.TestCase):
    body = 'Wait.\r\n'

    def new(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.db = self.root/'db.sqlite'
        n = Notepad(self.db)
        self.addCleanup(n.close)
        n.init('Check the binding')
        n.begin([dict(role='user',id='q',content='Request'),
                 dict(role='user',id='other',content='Other block')], 'Check approval')
        return n

    def denial(self, rid='seen', ref=2, block='q'):
        return dict(decision=au.UNBOUND_PORTABLE, status='INSUFFICIENT_EVIDENCE',
                    rationale=json.dumps(dict(observed_reply_id=rid)),
                    evidence=[dict(event_ref=ref,block_id=block)])

    def args(self, q, rid, turn):
        path = self.root/(q+'-'+rid+'.json')
        path.write_text(json.dumps(fx.msg('aeon',rid,self.body,None,q,fx.now())))
        return NS(request_id=q,turn=turn,reply=path,next_inference_note=None)

    def test_bound_denial_without_receipt_never_grants_ownership(self):
        n = self.new()
        n.finish(1,self.body,decisions=[self.denial()])
        ev = n.history()
        self.assertFalse(au.occurrence_claims(ev,'seen'))
        self.assertEqual(au.receipt(ev,ev[1])['status'],'ABSENT')
        a = self.args('q','seen',1)
        alone = readback(n,a)
        self.assertEqual(alone['status'],'CAPTURED_UNVERIFIED')
        self.assertEqual(alone['portable_denial_refs'],[3])
        self.assertNotIn('timestamp_status',alone)
        n.begin([dict(role='user',id='next',content='Continue')])
        b = self.args('next','seen',2)
        before = fx.raw(n)
        self.assertEqual(portable.finish(n,b)['status'],'CAPTURED_UNVERIFIED')
        saved = fx.raw(n)
        self.assertEqual(saved[:len(before)],before)
        self.assertEqual(n.history()[-1]['response'],self.body)
        for arg in (a,b):
            with closing(Notepad(self.db,readonly=True)) as m:
                for lookup in (readback,portable.readback):
                    out = lookup(m,arg)
                    self.assertEqual(out['status'],'AMBIGUOUS')
                    self.assertEqual(out['candidate_preparation_refs'],[2,4])
                    self.assertEqual(out['portable_denial_refs'],[3])
                    self.assertNotIn('request_id',out)
            self.assertEqual(finish(n,arg)['status'],'CAPTURED_UNVERIFIED')
        self.assertEqual(fx.raw(n),saved)
        self.assertEqual(verified_ledger_receipts(self.db,{'q','next'}),set())
        self.assertEqual(records(self.db)[2]['seen'],{'q','next'})

    def test_wrong_receipt_and_distinct_control(self):
        n = self.new()
        for rid in ('seen','other'):
            with self.subTest(rid=rid), closing(Notepad(':memory:')) as m:
                n.db.backup(m.db)
                s = m.import_action_start(2,NAME,dict(request_id='q',reply_id='wrong',body_sha256=sha(self.body)))
                m.import_action_result(s,'RETURNED',dict(message_id='wrong',body_sha256=sha(self.body),host_sent_at=fx.now()))
                m.finish(1,self.body,decisions=[self.denial()])
                self.assertEqual(au.receipt(m.history(),m.event(2))['status'],'INVALID')
                m.begin([dict(role='user',id='next',content='Continue')])
                actual = self.args('next',rid,2)
                expected = 'MATCH' if rid=='other' else 'CAPTURED_UNVERIFIED'
                out = finish(m,actual)
                self.assertEqual(out['status'],expected)
                self.assertEqual(out.get('timestamp_status'),'RECORDED' if rid=='other' else None)
                old = readback(m,self.args('q','seen',1))
                self.assertEqual(old['status'],'CAPTURED_UNVERIFIED' if rid=='other' else 'AMBIGUOUS')
                alt = readback(m,self.args('q','wrong',1))
                self.assertEqual(alt['status'],'CAPTURED_UNVERIFIED')
                self.assertEqual(alt['receipt_status'],'INVALID')

    def test_malformed_or_unrelated_denial_cannot_dispute_an_independent_id(self):
        n = self.new()
        bad = ['seen','{"message_id":"seen"}','{"observed_reply_id":"seen","extra":0}',
               '{"observed_reply_id":"seen","observed_reply_id":"other"}',
               '{"observed_reply_id":"other","observed_reply_id":"seen"}',
               '{"observed_reply_id":NaN}','{"observed_reply_id":true}',
               '{"observed_reply_id":["seen"]}','{"observed_reply_id":" "}',
               '{"observed_reply_id":"\\ud800"}','['*1200+']'*1200]
        cases = [[dict(self.denial(),rationale=value)] for value in bad]
        cases += [[dict(self.denial(),decision='An unrelated report')],
                  [dict(self.denial(),status='JUSTIFICATION_REPORTED')],
                  [self.denial(block='other')], [dict(self.denial(),evidence=[])],
                  [self.denial(),self.denial('second')], [self.denial('different')]]
        for index,reports in enumerate(cases):
            with self.subTest(case=index), closing(Notepad(':memory:')) as m:
                n.db.backup(m.db)
                m.finish(1,self.body,decisions=reports)
                self.assertFalse(au.observed_closures(m.history(),'seen'))
                m.begin([dict(role='user',id='next',content='Continue')])
                a = self.args('next','seen',2)
                self.assertEqual(finish(m,a)['status'],'MATCH')
                self.assertEqual(readback(m,a)['request_id'],'next')

    def test_diagnostic_must_resolve_to_the_actual_prepared_source(self):
        n = self.new()
        n.finish(1,self.body,decisions=[self.denial()])
        events = n.history()
        self.assertEqual(au.observed_closures(events,'seen')[0]['finish_ref'],3)
        for key,value in [('turn',True),('turn',2),('seq',2),('kind','abort'),
                          ('criterion_projection_ref',1),('observed_reply_id',None),
                          ('declaration',dict(status='DECLARED',value='Other'))]:
            copy = deepcopy(events)
            copy[-1][key] = value
            self.assertEqual(au.observed_closures(copy,'seen'),[],key)
        for key,value in [('preparation_ref',1), ('preparation_ref',2.0), ('status','NOT_RECORDED')]:
            copy = deepcopy(events)
            copy[-1]['evidence_binding'][key] = value
            self.assertEqual(au.observed_closures(copy,'seen'),[],key)
        for key,value in [('reference',dict(event_ref=1,block_id='q')),('exposure','PRIOR_RECORD'),
                          ('origin','OTHER'),('kind','finish'),('source',dict(id='q',role='user',content='Other'))]:
            copy = deepcopy(events)
            copy[-1]['evidence_binding']['decisions'][0]['resolved_sources'][0][key] = value
            self.assertEqual(au.observed_closures(copy,'seen'),[],key)
        copy = deepcopy(events)
        copy[1]['packet']['context'][0]['content'] = 'Changed request'
        self.assertEqual(au.observed_closures(copy,'seen'),[])
        n.begin([dict(role='user',id='q2',content='Independent')])
        n.finish(2,self.body,decisions=[self.denial('unrelated',2,'q')])
        self.assertEqual(au.observed_closures(n.history(),'unrelated'),[])

    def test_recovery_and_later_independent_requalification(self):
        ctx = controls.Clock()
        self.addCleanup(ctx.doCleanups)
        f = ctx.build()
        ctx.close(f,1,fx.now())
        n = f.n
        n.begin([dict(role='user',id='q2',content='Second')],continue_criterion_ref=7)
        previous = n.packet(2)
        n.finish(2,'Different body',decisions=[self.denial('r',8,'q2')])
        self.assertEqual(n.packet(2),previous)
        self.assertEqual(n.state()['criterion_provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')
        previous = fx.raw(n)
        ref = ctx.renewed(f,3)
        ctx.close(f,3,fx.now())
        self.assertEqual(n.state()['criterion_provenance']['support_ref'],ref)
        self.assertEqual(n.state()['active_criterion_identity']['revision'],2)
        self.assertEqual(fx.raw(n)[:len(previous)],previous)
        n.begin([dict(role='user',id='q4',content='Portable observation')])
        p = n.state()['pending_packet_ref']
        n.finish(4,self.body,decisions=[self.denial('denied',p,'q4')])
        self.assertFalse(au.occurrence_claims(n.history(),'denied'))
        n.begin([dict(role='user',id='q5',content='A parked request')])
        p = n.state()['pending_packet_ref']
        n.abort(5,au.PARK)
        park = n.history()[-1]['seq']
        for rid in ('denied','fresh'):
            with closing(Notepad(':memory:')) as m:
                n.db.backup(m.db)
                x = dict(park_ref=park,request_id='q5',reply_id=rid,body_sha256=sha(self.body),
                         room_id='A',direct_parent='q5')
                start = m.import_action_start(p,au.RECOVERY,x)
                result = m.import_action_result(start,'RETURNED',dict(visible_text=self.body,pairing='HOST_PARENT_MATCH'))
                recovery = au.recovery(m.history(),m.event(p),m.event(start),m.event(result))
                self.assertEqual(recovery['status'],'QUALIFIED' if rid=='fresh' else 'INVALID')


class PackageIdentity(unittest.TestCase):
    def test_installer_covers_manifest_and_documented_controls(self):
        root = Path(__file__).resolve().parent
        for doc in ('AUDIT.md','START_HERE.md','LOCAL_CHAT_HOST.md','MANUAL_CHAT_HOOK.md'):
            self.assertIn(install.REVISION,(root/doc).read_text())
        self.assertEqual(install.REVISION,'c3-repairs-140-c4')
        names = {line.split('  ',1)[1].split('/')[0] for line in (root/install.INVENTORY).read_text().splitlines()}
        self.assertEqual(names-{'snapshot'},set(install.BASE))
        for name in ('test_140_c3.py','test_140_c4.py'):
            self.assertIn(name,install.BASE)
            self.assertTrue((root/name).is_file())


if __name__=='__main__':
    unittest.main()
