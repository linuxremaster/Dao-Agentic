"""Counterexamples from independent c1 review, with preserved positive controls."""
from datetime import datetime, timezone
import json
import sqlite3
import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
import test_r1_authority as fixture
from chat_feedback import finish, readback, NAME, sha
import evidence_authority as authority
from turn_collector import collect, RECOVERY_ACTION, LOCAL_GATE_RESUME
from capture_window import records

ROOT=Path(__file__).resolve().parent
EARLY='2001-01-01T00:00:00+00:00'
LATE='2099-01-01T00:00:00+00:00'


class Corrections(unittest.TestCase):
    setUp=fixture.R1.setUp
    imported_review=fixture.R1.imported_review
    receipt=fixture.R1.receipt

    def returned_receipt(self,host=None):
        s=self.receipt()
        result={'message_id':'r','body_sha256':sha(self.body)}
        if host is not None:result['host_sent_at']=host
        self.n.import_action_result(s,'RETURNED',result)

    def test_timing_resolved_before_adoption(self):
        base=self.n.db.serialize()
        for stored,supplied,revision,status,timing in [
                ('fresh','now',2,'MATCH','BEFORE_HOST_SEND_REPORTED'),
                ('fresh',LATE,1,'MATCH','UNVERIFIED'),
                ('now','now',2,'MATCH','BEFORE_HOST_SEND_REPORTED'),
                (LATE,LATE,1,'MATCH','UNVERIFIED'),
                (EARLY,LATE,1,'CAPTURED_UNVERIFIED','CONFLICT'),
                (None,LATE,1,'MATCH','UNVERIFIED'),
                ('now',None,2,'MATCH','BEFORE_HOST_SEND_REPORTED'),
                (LATE,None,1,'MATCH','UNVERIFIED'),
                (EARLY,EARLY,1,'MATCH','NOT_BEFORE_HOST_SEND')]:
            with self.subTest(stored=stored,supplied=supplied):
                self.n.db.deserialize(base);self.imported_review()
                instant=datetime.now(timezone.utc).isoformat()
                if stored=='now':stored=instant
                if supplied=='now':supplied=instant
                if stored!='fresh':self.returned_receipt(stored)
                envelope=json.loads(self.reply.read_text());envelope.pop('sent_at',None)
                if supplied is not None:envelope['sent_at']=supplied
                self.reply.write_text(json.dumps(envelope))
                prior=[self.n.raw_event(i+1) for i in range(len(self.n.history()))]
                out=finish(self.n,self.args)
                self.assertEqual(out['status'],status);self.assertEqual(out['review_timing'],timing)
                self.assertEqual(self.n.state()['active_criterion_identity']['revision'],revision)
                self.assertEqual(self.n.history()[-1]['response'],self.body)
                self.assertEqual(prior,[self.n.raw_event(i+1) for i in range(len(prior))])

    def test_reused_reply_never_returns_success_for_previous_request(self):
        first=finish(self.n,self.args)
        self.n.begin([{'id':'q2','role':'user','content':'Next request'}],'Current criterion')
        self.args.turn=2;self.args.request_id='q2'
        out=finish(self.n,self.args)
        self.assertNotEqual(out['status'],'MATCH');self.assertEqual(out['request_id'],'q2')
        self.assertNotEqual(out['finish_event'],first['finish_event'])
        self.assertEqual(self.n.history()[-1]['response'],self.body)
        self.assertEqual(collect(self.n,'q2')['steps']['readback']['status'],'RECEIPT_UNVERIFIED')

    def test_malformed_recovery_does_not_claim_unrelated_occurrence(self):
        self.n.abort(1,authority.PARK);park=self.n.history()[-1]['seq']
        s=self.n.import_action_start(2,RECOVERY_ACTION,{'request_id':'q','reply_id':'r',
                    'body_sha256':sha(self.body),'park_ref':park}) # Missing actual parent/room binding.
        self.n.import_action_result(s,'RETURNED',{'visible_text':self.body,'pairing':'HOST_PARENT_MATCH'})
        self.n.begin([{'id':'q2','role':'user','content':'New request'}],'Current criterion')
        self.args.turn=2;self.args.request_id='q2'
        out=finish(self.n,self.args)
        self.assertEqual(out['status'],'MATCH');self.assertEqual(out['request_id'],'q2')

    def test_history_uses_same_revision_predicate(self):
        base=self.n.db.serialize()
        for defect in ('none','different_revision','same_relationship'):
            self.n.db.deserialize(base)
            def change(x,y):
                if defect=='different_revision':y['revised_criterion']='Other criterion'
                if defect=='same_relationship':y['comparison']['selected']['relationship']='SAME_REPORTED'
            self.imported_review(change=change);self.returned_receipt(datetime.now(timezone.utc).isoformat())
            self.n.finish(1,self.body,'Written approval required',revise_criterion_ref=2)
            expected='REVIEW_QUALIFIED' if defect=='none' else 'REVIEW_PROVENANCE_UNRESOLVED'
            self.assertEqual(self.n.state()['criterion_provenance']['status'],expected)
            p=self.n.begin([{'id':'q2','role':'user','content':'Continue'}],continue_criterion_ref=self.n.history()[-1]['seq'])
            self.assertEqual(p['criterion_projection']['criterion_provenance']['status'],expected)
            self.assertEqual(p['criterion_identity']['revision'],2)

    def test_original_collector_pair_and_duplicates(self):
        self.imported_review();finish(self.n,self.args);self.imported_review('RAISED')
        report=collect(self.n,'q')
        self.assertEqual(report['steps']['proposal']['event_refs'],[3])
        self.assertEqual(report['steps']['review']['event_refs'],[4])
        self.assertEqual(report['steps']['review']['retrospective_refs'],[8,9])
        self.n.begin([{'id':'q2','role':'user','content':'Next'}],'New criterion')
        ref=self.n.state()['latest_preparation_ref']
        for _ in range(2):self.n.import_action_start(ref,NAME,{'request_id':'q2','reply_id':'r2','body_sha256':sha(self.body)})
        self.args.turn=2;self.args.request_id='q2'
        envelope=json.loads(self.reply.read_text());envelope['message_id']='r2';self.reply.write_text(json.dumps(envelope))
        finish(self.n,self.args)
        self.assertEqual(collect(self.n,'q2')['steps']['readback']['status'],'AMBIGUOUS')

    def test_recovery_time_conflict_and_release_order(self):
        base=self.n.db.serialize()
        for conflict in (False,True):
            self.n.db.deserialize(base);self.returned_receipt(EARLY)
            self.n.abort(1,authority.PARK);park=self.n.history()[-1]['seq']
            s=self.n.import_action_start(2,RECOVERY_ACTION,{'request_id':'q','reply_id':'r','body_sha256':sha(self.body),
                 'park_ref':park,'room_id':'room','direct_parent':'q'})
            r=self.n.import_action_result(s,'RETURNED',{'visible_text':self.body,'host_sent_at':LATE if conflict else EARLY,'pairing':'HOST_PARENT_MATCH'})
            self.assertEqual(authority.recovery(self.n.history(),self.n.event(2),self.n.event(s),self.n.event(r))['status'],
                             'INVALID' if conflict else 'QUALIFIED')
        for review in (EARLY,LATE):
            self.n.db.deserialize(base);self.n.abort(1,authority.HOLD)
            hold=self.n.history()[-1]['seq']
            s=self.n.import_action_start(2,LOCAL_GATE_RESUME,{'request_id':'q','reply_id':'r','released_sha256':sha(self.body),
                    'draft_sha256':sha('Original held draft'),'hold_ref':hold})
            r=self.n.import_action_result(s,'RETURNED',{'visible_text':self.body,'pairing':'LOCAL_HOST_READBACK',
                    'review_source':'Actual review','published_at':'2050-01-01T00:00:00+00:00','review_received_at':review})
            self.assertEqual(authority.recovery(self.n.history(),self.n.event(2),self.n.event(s),self.n.event(r))['status'],
                             'QUALIFIED' if review==EARLY else 'INVALID')

    def test_portable_interface_cannot_adopt(self):
        self.imported_review()
        note=self.root/'note';note.write_text('Exact note\n')
        script=ROOT/'runtime/integrations/chat_feedback/chat_feedback.py'
        run=subprocess.run([sys.executable,'-B',str(script),'--tracer-dir',str(ROOT/'runtime'),'--db',str(self.root/'ledger.sqlite'),
                            'chat-finish','--turn','1','--request-id','q','--reply',str(self.reply),'--next-inference-note',str(note)],capture_output=True,text=True)
        self.assertEqual(run.returncode,0,run.stderr)
        self.assertEqual(json.loads(run.stdout)['status'],'MATCH')
        self.assertEqual(self.n.state()['active_criterion_identity']['revision'],1)
        self.assertEqual(self.n.history()[-1]['next_inference_note'],'Exact note\n')

    def test_late_receipt_is_not_witness_capture_and_unrelated_isolated(self):
        from runtime.integrations.capture_baseline.baseline import verified_ledger_receipts
        self.n.finish(1,self.body);self.returned_receipt(LATE)
        uncertain=set()
        self.assertFalse(verified_ledger_receipts(self.root/'ledger.sqlite',{'q'},uncertain=uncertain))
        self.assertEqual(uncertain,{'q'})
        self.n.begin([]);ref=self.n.state()['latest_preparation_ref']
        self.n.import_action_start(ref,NAME,{});self.n.abort(2,'Unrelated empty context')
        self.n.begin([{'id':'q3','role':'user','content':'Independent current request'}],'New criterion')
        envelope=json.loads(self.reply.read_text());envelope['message_id']='r3';self.reply.write_text(json.dumps(envelope))
        self.args.turn=3;self.args.request_id='q3';finish(self.n,self.args)
        self.assertEqual(verified_ledger_receipts(self.root/'ledger.sqlite',{'q3'}),{'q3'})
        active,_,_,_,_=records(self.root/'ledger.sqlite');self.assertTrue(active['q3'][0][-1])


if __name__=='__main__':unittest.main()
