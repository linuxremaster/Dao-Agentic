"""R1 discriminating protocol tests. Inputs and host timestamps are synthetic."""
from datetime import datetime, timezone
import copy
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS

from chat_feedback import Notepad, NAME, PROPOSAL, sha, finish, readback, dot_propose, dot_review, begin
from notepad import KEEP
import evidence_authority as authority
from capture_window import records, classify
from turn_collector import RECOVERY_ACTION, LOCAL_GATE_RESUME


class R1(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.n=Notepad(self.root/'ledger.sqlite');self.addCleanup(self.n.close)
        self.n.init('Determine the warranted release action from evidence, not receipts')
        self.p=self.n.begin([{'id':'q','role':'user','content':'Require authorization before release'}],'Authorization required',bridge_request_id='q')
        self.reply=self.root/'reply.json';self.body='Keep private while approval is missing'
        self.reply.write_text(json.dumps({'channel':'chatgpt','author':'aeon','message_id':'r','content':{'text':self.body},'sent_at':'2099-01-01T00:00:00Z'}))
        self.args=NS(reply=str(self.reply),turn=1,request_id='q',next_inference_note=None)

    def imported_review(self,status='RETURNED',change=None):
        ident=self.p['criterion_identity']
        x={'criterion_ref':2,'criterion_identity':ident,'proposed_reply':'Publish now','sha256':sha('Publish now')}
        y={'criterion_identity':ident,'selected_reply':self.body,'sha256':sha(self.body),
           'basis':'Current request calls for authorization','source':{'event_ref':2,'block_id':'q'},
           'changed_reply':True,'disposition':'revise','revised_criterion':'Written approval required',
           'comparison':{'proposed':{'criterion':'Publish now','relationship':'DIFFERENT_REPORTED'},
                         'selected':{'criterion':'Written approval required','relationship':'DIFFERENT_REPORTED'}}}
        if change:change(x,y)
        s=self.n.import_action_start(2,PROPOSAL,x)
        return self.n.import_action_result(s,status,y)

    def receipt(self,complete=False,request='q'):
        s=self.n.import_action_start(2,NAME,{'request_id':request,'reply_id':'r','body_sha256':sha(self.body)})
        if complete:self.n.import_action_result(s,'RETURNED',{'message_id':'r','body_sha256':sha(self.body),'host_sent_at':'2099-01-01T00:00:00+00:00'})
        return s

    def test_returned_positive_and_failed_review_preserves_body(self):
        self.imported_review()
        envelope=json.loads(self.reply.read_text())
        envelope['sent_at']=datetime.now(timezone.utc).isoformat()
        self.reply.write_text(json.dumps(envelope))
        r=finish(self.n,self.args)
        self.assertEqual(r['criterion_review'],'MATCH');self.assertEqual(self.n.state()['active_criterion_identity']['revision'],2)
        before=self.n.db.serialize();self.assertEqual(finish(self.n,self.args),r);self.assertEqual(before,self.n.db.serialize())
        self.assertEqual(r['semantic_support'],'NOT_EVALUATED')

    def test_raised_and_unknown_review_cannot_revise(self):
        original=self.n.db.serialize()
        for status in ('RAISED','UNKNOWN'):
            with self.subTest(status=status):
                self.n.db.deserialize(original)
                self.imported_review(status)
                r=finish(self.n,self.args)
                self.assertEqual(r['status'],'MATCH');self.assertEqual(r['criterion_review'],'INVALID')
                self.assertEqual(self.n.history()[-1]['response'],self.body)
                self.assertEqual(self.n.state()['active_criterion_identity']['revision'],1)
                self.n.begin([{'id':'next','role':'user','content':'Independent admissible work'}])

    def test_malformed_review_retained_capture_continues(self):
        s=self.n.import_action_start(2,PROPOSAL,{})
        self.n.import_action_result(s,'RAISED',{'type':'ValueError','message':'review failed'})
        raw=[self.n.raw_event(i) for i in range(1,5)]
        r=finish(self.n,self.args)
        self.assertEqual(r['criterion_review'],'INVALID');self.assertEqual(r['status'],'MATCH')
        self.assertEqual(raw,[self.n.raw_event(i) for i in range(1,5)])
        self.n.begin([{'id':'next','role':'user','content':'Continue'}])

    def test_type_identity_digest_source_rejections(self):
        original=self.n.db.serialize()
        changes=[lambda x,y:y['criterion_identity'].update(revision=True),
                 lambda x,y:x.update(criterion_ref=2.0),
                 lambda x,y:y.update(sha256='0'*64),
                 lambda x,y:y.update(source={'event_ref':1,'block_id':None}),
                 lambda x,y:y.update(changed_reply=1),
                 lambda x,y:y.update(disposition='invented')]
        for mutate in changes:
            self.n.db.deserialize(original)
            self.imported_review(change=mutate)
            r=finish(self.n,self.args)
            self.assertEqual(r['criterion_review'],'INVALID');self.assertEqual(r['status'],'MATCH')
            self.assertEqual(self.n.state()['active_criterion_identity']['revision'],1)

    def test_receipt_start_and_result_causal_cutoffs(self):
        original=self.n.db.serialize()
        for complete in (False,True):
            self.n.db.deserialize(original);self.receipt(complete)
            self.imported_review()
            r=finish(self.n,self.args)
            self.assertEqual(r['criterion_review'],'LATE');self.assertEqual(r['review_timing'],'NOT_BEFORE_HOST_SEND')
            self.assertEqual(self.n.state()['active_criterion_identity']['revision'],1)

    def test_failed_result_does_not_erase_correct_start_cutoff(self):
        s=self.receipt()
        self.n.import_action_result(s,'RAISED',{'error':'interrupted observation'})
        self.imported_review()
        r=finish(self.n,self.args)
        self.assertNotEqual(r['status'],'MATCH')
        v=authority.review(self.n.history(),self.n.event(2),self.body,'2099-01-01T00:00:00Z','r')
        self.assertEqual(v['status'],'LATE')
        self.assertEqual(self.n.state()['active_criterion_identity']['revision'],1)

    def test_wrong_occurrence_does_not_establish_review_cutoff(self):
        s=self.n.import_action_start(2,NAME,{'request_id':'q','reply_id':'unrelated','body_sha256':sha(self.body)})
        self.n.import_action_result(s,'RETURNED',{'message_id':'unrelated','body_sha256':sha(self.body)})
        self.imported_review()
        v=authority.review(self.n.history(),self.n.event(2),self.body,'2099-01-01T00:00:00Z','r')
        self.assertEqual(v['status'],'QUALIFIED')
        # The conflicting receipt still cannot authorize adoption/capture.
        finish(self.n,self.args)
        self.assertEqual(self.n.state()['active_criterion_identity']['revision'],1)

    def test_dedicated_writer_rejects_late_without_writing(self):
        f=self.root/'draft';f.write_text('Publish now')
        dot_propose(self.n,NS(turn=1,request_id='q',candidate=str(f)))
        self.receipt();selected=self.root/'selected';selected.write_text(self.body)
        before=self.n.db.serialize()
        with self.assertRaisesRegex(ValueError,'LATE'):
            dot_review(self.n,NS(turn=1,request_id='q',selected=str(selected),source_event=2,source_block='q',basis='Evidence',disposition='keep',revised_criterion=None,proposed_criterion=None,proposed_relationship=None,selected_criterion=None,selected_relationship=None))
        self.assertEqual(before,self.n.db.serialize())
        self.assertEqual(finish(self.n,self.args)['status'],'MATCH')

    def test_post_closure_review_stays_retrospective(self):
        first=finish(self.n,self.args);self.imported_review()
        r=readback(self.n,self.args)
        self.assertEqual(r['criterion_review'],'NOT_RECORDED');self.assertTrue(r['retrospective_review_refs'])
        self.assertEqual(first['finish_event'],r['finish_event']);self.assertEqual(self.n.state()['active_criterion_identity']['revision'],1)

    def test_wrong_request_receipt_is_not_authority(self):
        self.receipt(True,request='wrong');self.n.finish(1,self.body)
        r=readback(self.n,self.args)
        self.assertNotEqual(r['status'],'MATCH');self.assertEqual(r['receipt_status'],'INVALID')

    def test_unrelated_null_receipt_does_not_block_capture(self):
        self.n.import_action_start(2,NAME,None);self.n.abort(1,'Unrelated malformed receipt')
        self.n.begin([{'id':'q2','role':'user','content':'Next actual request'}],'Next criterion')
        self.args.turn=2;self.args.request_id='q2'
        r=finish(self.n,self.args)
        self.assertEqual(r['status'],'MATCH');self.assertEqual(r['request_id'],'q2')

    def test_unrelated_null_receipt_not_cutoff(self):
        self.n.import_action_start(2,NAME,None);self.n.abort(1,'Earlier unrelated')
        p=self.n.begin([{'id':'q2','role':'user','content':'Current'}],'New criterion')
        f=self.root/'draft';f.write_text(self.body)
        dot_propose(self.n,NS(turn=2,request_id='q2',candidate=str(f)))
        dot_review(self.n,NS(turn=2,request_id='q2',selected=str(f),source_event=self.n.state()['latest_preparation_ref'],source_block='q2',basis='Current evidence',disposition='keep',revised_criterion=None,proposed_criterion='New criterion',proposed_relationship='same',selected_criterion='New criterion',selected_relationship='same'))
        self.args.turn=2;self.args.request_id='q2'
        self.assertEqual(finish(self.n,self.args)['criterion_review'],'MATCH')

    def test_corrupt_history_no_semantic_write_and_host_body_returned(self):
        body=json.loads(self.n.raw_event(2));body['criterion_projection']['criterion']['event_ref']=1
        self.n.db.execute('UPDATE events SET body=? WHERE seq=2',(json.dumps(body),));before=self.n.db.serialize()
        r=finish(self.n,self.args)
        self.assertEqual(r['status'],'INVALID_LEDGER');self.assertEqual(r['host_evidence']['text'],self.body)
        self.assertEqual(before,self.n.db.serialize())
        with self.assertRaisesRegex(ValueError,'invalid criterion projection'):self.n.state()

    def test_legacy_installed_bad_revision_is_visible_without_rollback(self):
        self.imported_review('RAISED')
        # Reconstruct the r4 transition, not the new bridge's guarded transition.
        self.receipt(True)
        self.n.finish(1,self.body,'Written approval required',revise_criterion_ref=2)
        raw=[self.n.raw_event(i) for i in range(1,len(self.n.history())+1)]
        p=self.n.begin([{'id':'q2','role':'user','content':'Continue the current issue'}])
        self.assertEqual(p['criterion_identity']['revision'],2)
        self.assertEqual(p['criterion_provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')
        self.assertEqual(raw,[self.n.raw_event(i) for i in range(1,len(raw)+1)])
        f=self.root/'keep';f.write_text('Continue with the newly verified approval criterion')
        dot_propose(self.n,NS(turn=2,request_id='q2',candidate=str(f)))
        ref=self.n.state()['latest_preparation_ref']
        dot_review(self.n,NS(turn=2,request_id='q2',selected=str(f),source_event=ref,source_block='q2',basis='Current source supports retaining the criterion',disposition='keep',revised_criterion=None,proposed_criterion='Written approval required',proposed_relationship='same',selected_criterion='Written approval required',selected_relationship='same'))
        m=json.loads(self.reply.read_text());m['message_id']='r2';m['sent_at']=datetime.now(timezone.utc).isoformat();m['content']['text']=f.read_text();self.reply.write_text(json.dumps(m))
        finish(self.n,NS(reply=str(self.reply),turn=2,request_id='q2',next_inference_note=None))
        self.assertEqual(self.n.state()['criterion_provenance']['status'],'CURRENT_KEEP_REPORTED')

    def test_capture_only_and_continuation_record_distinct_modes(self):
        self.n.finish(1,self.body)
        req=self.root/'request';req.write_text(json.dumps({'channel':'chatgpt','author':'user','message_id':'q2','content':{'text':'Next'}}))
        base=self.n.db.serialize();modes=[]
        for mode in ('capture','continue'):
            self.n.db.deserialize(base)
            args=NS(request=str(req),recover=None,criterion=None,continue_criterion=2 if mode=='continue' else None,capture_only=mode=='capture',projection_source=[],correction_catalog=None,correction_key=None)
            p=begin(self.n,args);modes.append(p['criterion_selection']['mode'])
        self.assertEqual(modes,['CAPTURE_ONLY','EXPLICIT_CONTINUATION'])

    def test_wrong_criterion_keep_does_not_resolve_old_support(self):
        self.imported_review('RAISED');self.receipt(True)
        self.n.finish(1,self.body,'Written approval required',revise_criterion_ref=2)
        self.n.begin([{'id':'q2','role':'user','content':'Current evidence for the same issue'}])
        f=self.root/'keep';f.write_text(self.body)
        dot_propose(self.n,NS(turn=2,request_id='q2',candidate=str(f)))
        ref=self.n.state()['latest_preparation_ref']
        dot_review(self.n,NS(turn=2,request_id='q2',selected=str(f),source_event=ref,source_block='q2',basis='Current report',disposition='keep',revised_criterion=None,proposed_criterion='Wrong criterion',proposed_relationship='same',selected_criterion='Wrong criterion',selected_relationship='same'))
        m=json.loads(self.reply.read_text());m['message_id']='r2';self.reply.write_text(json.dumps(m))
        finish(self.n,NS(reply=str(self.reply),turn=2,request_id='q2',next_inference_note=None))
        self.assertEqual(self.n.state()['criterion_provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')

    def test_no_park_and_wrong_park_no_recovery_credit(self):
        s=self.n.import_action_start(2,RECOVERY_ACTION,{'request_id':'q','reply_id':'r','body_sha256':sha(self.body),'park_ref':3,'room_id':'room','direct_parent':'q'})
        self.n.import_action_result(s,'RETURNED',{'visible_text':self.body,'pairing':'HOST_PARENT_MATCH'})
        a,retro,owners,preps,_=records(self.root/'ledger.sqlite')
        self.assertFalse(retro['q'])
        self.assertNotEqual(classify({'request_id':'q','reply_id':'r','pairing':'HOST_LINK'},a['q'],retro['q'],owners,preps['q'],0)[0],'RETROSPECTIVE')

    def test_wrong_park_partial_conflict_and_missing_hold_rejected(self):
        original=self.n.db.serialize()
        for defect in ('wrong_park','wrong_reason','partial_body','partial_status','duplicate','missing_hold'):
            with self.subTest(defect=defect):
                self.n.db.deserialize(original)
                if defect=='partial_body':
                    self.n.import_action_start(2,NAME,{'request_id':'q','reply_id':'r','body_sha256':sha('Conflicting body')})
                if defect=='partial_status':
                    s=self.receipt();self.n.import_action_result(s,'RAISED',{})
                if defect!='missing_hold':self.n.abort(1,'Different abort' if defect=='wrong_reason' else authority.PARK)
                park=self.n.history()[-1]['seq']
                x={'request_id':'q','reply_id':'r','body_sha256':sha(self.body),'park_ref':park,
                   'room_id':'room','direct_parent':'q'}
                name=RECOVERY_ACTION
                if defect=='wrong_park':x['park_ref']=2
                if defect=='missing_hold':
                    name=LOCAL_GATE_RESUME
                    x={'request_id':'q','reply_id':'r','released_sha256':sha(self.body),
                       'draft_sha256':sha('Held draft'),'hold_ref':park}
                y={'visible_text':self.body,'pairing':'HOST_PARENT_MATCH'}
                if defect=='missing_hold':y.update(pairing='LOCAL_HOST_READBACK',review_source='Current review',review_received_at='2026-12-26T20:00:00Z')
                s=self.n.import_action_start(2,name,x);r=self.n.import_action_result(s,'RETURNED',y)
                if defect=='duplicate':self.n.import_action_start(2,name,x)
                events=self.n.history()
                self.assertEqual(authority.recovery(events,self.n.event(2),self.n.event(s),self.n.event(r))['status'],'INVALID')

    def test_legacy_unknown_is_not_invented_continuation(self):
        e=json.loads(self.n.raw_event(2));e.pop('criterion_selection')
        self.n.db.execute('UPDATE events SET body=? WHERE seq=2',(json.dumps(e),))
        self.assertEqual(self.n.packet(1)['criterion_selection']['mode'],'LEGACY_UNKNOWN')
        raw=self.n.raw_event(2)
        self.imported_review()
        r=finish(self.n,self.args)
        self.assertEqual(r['criterion_review'],'INVALID')
        self.assertEqual(self.n.raw_event(2),raw)

    def test_unrelated_malformed_receipt_does_not_break_consumers(self):
        self.n.import_action_start(2,NAME,None);self.n.abort(1,'Old malformed import')
        self.n.begin([{'id':'q2','role':'user','content':'Current'}],'Current criterion')
        self.args.turn=2;self.args.request_id='q2';finish(self.n,self.args)
        a,retro,owners,preps,_=records(self.root/'ledger.sqlite')
        self.assertEqual(len(a['q2']),1)
        from turn_collector import collect
        self.assertEqual(collect(self.n,'q2',visible=str(self.reply))['steps']['readback']['status'],'MATCH')

    def test_valid_recovery_and_partial_stages_count_once(self):
        base=self.n.db.serialize()
        for partial in ('none','start','result'):
            self.n.db.deserialize(base)
            if partial!='none':self.receipt(partial=='result')
            self.n.abort(1,authority.PARK);park=self.n.history()[-1]['seq']
            s=self.n.import_action_start(2,RECOVERY_ACTION,{'request_id':'q','reply_id':'r','body_sha256':sha(self.body),'park_ref':park,'room_id':'room','direct_parent':'q'})
            self.n.import_action_result(s,'RETURNED',{'visible_text':self.body,'pairing':'HOST_PARENT_MATCH'})
            snapshot=self.root/('observed-'+partial+'.sqlite')
            with sqlite3.connect(snapshot) as copied:self.n.db.backup(copied)
            a,retro,owners,preps,_=records(snapshot)
            self.assertEqual(len(retro['q']),1);self.assertFalse(a['q'])
            self.assertEqual(classify({'request_id':'q','reply_id':'r','pairing':'HOST_LINK'},a['q'],retro['q'],owners,preps['q'],0)[0],'RETROSPECTIVE')

    def test_unchanged_and_qualified_answer_need_no_revision(self):
        f=self.root/'unchanged';f.write_text(self.body)
        dot_propose(self.n,NS(turn=1,request_id='q',candidate=str(f)))
        dot_review(self.n,NS(turn=1,request_id='q',selected=str(f),source_event=2,source_block='q',basis='Qualified answer is justified; permission is still absent',disposition='keep',revised_criterion=None,proposed_criterion='Authorization required',proposed_relationship='same',selected_criterion='Authorization required',selected_relationship='same'))
        r=finish(self.n,self.args);self.assertEqual(r['criterion_review'],'MATCH')
        self.assertEqual(self.n.state()['active_criterion_identity']['revision'],1)
        before=self.n.db.serialize();self.n.packet(1);self.n.resume();self.assertEqual(before,self.n.db.serialize())


if __name__=='__main__':unittest.main()
