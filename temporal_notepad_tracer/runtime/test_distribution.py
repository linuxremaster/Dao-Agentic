from pathlib import Path
import json, os, sqlite3, subprocess, tempfile, unittest

ROOT=Path(__file__).resolve().parents[1]

class Distribution(unittest.TestCase):
    def test_capture_and_source_scoped_correction(self):
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory); db=d/'fixture.sqlite'
            env={**os.environ,'TRACER_DB':str(db),'PYTHONDONTWRITEBYTECODE':'1'}
            def call(*args, fail=False):
                p=subprocess.run(['bash',str(ROOT/'tracer'),*map(str,args)],capture_output=True,text=True,env=env)
                if fail:
                    self.assertNotEqual(p.returncode,0)
                    return p.stderr
                self.assertEqual(p.returncode,0,p.stderr)
                return json.loads(p.stdout) if p.stdout else None

            def fake(name,role,body):
                f=d/(name+'.json')
                f.write_text(json.dumps({'channel':'chatgpt','author':role,'message_id':name,'content':{'text':body}}))
                return f

            def chat(n,scope,prompt,response, *flags):
                a=call('chat-begin','--request',fake(f'turn-{n}','user',prompt),*scope,*flags)
                b=call('chat-finish','--request-id',f'turn-{n}','--turn',a['turn'],'--reply',
                       fake(f'reply-{n}','aeon',response))
                return a,b

            call('init','--purpose','Synthetic distribution audit')
            a,b=chat(1,['--capture-only'],'A plain unscoped turn','Plain reply')
            self.assertEqual(a['criterion_projection']['status'],'NO_DECLARED_CRITERION')
            a,b=chat(2,['--criterion','Share with private reviewers only'],'Can I share it?','Publish it everywhere')
            scope=a['criterion_identity']
            scope={k:scope[k] for k in ('id','revision','declaration_event_ref')}
            _,c=chat(3,['--continue-criterion',scope['declaration_event_ref']],'Private reviewers only; no public mirror.','Correction noted')
            with sqlite3.connect(db) as conn:
                prefix=conn.execute('SELECT seq,body FROM events ORDER BY seq').fetchall()
            env2=env.copy()
            # Witness comes from a separate producer, not the Tracer writer.
            command=(f'from pathlib import Path; from runtime.integrations.capture_baseline.baseline import simulate; '
                     f'simulate(Path({str(d/"witness")!r}), [("turn","turn-1"),("drop","gap"),("settle","gap"),'
                     f'("mode",False),("turn","off-marker"),("mode",True),("turn","turn-3")])')
            subprocess.run(['python3','-B','-c',command],cwd=ROOT,env=env2,check=True)
            observed=call('capture','report',d/'witness','--ledger',db)
            self.assertEqual(observed['turns'],{'gap':'gap','turn-1':'captured','turn-3':'captured'})
            catalog=d/'correction.json'
            card={'criterion':scope,
                  'mistake':{'finish_event':b['finish_event'],'role':'assistant','id':'reply-2','quote':'Publish it everywhere'},
                  'correction':{'finish_event':c['finish_event'],'role':'user','id':'turn-3','quote':'no public mirror'}}
            catalog.write_text(json.dumps({'schema':'pre-reply/v2','cards':{'scope':card}}))
            options=['--correction-catalog',catalog,'--correction-key','scope']
            request=fake('turn-4','user','Where should this go?')
            failure=call('chat-begin','--request',request,'--criterion','The public mirror is a separate decision',*options,fail=True)
            self.assertIn('revision',failure)
            failure=call('chat-begin','--request',request,'--criterion','A changed criterion',
                         '--revise-criterion-ref',scope['declaration_event_ref'],*options,fail=True)
            self.assertIn('revision',failure)
            with sqlite3.connect(db) as conn:
                self.assertEqual(prefix,conn.execute('SELECT seq,body FROM events ORDER BY seq').fetchall())
            selected,end=chat(4,['--continue-criterion',scope['declaration_event_ref']],
                              'Where should this go?','Private reviewers only.',*options)
            view=selected['criterion_projection']
            self.assertEqual(view['correction']['correction']['quote'],'no public mirror')
            self.assertEqual(view['criterion_identity']['id'],scope['id'])
            self.assertNotIn('epistemic_gate',selected)
            self.assertNotIn('formula',view)
            self.assertEqual(call('packet','--turn',4),selected)
            closure=call('event','--seq',end['finish_event'])
            self.assertEqual(closure['criterion_projection_ref'],view['history_through_event']+1)

    def test_review_needs_source_in_prepared_view(self):
        with tempfile.TemporaryDirectory() as directory:
            d=Path(directory); db=d/'fixture.sqlite'
            env={**os.environ,'TRACER_DB':str(db),'PYTHONDONTWRITEBYTECODE':'1'}
            def run(command,*args,fail=False):
                p=subprocess.run([*command,*map(str,args)],capture_output=True,text=True,env=env)
                if fail:
                    self.assertNotEqual(p.returncode,0)
                    return p.stderr
                self.assertEqual(p.returncode,0,p.stderr)
                return json.loads(p.stdout)
            tracer=['bash',str(ROOT/'tracer')]
            bridge=['python3','-B',str(ROOT/'codex_feedback_hook.py'),'--db',str(db)]
            run(tracer,'init','--purpose','Review fixture')
            def phase(file,author,id,body):
                file.write_text(json.dumps({'channel':'chatgpt','author':author,'message_id':id,'content':{'text':body}}))
                return file
            user=phase(d/'first.json','user','first','Old request')
            run(tracer,'chat-begin','--request',user,'--criterion','Old question')
            run(tracer,'chat-finish','--request-id','first','--turn',1,'--reply',
                phase(d/'old-reply.json','aeon','old-reply','Old result'))
            request=phase(d/'request.json','user','new','Compare the actual criterion')
            p=run(tracer,'chat-begin','--request',request,'--criterion','Current question')
            ref=p['criterion_projection']['criterion']['event_ref']
            draft=d/'draft';draft.write_text('Nearby question')
            selected=d/'selected';selected.write_text('Actual question')
            def check(*args,fail=False):
                return run(bridge,*args,'--request-id','new','--turn',2,fail=fail)
            check('--mode','dot-propose','--candidate',draft)
            params=['--mode','dot-review','--selected',selected,'--disposition','restore','--basis','Changed the scope of the answer']
            self.assertIn('not part',check(*params,'--source-event',2,'--source-block','first',fail=True))
            ok=check(*params,'--source-event',ref,'--source-block','new')
            self.assertTrue(ok['changed_reply'])
            f=run(tracer,'chat-finish','--request-id','new','--turn',2,'--reply',
                  phase(d/'reply.json','aeon','reply','Actual question'))
            self.assertEqual(f['criterion_review'],'MATCH')
