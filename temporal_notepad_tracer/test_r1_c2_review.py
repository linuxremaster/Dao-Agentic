"""Three c2 re-review routes, including legacy conflict records and clean recovery."""
import json
import unittest
from types import SimpleNamespace as NS
import test_r1_authority as fixture
from chat_feedback import finish,readback,dot_propose,dot_review,NAME,sha
import evidence_authority as au
from capture_window import records,classify
from runtime.integrations.capture_baseline.baseline import verified_ledger_receipts

EARLY='2001-01-01T00:00:00+00:00'
LATE='2099-01-01T00:00:00+00:00'


class C2Review(unittest.TestCase):
    setUp=fixture.R1.setUp
    imported_review=fixture.R1.imported_review
    receipt=fixture.R1.receipt

    def envelope(self,reply_id,when):
        self.reply.write_text(json.dumps({'channel':'chatgpt','author':'aeon','message_id':reply_id,
             'content':{'text':self.body},'sent_at':when}))

    def receipt_at(self,request,reply_id,when):
        ref=self.n.state()['latest_preparation_ref']
        s=self.n.import_action_start(ref,NAME,{'request_id':request,'reply_id':reply_id,'body_sha256':sha(self.body)})
        self.n.import_action_result(s,'RETURNED',{'message_id':reply_id,'body_sha256':sha(self.body),'host_sent_at':when})

    def keep(self,request):
        ref=self.n.state()['latest_preparation_ref'];turn=self.n.state()['turn']
        f=self.root/'draft';f.write_text(self.body)
        dot_propose(self.n,NS(turn=turn,request_id=request,candidate=f))
        dot_review(self.n,NS(turn=turn,request_id=request,selected=f,source_event=ref,source_block=request,
             basis='Current independently selected source',disposition='keep',revised_criterion=None,
             proposed_criterion='Written approval required',proposed_relationship='same',
             selected_criterion='Written approval required',selected_relationship='same'))

    def old_invalid_revision(self):
        self.imported_review('RAISED');self.receipt(True)
        self.n.finish(1,self.body,'Written approval required',revise_criterion_ref=2)
        self.n.begin([{'id':'q2','role':'user','content':'Continue from current evidence'}],continue_criterion_ref=7)

    def test_recorded_conflict_survives_both_clock_directions(self):
        base=self.n.db.serialize()
        for stored,supplied in [(EARLY,LATE),(LATE,EARLY)]:
            with self.subTest(stored=stored):
                self.n.db.deserialize(base);self.old_invalid_revision();self.keep('q2')
                self.receipt_at('q2','r2',stored);self.envelope('r2',supplied)
                args=NS(reply=self.reply,turn=2,request_id='q2',next_inference_note=None)
                first=finish(self.n,args);self.assertEqual(first['review_timing'],'CONFLICT')
                raw=[self.n.raw_event(e['seq']) for e in self.n.history()]
                self.envelope('r2',stored)
                later=readback(self.n,args)
                self.assertEqual(later['body_match'],'MATCH');self.assertEqual(later['review_timing'],'CONFLICT')
                self.assertTrue(later['timestamp_evidence']['recorded_conflicts'])
                self.assertEqual(self.n.state()['criterion_provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')
                p=self.n.begin([{'id':'q3','role':'user','content':'New evidence can resolve current use'}],continue_criterion_ref=7)
                self.assertEqual(p['criterion_projection']['criterion_provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')
                self.assertEqual(raw,[self.n.raw_event(i+1) for i in range(len(raw))])
                self.keep('q3');self.envelope('r3',LATE)
                finish(self.n,NS(reply=self.reply,turn=3,request_id='q3',next_inference_note=None))
                self.assertEqual(self.n.state()['criterion_provenance']['status'],'CURRENT_KEEP_REPORTED')
                # A source-supported independent new report does not rewrite the disputed occurrence.
                self.assertEqual(raw,[self.n.raw_event(i+1) for i in range(len(raw))])
                self.n.begin([{'id':'q4','role':'user','content':'Require physical approval now'}],continue_criterion_ref=7)
                ref=self.n.state()['latest_preparation_ref'];f=self.root/'new-draft';f.write_text(self.body)
                dot_propose(self.n,NS(turn=4,request_id='q4',candidate=f))
                dot_review(self.n,NS(turn=4,request_id='q4',selected=f,source_event=ref,source_block='q4',
                       basis='New current requirement',disposition='revise',revised_criterion='Physical approval required',
                       proposed_criterion='Written approval required',proposed_relationship='same',
                       selected_criterion='Physical approval required',selected_relationship='different'))
                self.envelope('r4',LATE)
                finish(self.n,NS(reply=self.reply,turn=4,request_id='q4',next_inference_note=None))
                self.assertEqual(self.n.state()['active_criterion_identity']['revision'],3)
                self.n.begin([{'id':'q5','role':'user','content':'Release criterion'}],None)
                self.assertEqual(self.n.state()['criterion_provenance']['status'],'NO_DECLARED_CRITERION')

    def test_existing_c2_conflict_record_needs_no_migration(self):
        self.old_invalid_revision();self.keep('q2');self.receipt_at('q2','r2',LATE)
        result=self.n.history()[-1]['seq']
        # Exact c2 writer form, committed through core with no new c3 fields.
        self.n.finish(2,self.body,decisions=[{'decision':au.TIME_CONFLICT,
              'rationale':json.dumps({'stored':LATE,'supplied':EARLY},sort_keys=True),
              'evidence':[{'event_ref':result,'block_id':None}],'status':'INSUFFICIENT_EVIDENCE'}])
        raw=[self.n.raw_event(e['seq']) for e in self.n.history()]
        self.assertEqual(self.n.state()['criterion_provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')
        self.envelope('r2',LATE)
        self.assertEqual(readback(self.n,NS(reply=self.reply))['review_timing'],'CONFLICT')
        self.assertEqual(raw,[self.n.raw_event(i+1) for i in range(len(raw))])

    def test_unreadable_bound_dispute_cannot_restore_timeliness(self):
        self.old_invalid_revision();self.keep('q2');self.receipt_at('q2','r2',LATE)
        result=self.n.history()[-1]['seq']
        self.n.finish(2,self.body,decisions=[{'decision':au.TIME_CONFLICT,'rationale':'Missing second observation',
                    'evidence':[{'event_ref':result,'block_id':None}],'status':'INSUFFICIENT_EVIDENCE'}])
        self.envelope('r2',LATE)
        out=readback(self.n,NS(reply=self.reply))
        self.assertEqual(out['review_timing'],'CONFLICT')
        self.assertEqual(out['timestamp_evidence']['recorded_conflicts'][0]['status'],'UNVERIFIED')
        self.assertEqual(self.n.state()['criterion_provenance']['status'],'REVIEW_PROVENANCE_UNRESOLVED')

    def test_window_cannot_restore_disputed_clock_credit(self):
        from datetime import datetime,timezone
        self.old_invalid_revision()
        before=datetime.now(timezone.utc).isoformat();self.keep('q2')
        after=datetime.now(timezone.utc).isoformat()
        self.receipt_at('q2','r2',after);self.envelope('r2',before)
        finish(self.n,NS(reply=self.reply,turn=2,request_id='q2',next_inference_note=None))
        active,retro,owners,preps,_=records(self.root/'ledger.sqlite')
        result=classify({'request_id':'q2','reply_id':'r2','pairing':'HOST_LINK',
                       'request_at':EARLY,'reply_at':after},active['q2'],retro['q2'],owners,preps['q2'],600)
        self.assertEqual(result[0],'MATCH_TIMING_UNKNOWN')
        self.assertTrue(active['q2'][0][-1]) # Body/occurrence capture remains independently supported.

    def test_recovery_credit_always_has_structural_claim(self):
        base=self.n.db.serialize()
        for extra in (False,True):
            for status in ('RETURNED','RAISED'):
                with self.subTest(extra=extra,status=status):
                    self.n.db.deserialize(base);self.n.abort(1,au.PARK)
                    x={'request_id':'q','reply_id':'r','body_sha256':sha(self.body),'park_ref':3,
                       'room_id':'room','direct_parent':'q'}
                    if extra:x['detail']='additional metadata'
                    s=self.n.import_action_start(2,au.RECOVERY,x)
                    r=self.n.import_action_result(s,status,{'visible_text':self.body,'pairing':'HOST_PARENT_MATCH'})
                    claims=au.occurrence_claims(self.n.history(),'r')
                    self.assertEqual([c['start']['seq'] for c in claims],[s])
                    self.assertEqual(au.recovery(self.n.history(),self.n.event(2),self.n.event(s),self.n.event(r))['status'],
                                     'QUALIFIED' if status=='RETURNED' else 'INVALID')
                    self.n.begin([{'id':'q2','role':'user','content':'Independent request'}],'Another criterion')
                    self.envelope('r',LATE)
                    out=finish(self.n,NS(reply=self.reply,turn=2,request_id='q2',next_inference_note=None))
                    self.assertNotEqual(out['status'],'MATCH')
                    self.assertEqual({c['request_id'] for c in au.occurrence_claims(self.n.history(),'r')},{'q','q2'})

    def test_readback_and_window_use_bound_starts_only(self):
        base=self.n.db.serialize()
        for defect in ('absent','missing_digest','wrong_request','bound'):
            with self.subTest(defect=defect):
                self.n.db.deserialize(base)
                if defect!='absent':
                    x={'request_id':'wrong' if defect=='wrong_request' else 'q','reply_id':'r'}
                    if defect!='missing_digest':x['body_sha256']=sha(self.body)
                    self.n.import_action_start(2,NAME,x)
                self.n.abort(1,'Abandoned preparation')
                self.n.begin([{'id':'q2','role':'user','content':'Actual current request'}],'Current criterion')
                self.envelope('r',LATE);args=NS(reply=self.reply,turn=2,request_id='q2',next_inference_note=None)
                out=finish(self.n,args);standalone=readback(self.n,NS(reply=self.reply))
                # Readers use independent SQLite connections, so snapshot the in-memory fixture.
                import sqlite3
                path=self.root/(defect+'.sqlite')
                with sqlite3.connect(path) as copied:self.n.db.backup(copied)
                active,retro,owners,preps,_=records(path)
                window=classify({'request_id':'q2','reply_id':'r','pairing':'HOST_LINK',
                      'request_at':EARLY,'reply_at':LATE},active['q2'],retro['q2'],owners,preps['q2'],0)[0]
                saved=verified_ledger_receipts(path,{'q2'})
                if defect=='bound':
                    self.assertNotEqual(out['status'],'MATCH');self.assertEqual(standalone['status'],'AMBIGUOUS')
                    self.assertEqual(window,'UNKNOWN');self.assertFalse(saved)
                else:
                    self.assertEqual(out['status'],standalone['status']);self.assertEqual(out['status'],'MATCH')
                    self.assertIn(window,('TURN_WINDOW_MATCH','MATCH_TIMING_UNKNOWN'));self.assertEqual(saved,{'q2'})


if __name__=='__main__':unittest.main()
