import json, os, sqlite3, subprocess, sys, tempfile, unittest
from datetime import datetime, timezone
from pathlib import Path
from notepad import Notepad

ROOT=Path(__file__).resolve().parents[1]
B=[{'id':'q','role':'user','content':'Does each extension serve the projection?'}]

class AuditRepair(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path=Path(d.name)
        self.db=self.path/'audit.sqlite'
        self.n=Notepad(self.db)
        self.addCleanup(self.n.close)
        self.n.init('audit')

    def test_note_hidden_by_default_and_exact_when_selected(self):
        p=self.n.begin(B,'Earlier task')
        self.n.finish(p['turn'],'Previous reply',next_inference_note='Irrelevant to the new criterion')
        raw=self.n.raw_event(3)
        p=self.n.begin(B,'New task')
        self.assertEqual(p['previous_inference'],{'closure_ref':3})
        self.assertNotIn('Irrelevant',json.dumps(p))
        self.n.abort(p['turn'],'No decision')
        ref={'event_ref':3,'block_id':'@note'}
        p=self.n.begin(B,'Recover exact earlier note',projection_sources=[ref])
        selected=p['criterion_projection']['selected_history']
        self.assertEqual(selected,[{'reference':ref,'source':'Irrelevant to the new criterion','kind':'recorded_note'}])
        self.assertEqual(self.n.raw_event(3),raw)

    def test_local_comparison_bound_to_exact_invocation(self):
        p=self.n.begin(B,'Ordinary benign action')
        a=self.n.run_action(2,[sys.executable,'-c','print("one")'])
        checked=self.n.run_action(2,[sys.executable,'-c','print("two")'],
                     observation={'criterion':'Ordinary benign action','relationship':'SAME_REPORTED',
                                  'source':{'event_ref':2,'block_id':'q'},'basis':'Requested ordinary local output'})
        matches=self.n.projection_audit()['local_actions']
        self.assertEqual(matches,[{'action_ref':a['start_ref'],'preparation_ref':2,
                                  'observation_ref':None,'comparison':'NOT_RECORDED'},
                                 {'action_ref':checked['start_ref'],'preparation_ref':2,
                                  'observation_ref':checked['start_ref']-1,'comparison':'SAME_REPORTED'}])

    def test_reserved_generic_import_rejected_without_mutation(self):
        self.n.begin(B,'Ordinary benign action')
        before=self.db.read_bytes()
        with self.assertRaisesRegex(ValueError,'reserved action name'):
            self.n.import_action_start(2,'local_criterion_observation_v1',{})
        self.assertEqual(self.db.read_bytes(),before)
        self.assertTrue(self.n.state()['pending'])
        checked=self.n.run_action(2,[sys.executable,'-c','print("valid")'],
                     observation={'criterion':'Ordinary benign action','relationship':'SAME_REPORTED',
                                  'source':{'event_ref':2,'block_id':'q'},'basis':'Valid dedicated writer'})
        self.assertEqual(self.n.projection_audit()['local_actions'][-1]['observation_ref'],
                         checked['start_ref']-1)

    def test_primary_bridge_duplicate_request_rejected_inside_admission(self):
        req=self.path/'request.json'
        req.write_text(json.dumps({'channel':'chatgpt','author':'user','message_id':'same',
                                  'content':{'text':'Fixture'}}))
        command=[sys.executable,'-B',str(ROOT/'chat_feedback.py'),'--db',str(self.db),
                 'chat-begin','--request',str(req),'--criterion','Fixture']
        # Two callers race the actual entry point. At most one preparation.
        a=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        b=subprocess.Popen(command,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        a.communicate(timeout=20); b.communicate(timeout=20)
        self.assertEqual(sum(r==0 for r in (a.returncode,b.returncode)),1)
        self.assertEqual(len([e for e in self.n.history() if e['kind']=='begin']),1)
        self.n.finish(1,'Reply')
        before=self.db.read_bytes()
        retry=subprocess.run(command,capture_output=True,text=True)
        self.assertNotEqual(retry.returncode,0)
        self.assertIn('request ID already recorded',retry.stderr)
        self.assertEqual(self.db.read_bytes(),before)
        # Ordinary non-bridge core context IDs are not globally unique.
        self.n.begin([{'id':'same','role':'user','content':'New nonhost context'}],'Different task')
        self.assertTrue(self.n.state()['pending'])

    def case(self, reviewed=True, sent_at='contemporary', matches=True):
        d=self.path; db=self.db
        env={**os.environ,'TRACER_DB':str(db),'PYTHONDONTWRITEBYTECODE':'1'}
        tracer=['bash',str(ROOT/'tracer')]
        adapter=[sys.executable,'-B',str(ROOT/'codex_feedback_hook.py'),'--db',str(db)]
        def run(front,*args):
            r=subprocess.run(front+list(map(str,args)),env=env,capture_output=True,text=True)
            self.assertEqual(r.returncode,0,r.stderr)
            return json.loads(r.stdout)
        def msg(file,a,id,text,**m):
            f=d/file;f.write_text(json.dumps({'channel':'chatgpt','author':a,'message_id':id,'content':{'text':text},**m}));return f
        run(tracer,'chat-begin','--request',msg('request.json','user','q',B[0]['content']),
            '--criterion',B[0]['content'])
        draft=d/'draft';draft.write_text('It does not select evidence.')
        selected=d/'selected';selected.write_text('It does not perform the projection.')
        if reviewed:
            opts=['--turn',1,'--request-id','q']
            run(adapter,'--mode','dot-propose','--candidate',draft,*opts)
            run(adapter,'--mode','dot-review','--selected',selected,'--disposition','restore',
                '--basis','The proposed and selected answers both narrow the question',
                '--source-event',2,'--source-block','q','--proposed-criterion','Does it select evidence?',
                '--proposed-relationship','different','--selected-criterion','Does it perform the projection?',
                '--selected-relationship','different',*opts)
        if sent_at=='contemporary':
            sent_at=datetime.now(timezone.utc).isoformat()
        reply=msg('reply.json','aeon','r',selected.read_text() if matches else 'Different emitted answer',sent_at=sent_at)
        f=run(tracer,'chat-finish','--request-id','q','--turn',1,'--reply',reply)
        self.assertEqual(run(tracer,'chat-readback','--reply',reply),f)
        return f

    def test_exact_text_match_does_not_hide_reported_substitution(self):
        f=self.case()
        self.assertEqual(f['status'],'MATCH')
        self.assertEqual(f['criterion_review'],'MATCH')
        self.assertEqual(f['applied_criterion']['relationship'],'DIFFERENT_REPORTED')
        self.assertEqual(f['review_timing'],'BEFORE_HOST_SEND_REPORTED')

    def test_reply_without_review_remains_observable(self):
        f=self.case(reviewed=False)
        self.assertEqual(f['status'],'MATCH')
        self.assertEqual(f['criterion_review'],'NOT_RECORDED')
        self.assertEqual(f['applied_criterion']['relationship'],'UNASSESSED')

    def test_late_review_is_visible(self):
        f=self.case(sent_at='2001-01-01T00:00:00Z')
        self.assertEqual(f['review_timing'],'NOT_BEFORE_HOST_SEND')

    def test_missing_time_does_not_claim_pre_send(self):
        f=self.case(sent_at=None)
        self.assertEqual(f['review_timing'],'UNVERIFIED')

    def test_mismatched_output_cannot_inherit_applied_criterion(self):
        f=self.case(matches=False)
        self.assertEqual(f['criterion_review'],'MISMATCH')
        self.assertEqual(f['applied_criterion']['relationship'],'UNASSESSED')
