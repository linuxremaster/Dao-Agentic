"""Offline C3 controls for conflicting observations and unmarked histories."""
from contextlib import closing
from copy import deepcopy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace as NS
import unittest

import test_repair140 as fx
import test_140_controls as controls
from chat_feedback import Notepad, NAME, sha, finish, readback
from runtime.integrations.chat_feedback import chat_feedback as portable
from runtime.integrations.capture_baseline.baseline import verified_ledger_receipts
from capture_window import records
import evidence_authority as auth

UNRESOLVED = 'REVIEW_PROVENANCE_UNRESOLVED'


class Observations(unittest.TestCase):
    def setup_dispute(self):
        ctx = controls.Clock()
        self.addCleanup(ctx.doCleanups)
        f = ctx.build()
        ctx.disputed(f)
        return ctx, f

    def send(self, f, t, rid, writer, mismatch=False):
        when = fx.now()
        req = 'q'+str(t)
        path = f.root/('reply-'+req)
        path.write_text(json.dumps(fx.msg('aeon',rid,f.body,None,stamp=when)))
        args = NS(reply=path,turn=t,request_id=req,next_inference_note=None)
        if mismatch:
            fx.c2.C2Review.receipt_at(f,req,'wrong',when)
        saved = fx.raw(f.n)
        out = writer(f.n,args)
        self.assertEqual(fx.raw(f.n)[:len(saved)],saved)
        end = f.n.history()[-1]
        self.assertEqual((end['response'],end['observed_reply_id']),(f.body,rid))
        return args,out

    def test_reuse_in_either_order_and_distinct_control(self):
        for first,second in ((finish,portable.finish),(portable.finish,finish)):
            for wrong_first in (True,False):
                for reuse in (True,False):
                    with self.subTest(primary_first=first is finish,wrong_first=wrong_first,reuse=reuse):
                        ctx,f = self.setup_dispute()
                        n = f.n
                        ref3 = ctx.renewed(f,3)
                        a,one = self.send(f,3,'r3',first,wrong_first)
                        self.assertEqual(one['status'],'CAPTURED_UNVERIFIED' if wrong_first else 'MATCH')
                        ref4 = ctx.renewed(f,4)
                        cutoff = n.packet(4)
                        b,two = self.send(f,4,'r3' if reuse else 'r4',second,not wrong_first)
                        self.assertEqual(two['status'],'MATCH' if wrong_first and not reuse else 'CAPTURED_UNVERIFIED')
                        history = fx.raw(n)
                        db = f.root/'ledger.sqlite'
                        with closing(Notepad(db,readonly=True)) as m:
                            s = m.state()
                            self.assertEqual(m.packet(4),cutoff)
                            self.assertEqual(s['active_criterion_identity']['revision'],2)
                            support = s['criterion_provenance']
                            self.assertEqual(support['status'],UNRESOLVED if reuse else 'CURRENT_KEEP_REPORTED')
                            self.assertEqual(support.get('support_ref'),None if reuse else ref4 if wrong_first else ref3)
                            for args,writer,mismatch in ((a,first,wrong_first),(b,second,not wrong_first)):
                                seen = readback(m,args)
                                self.assertEqual(portable.readback(m,args),seen)
                                self.assertEqual(seen['status'],'AMBIGUOUS' if reuse else
                                                 'CAPTURED_UNVERIFIED' if mismatch else 'MATCH')
                                if reuse:
                                    self.assertEqual(seen['candidate_preparation_refs'],[11,17])
                                    self.assertEqual(seen['candidate_finish_refs'],[16,len(history)])
                                    self.assertNotIn('request_id',seen)
                                retry = writer(n,args)
                                self.assertEqual(retry['status'],'CAPTURED_UNVERIFIED' if reuse or mismatch else 'MATCH')
                            self.assertEqual(fx.raw(m),history)
                        good = 'q4' if wrong_first else 'q3'
                        self.assertEqual(verified_ledger_receipts(db,{'q3','q4'}),set() if reuse else {good})
                        if reuse:
                            self.assertEqual(records(db)[2]['r3'],{'q3','q4'})
                        self.assertEqual(fx.raw(n),history)
                        view = n.begin([dict(id='q5',role='user',content='Review again')],continue_criterion_ref=7)
                        self.assertEqual(view['criterion_provenance'],support)
                        self.assertEqual(view['criterion_identity']['revision'],2)
                        if reuse:
                            fx.c2.C2Review.keep(f,'q5')
                            ref5 = n.history()[-1]['seq']
                            _,out = self.send(f,5,'r5',first)
                            self.assertEqual(out['status'],'MATCH')
                            self.assertEqual(n.state()['criterion_provenance']['support_ref'],ref5)
                            self.assertEqual(readback(n,a)['status'],'AMBIGUOUS')
                            self.assertEqual(fx.raw(n)[:len(history)],history)

    def scratch(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        folder = Path(tmp.name)
        db = folder/'ledger.sqlite'
        n = Notepad(db)
        self.addCleanup(n.close)
        n.init('Examine evidence')
        n.begin([dict(id='q',role='user',content='Check approval.')],'Authorization required')
        return n,db

    def test_already_returned_receipt_cannot_install_a_conflicting_revision(self):
        for reused in (True,False):
            with self.subTest(reused=reused):
                ctx,f = self.setup_dispute()
                n = f.n
                ctx.renewed(f,3)
                self.send(f,3,'r3',portable.finish,True)
                n.begin([dict(id='q4',role='user',content='Require physical approval.')],
                        continue_criterion_ref=7)
                ref = n.state()['pending_packet_ref']
                draft = f.root/'selection'
                draft.write_text(f.body)
                selected = 'Physical approval required'
                a = NS(turn=4,request_id='q4',candidate=draft,selected=draft,source_event=ref,
                       source_block='q4',basis='Physical approval requested',disposition='revise',
                       revised_criterion=selected,proposed_criterion='Written approval required',
                       proposed_relationship='same',selected_criterion=selected,
                       selected_relationship='different',reply=f.reply,next_inference_note=None)
                fx.dot_propose(n,a)
                fx.dot_review(n,a)
                when = fx.now()
                rid = 'r3' if reused else 'r4'
                fx.c2.C2Review.receipt_at(f,'q4',rid,when)
                fx.c2.C2Review.envelope(f,rid,when)
                prefix = fx.raw(n)
                output = finish(n,a)
                self.assertEqual(output['status'],'CAPTURED_UNVERIFIED' if reused else 'MATCH')
                self.assertEqual(fx.raw(n)[:-1],prefix)
                end = n.history()[-1]
                self.assertEqual(end['declaration']['value'],None if reused else selected)
                self.assertEqual(end['response'],f.body)
                with closing(Notepad(f.root/'ledger.sqlite',readonly=True)) as m:
                    s = m.state()
                    self.assertEqual(s['active_criterion_identity']['revision'],2 if reused else 3)
                    self.assertEqual(s['criterion_provenance']['status'],UNRESOLVED if reused else 'REVIEW_QUALIFIED')
                    rec = auth.receipt(m.history(),m.event(ref))
                    self.assertEqual(auth.timing(rec)['status'],'UNVERIFIED' if reused else 'RECORDED')
                view = n.begin([dict(id='q5',role='user',content='Inspect current criterion')],
                               continue_criterion_ref=7 if reused else end['seq'])
                self.assertEqual(view['criterion_identity'],s['active_criterion_identity'])
                self.assertEqual(view['criterion_provenance'],s['criterion_provenance'])

    def test_only_bound_closures_compete_and_none_can_create_a_receipt(self):
        n,db = self.scratch()
        n.finish(1,'Wait.',_observed_reply_id='r')
        events = n.history()
        self.assertEqual(auth.observed_closures(events,'r'),
                         [dict(preparation_ref=2,request_id='q',reply_id='r',finish_ref=3)])
        self.assertEqual(auth.occurrence_claims(events,'r'),[])
        self.assertEqual(auth.receipt(events,events[1])['status'],'ABSENT')
        self.assertEqual(verified_ledger_receipts(db,{'q'}),set())
        for edits in ({'turn':True},{'turn':2},{'criterion_projection_ref':1},
                      {'evidence_binding':{'preparation_ref':True}},
                      {'evidence_binding':{'preparation_ref':1}},
                      {'observed_reply_id':None},{'observed_reply_id':' '},
                      {'response':False},{'seq':10},{'kind':'abort'}):
            bad = deepcopy(events)
            bad[-1].update(edits)
            self.assertEqual(auth.observed_closures(bad),[],edits)
        n.begin([dict(id='q2',role='user',content='Different request')])
        p = n.state()['pending_packet_ref']
        n.abort(2,auth.PARK)
        park = n.history()[-1]['seq']
        for rid in ('r','different'):
            with closing(Notepad(':memory:')) as copy:
                n.db.backup(copy.db)
                x = dict(park_ref=park,reply_id=rid,body_sha256=sha('Retrospective'),
                         request_id='q2',direct_parent='q2',room_id='A')
                start = copy.import_action_start(p,auth.RECOVERY,x)
                result = copy.import_action_result(start,'RETURNED',
                        dict(visible_text='Retrospective',pairing='HOST_PARENT_MATCH'))
                rec = auth.recovery(copy.history(),copy.event(p),copy.event(start),copy.event(result))
                self.assertEqual(rec['status'],'INVALID' if rid=='r' else 'QUALIFIED')

    def test_unmarked_closure_cannot_supply_identity_or_timing(self):
        n,db = self.scratch()
        when = fx.now()
        sid = n.import_action_start(2,NAME,dict(request_id='q',reply_id='wrong',body_sha256=sha('Wait.')))
        n.import_action_result(sid,'RETURNED',dict(message_id='wrong',body_sha256=sha('Wait.'),host_sent_at=when))
        n.finish(1,'Wait.')
        history = fx.raw(n)
        with closing(Notepad(db,readonly=True)) as m:
            for rid in ('actual','wrong'):
                path = db.parent/(rid+'.json')
                path.write_text(json.dumps(fx.msg('aeon',rid,'Wait.',None,stamp=when)))
                result = readback(m,NS(reply=path))
                self.assertEqual(result['status'],'NO_BOUND_RECORD' if rid=='actual' else 'CAPTURED_UNVERIFIED')
                self.assertNotIn('timestamp_status',result)
            self.assertEqual(result['receipt_failure'],auth.MISSING_IDENTITY)
            self.assertEqual(auth.timing(auth.receipt(m.history(),m.event(2)))['status'],'UNVERIFIED')
            self.assertEqual(fx.raw(m),history)
        self.assertEqual(verified_ledger_receipts(db,{'q'}),set())
        self.assertFalse(records(db)[0]['q'][0][-1])

    def test_unrelated_support_survives_a_competing_observation(self):
        ctx = controls.Clock()
        self.addCleanup(ctx.doCleanups)
        f = ctx.build()
        ctx.close(f,1,fx.now())
        for turn in (2,3):
            ctx.renewed(f,turn)
            self.send(f,turn,'reused',finish,turn==2)
        self.assertEqual(f.n.state()['criterion_provenance']['status'],'REVIEW_QUALIFIED')
        self.assertEqual(f.n.state()['active_criterion_identity']['revision'],2)


if __name__=='__main__':
    unittest.main()
