import hashlib, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from token_accounting import Meter, count_ledger, provider_usage, summarize, read_host, external_inventory, DEFAULT_ENCODING, output_measurement, compact
from chat_feedback import Notepad

ROOT=Path(__file__).resolve().parent
class TokenAccounting(unittest.TestCase):
    def test_ledger_source_partition_and_nonmutation(self):
        with tempfile.TemporaryDirectory() as d:
            db=Path(d)/'ledger.sqlite'
            n=Notepad(db);n.init('Fixture')
            n.begin([{'id':'q1','role':'user','content':'Hello world'},{'id':'source','role':'source','content':'Evidence'}], 'Compare')
            start=n.import_action_start(2,'fixture',{'input':'abc'})
            n.import_action_result(start,'RETURNED',{'result':'def'})
            n.finish(1,'Answer')
            n.begin([{'id':'q2','role':'user','content':'Pending'}], 'Compare')
            n.close()
            before=db.read_bytes()
            meter=Meter('fixture',counter=list)
            r=count_ledger(db,meter,mode_labels={'q1':'Instant','q2':'Max'})
            self.assertEqual(db.read_bytes(),before)
            self.assertEqual(r['source_totals']['request']['tokens'],18)
            self.assertEqual(r['source_totals']['reply']['tokens'],6)
            self.assertEqual(r['source_totals']['context_source']['tokens'],8)
            self.assertEqual(r['source_totals']['action_arguments_json']['records'],1)
            self.assertEqual(r['source_totals']['action_result_json']['records'],1)
            self.assertEqual(r['source_totals']['projected_view_json']['records'],2)
            self.assertEqual(r['by_mode']['Instant']['finished'],1)
            self.assertEqual(r['by_mode']['Max']['finished'],0)
            self.assertIsNone(r['by_mode']['Max']['reply']['tokens'])
            self.assertIsNone(r['provider_token_total'])
            self.assertEqual(r['turns'][1]['closure'],'PENDING')

    def test_unavailable_and_partial_count(self):
        m=Meter('no-such-encoding')
        t=m.count('é')
        self.assertIsNone(t['tokens']);self.assertEqual(t['bytes'],2)
        s=summarize([t,Meter('fixture',counter=list).count('x')])
        self.assertIsNone(s['tokens']);self.assertEqual(s['known_tokens'],1)
        self.assertEqual(s['counted_records'],1)

    def test_provider_report_validation(self):
        self.assertEqual(provider_usage(None)['status'],'NOT_REPORTED')
        self.assertEqual(provider_usage({'input_tokens':2,'output_tokens':5,'reasoning_tokens':3,'total_tokens':7})['status'],'ADAPTER_REPORTED')
        for value in ({'input_tokens':True},{'input_tokens':-1},{'input_tokens':1,'output_tokens':2,'total_tokens':4},{'output_tokens':2,'reasoning_tokens':3}):
            self.assertEqual(provider_usage(value)['status'],'INVALID_REPORT')

    def test_partial_provider_lower_bounds(self):
        for value in ({'input_tokens':10,'total_tokens':1},{'output_tokens':7,'total_tokens':3},
                      {'reasoning_tokens':8,'total_tokens':4},{'cached_input_tokens':5,'total_tokens':3},
                      {'input_tokens':10,'reasoning_tokens':5,'total_tokens':14},
                      {'cached_input_tokens':8,'reasoning_tokens':3,'total_tokens':10}):
            self.assertEqual(provider_usage(value)['status'],'INVALID_REPORT')
        for value in ({'input_tokens':10,'total_tokens':12},{'output_tokens':7},
                      {'cached_input_tokens':8,'reasoning_tokens':3,'total_tokens':11}):
            self.assertEqual(provider_usage(value),{'status':'ADAPTER_REPORTED',**value})

    def test_old_invalid_usage_excluded_without_rewriting_evidence(self):
        import sqlite3
        from token_accounting import store_host_receipt, host_receipt
        with tempfile.TemporaryDirectory() as d:
            space=Path(d);db=space/'visible.sqlite';sqlite3.connect(db).close()
            receipt=host_receipt(Meter('fixture',counter=list),'q','i','prompt','reply',state='RETURNED')
            receipt['provider_usage']={'status':'ADAPTER_REPORTED','input_tokens':10,'total_tokens':1}
            store_host_receipt(db,receipt);before=db.read_bytes()
            report=read_host(space);r=report['invocations'][0]
            self.assertEqual(r['recorded_provider_usage'],receipt['provider_usage'])
            self.assertEqual(r['provider_usage'],{'status':'INVALID_REPORT'})
            self.assertEqual(report['by_mode_and_encoding'][0]['provider_usage'],{})
            self.assertEqual(report['by_mode_and_encoding'][0]['provider_status'],{'INVALID_REPORT':1})
            self.assertEqual(db.read_bytes(),before)

    def test_historical_and_duplicate_receipts_have_no_provider_credit(self):
        import sqlite3
        from token_accounting import host_receipt, store_host_receipt
        with tempfile.TemporaryDirectory() as d:
            space = Path(d)
            db = space/'visible.sqlite'
            db.touch()
            old = host_receipt(Meter('fixture',counter=list),'q','i','prompt','reply',state='RETURNED')
            for k in ('protocol','backend_state','preparation_ref'):
                old.pop(k)
            old['provider_usage'] = {'status':'ADAPTER_REPORTED','input_tokens':4}
            store_host_receipt(db,old)
            with sqlite3.connect(db) as con:
                duplicate = json.dumps(dict(old,invocation_id='j',request_id='r')).replace(
                    '"input_tokens": 4','"input_tokens": 4, "input_tokens": 99')
                con.execute('INSERT INTO token_observation VALUES (?,?,?)',('j','r',duplicate))
            before = db.read_bytes()
            report = read_host(space)
            self.assertEqual(report['rejected_observations'],1)
            rec, = report['invocations']
            self.assertEqual(rec['recorded_provider_usage'],old['provider_usage'])
            self.assertEqual(rec['provider_usage']['status'],'LEGACY_UNVERIFIED')
            self.assertNotIn('protocol',rec)
            self.assertEqual(report['by_mode_and_encoding'][0]['provider_usage'],{})
            self.assertEqual(db.read_bytes(),before)

    def test_raw_partial_output_and_unknown_invalid_utf8(self):
        meter=Meter('fixture',counter=list)
        a=output_measurement(meter,b'partial output!','FAILED')
        self.assertEqual((a['bytes'],a['tokens'],a['complete']),(15,15,False))
        self.assertEqual(a['sha256'],hashlib.sha256(b'partial output!').hexdigest())
        b=output_measurement(meter,b'abc\xe2\x82','FAILED')
        self.assertEqual(b['bytes'],5)
        self.assertIsNone(b['characters']);self.assertIsNone(b['tokens'])
        self.assertEqual(b['sha256'],hashlib.sha256(b'abc\xe2\x82').hexdigest())
        self.assertIsNone(summarize([a,b])['tokens'])
        self.assertIsNone(summarize([a,b])['characters'])

    def test_actual_timeout_partial_output_and_single_input_measurement(self):
        import local_chat_host as host
        from unittest.mock import patch
        from contextlib import redirect_stdout
        import io
        with tempfile.TemporaryDirectory() as d:
            space=Path(d)/'host';host.initialize(space)
            calls=[]
            class CountingMeter(Meter):
                def __init__(self,encoding):super().__init__(encoding,counter=list)
                def count(self,text):
                    r=super().count(text);calls.append(r['sha256']);return r
            original=subprocess.run
            def shortened(*args,**kwargs):
                if kwargs.get('timeout')==60:kwargs['timeout']=0.4
                return original(*args,**kwargs)
            argv=['local_chat_host.py','--workspace',str(space),'send','--id','timeout','--text','fixture',
                  '--backend',sys.executable,'-c','import sys,time; sys.stdin.read(); print("partial output!",end="",flush=True); time.sleep(3)']
            with patch.object(host,'Meter',CountingMeter),patch.object(host.subprocess,'run',shortened),patch.object(sys,'argv',argv),redirect_stdout(io.StringIO()):
                host.main()
            report=read_host(space);rec=report['invocations'][0]
            self.assertEqual(rec['state'],'FAILED')
            self.assertEqual(rec['backend_output']['bytes'],15)
            import sqlite3
            with sqlite3.connect(space/'witness/host.db') as witness:
                self.assertEqual(witness.execute('SELECT stdout,invocation_id FROM backend_output').fetchone(),
                                 (b'partial output!',rec['invocation_id']))
            self.assertFalse(rec['backend_output']['complete'])
            self.assertEqual(calls.count(rec['backend_input']['sha256']),1)
            self.assertEqual(calls.count(rec['backend_output']['sha256']),1)
            group=report['by_mode_and_encoding'][0]
            self.assertEqual(group['backend_output']['records'],0)
            self.assertEqual(group['backend_partial_output']['bytes'],15)
            self.assertEqual(group['invocations_without_output'],0)

    def test_compact_preserves_totals_and_removes_rows(self):
        report={'turns':[{'closure':'FINISH'},{'closure':'ABORT'}], 'source_totals':{'request':{'tokens':2}},
                'owned_host':{'admission_records':2,'invocations':[{},{}],'by_mode_and_encoding':[{'x':1}]},
                'external_sources':{'records':[{}],'by_mode_direction_source':[{'tokens':7}]}}
        view=compact(report)
        self.assertNotIn('turns',view);self.assertNotIn('invocations',view['owned_host'])
        self.assertNotIn('records',view['external_sources'])
        self.assertEqual(view['source_totals'],report['source_totals'])
        self.assertEqual(view['owned_host']['by_mode_and_encoding'],report['owned_host']['by_mode_and_encoding'])
        self.assertEqual(view['turn_count'],2);self.assertEqual(view['closure_counts'],{'FINISH':1,'ABORT':1})
        self.assertEqual(view['owned_host']['invocation_count'],2)
        self.assertEqual(view['external_sources']['record_count'],1)
        self.assertEqual(len(report['turns']),2)

    def test_managed_tokenizer_clean_snapshot_restore(self):
        import zipfile
        wh=os.environ.get('TRACER_TEST_WHEELHOUSE');vocab=os.environ.get('TRACER_TEST_VOCABULARY')
        if not wh or not vocab:self.skipTest('optional local wheelhouse/vocabulary fixture')
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);installation=root/'installed';archive=root/'snapshot.zip';unpack=root/'unpacked';restored=root/'restored'
            def call(*args,env=None):
                return json.loads(subprocess.check_output(list(map(str,args)),env=env,text=True))
            # Remove inherited tokenizer injection: direct Python and shell launcher must agree.
            env={k:v for k,v in os.environ.items() if k not in ('PYTHONPATH','TIKTOKEN_CACHE_DIR','DATA_GYM_CACHE_DIR')}
            env['PYTHONNOUSERSITE']='1'
            call(sys.executable,ROOT/'install.py','install','--destination',installation,env=env)
            ready=call(installation/'tracer','tokenizer-setup','--wheelhouse',wh,'--vocabulary',vocab,env=env)
            self.assertEqual(ready['status'],'TOKENIZER_READY')
            space=root/'host'
            def host(base,*args):
                return call(sys.executable,base/'local_chat_host.py','--workspace',space,*args,env=env)
            host(installation,'init');host(installation,'send','--id','one','--text','Hello world',
                                          '--backend',sys.executable,'-c','import json;print(json.dumps({"text":"Answer","gate_ack":"NOT_NEEDED"}))')
            rec=read_host(space)['invocations'][0]
            self.assertIsNotNone(rec['backend_input']['tokens'])
            self.assertEqual(rec['tokenizer']['status'],'AVAILABLE')
            meter=call(installation/'tracer','tokens',env={**env,'TRACER_DB':str(space/'ledger.sqlite')})
            self.assertEqual(meter['source_totals']['request']['tokens'],2)
            plan=root/'selected-plan.json'
            call(sys.executable,installation/'install.py','workspace-plan','--installation',installation,'--owned',space,'--output',plan,env=env)
            backup=call(sys.executable,installation/'install.py','backup','--installation',installation,'--workspace','--owned',space,'--expected',plan,'--output',archive,env=env)
            with zipfile.ZipFile(archive) as z:
                self.assertIn('snapshot/evidence/tokenizer/manifest.json',z.namelist())
                self.assertFalse(any('state/tokenizer-deps' in name for name in z.namelist()))
                z.extractall(unpack)
            result=call(sys.executable,unpack/'install.py','install','--destination',restored,'--resume-snapshot','--restore-tokenizer',env=env)
            self.assertEqual(result['tokenizer'],'TOKENIZER_READY')
            self.assertEqual((restored/'evidence/tokenizer/manifest.json').read_bytes(),(installation/'evidence/tokenizer/manifest.json').read_bytes())
            space=restored/'owned'
            self.assertEqual(read_host(space)['invocations'][0],rec)
            host(restored,'send','--id','two','--text','Hello world','--backend',sys.executable,'-c','import json;print(json.dumps({"text":"Answer","gate_ack":"NOT_NEEDED"}))')
            rec=read_host(space)['invocations'][1]
            self.assertIsNotNone(rec['backend_input']['tokens'])
            direct=call(sys.executable,restored/'token_accounting.py','--db',space/'ledger.sqlite','--compact',env=env)
            wrapped=call(restored/'tracer','tokens','--compact',env={**env,'TRACER_DB':str(space/'ledger.sqlite')})
            self.assertEqual(direct,wrapped)
            self.assertEqual(direct['source_totals']['request']['tokens'],4)

    def test_owned_backend_capture_off_hold_and_retry(self):
        with tempfile.TemporaryDirectory() as d:
            space=Path(d)/'host'
            def call(*args):
                return json.loads(subprocess.check_output([sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(space),*args],text=True))
            call('init')
            code='import json,sys; json.load(sys.stdin); print(json.dumps({"text":"Answer","gate_ack":"NOT_NEEDED","usage":{"input_tokens":10,"output_tokens":4,"total_tokens":14,"reasoning_tokens":2}}))'
            args=['--backend-output','ack-v1','--backend',sys.executable,'-c',code]
            r=call('send','--id','a','--text','Hello world','--model-mode','Instant',*args)
            self.assertEqual(r['token_accounting'],'RECORDED')
            call('send','--id','a','--text','Hello world',*args)
            from test_local_chat_host import legacy_paused_host
            legacy_paused_host(space)
            call('send','--id','off','--text','Off',*args)
            call('automation','on')
            hold=code.replace('NOT_NEEDED','NEEDED')
            call('send','--id','held','--text','Hold','--model-mode','Max','--backend-output','ack-v1','--backend',sys.executable,'-c',hold)
            report=read_host(space)
            self.assertEqual(report['admission_records'],3)
            self.assertEqual(report['opted_out'],1)
            self.assertEqual(len(report['invocations']),2)
            self.assertEqual(report['capture_on_without_observation'],0)
            self.assertEqual({r['request_id'] for r in report['invocations']},{'a','held'})
            self.assertTrue(all(r['provider_usage']['total_tokens']==14 for r in report['invocations']))
            self.assertTrue(all(r['backend_output']['bytes']>0 for r in report['invocations']))
            self.assertEqual(len(report['by_mode_and_encoding']),2)
            db=space/'ledger.sqlite'; before=db.read_bytes()
            env={**os.environ,'TRACER_DB':str(db)}
            x=json.loads(subprocess.check_output([str(ROOT/'tracer'),'tokens','--owned',str(space)],env=env,text=True))
            self.assertEqual(x['owned_host']['admission_records'],3)
            self.assertEqual(db.read_bytes(),before)

    def test_external_exact_source_and_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'evidence.json'; text='tool output'
            row={'id':'tool-1','direction':'input','source':'MCP result','mode_label':'Max',
                 'text':text,'sha256':hashlib.sha256(text.encode()).hexdigest()}
            p.write_text(json.dumps([row]))
            meter=Meter('fixture',counter=list)
            report=external_inventory(p,meter)
            self.assertEqual(report['by_mode_direction_source'][0]['tokens'],11)
            self.assertNotIn('text',report['records'][0])
            p.write_text(json.dumps([row,row]))
            with self.assertRaises(ValueError): external_inventory(p,meter)
            p.write_text(json.dumps([{**row,'sha256':'bad'}]))
            with self.assertRaises(ValueError): external_inventory(p,meter)

    def test_offline_real_reference_tokenizer_if_available(self):
        m=Meter(DEFAULT_ENCODING)
        if m.counter is None:
            self.skipTest('optional locally cached tiktoken not installed')
        self.assertEqual(m.count('Hello world')['tokens'],2)
        self.assertEqual(m.count('')['tokens'],0)
        self.assertEqual(m.identity()['version'],'0.12.0')


class ScopedAccounting(unittest.TestCase):
    def setUp(self):
        from token_accounting import declare_scope, record_scope_witness, scoped_report, compare_scoped
        self.d=tempfile.TemporaryDirectory();self.addCleanup(self.d.cleanup)
        self.path=Path(self.d.name)/'ledger.sqlite';self.n=Notepad(self.path);self.addCleanup(self.n.close)
        self.n.init('Scope fixture')
        self.n.begin([{'id':'q','role':'user','content':'Count exact required sources'}], 'Count required I/O')
        self.m=Meter('o200k_base',counter=list)
        self.contract={'basis':'final and tool payload', 'boundary':'request-q', 'encoding':'o200k_base','cohort_policy':'MATCH_COUNTS',
                       'required':[{'direction':'input','source':'user','expected_count':1},
                                   {'direction':'output','source':'final','expected_count':1},
                                   {'direction':'output','source':'tool','expected_count':1}]}
        self.declare=declare_scope;self.witness=record_scope_witness;self.report=scoped_report;self.compare=compare_scoped
        self.ref=self.declare(self.n,2,self.contract)
        self.rows=[{'id':ident,'direction':direction,'source':source,'mode_label':None,'text':text,
                    'sha256':hashlib.sha256(text.encode()).hexdigest()} for ident,direction,source,text in
                   [('u','input','user','abc'),('a','output','final','defg'),('t','output','tool','hi')]]
        self.inv=Path(self.d.name)/'external.json'
    def inventory(self,rows):
        self.inv.write_text(json.dumps(rows))
        return external_inventory(self.inv,self.m)
    def observe(self,rows,status='COMPLETE_REPORTED'):
        return {'source_ref':'independently supplied host witness', 'groups':[
            {'direction':r['direction'],'source':r['source'],'status':status,'records':[
                {'id':x['id'],'sha256':x['sha256']} for x in rows if x['direction']==r['direction'] and x['source']==r['source']]}
            for r in self.contract['required']]}
    def test_exact_binding_raw_counts_and_missing_required_payload(self):
        w=self.witness(self.n,self.ref,self.observe(self.rows))
        self.assertGreater(w,self.ref)
        self.assertEqual(self.declare(self.n,2,self.contract),self.ref)
        self.assertEqual(self.witness(self.n,self.ref,self.observe(self.rows)),w)
        r=self.report(self.n,self.ref,w,self.inventory(self.rows),self.m)
        self.assertEqual(r['status'],'MATCH_DECLARED_WITNESS')
        self.assertEqual(r['validated_tokens'],9)
        self.assertEqual(r['ledger_lineage'],hashlib.sha256(self.n.raw_event(1)).hexdigest())
        self.assertEqual(r['through_event'],self.n.history()[-1]['seq'])
        missing=self.report(self.n,self.ref,w,self.inventory(self.rows[:2]),self.m)
        self.assertEqual(missing['status'],'PARTIAL_OR_MISMATCH')
        self.assertIsNone(missing['validated_tokens'])
        self.assertEqual(missing['observed_subtotal']['known_tokens'],7)
        self.assertEqual(missing['required_groups'][2]['missing_ids'],['t'])
    def test_witness_cannot_omit_required_group_or_shrink_count(self):
        x=self.observe(self.rows[:2]);x['groups'].pop()
        with self.assertRaises(ValueError):self.witness(self.n,self.ref,x)
        w=self.witness(self.n,self.ref,self.observe(self.rows[:2]))
        report=self.report(self.n,self.ref,w,self.inventory(self.rows[:2]),self.m)
        self.assertIsNone(report['validated_tokens'])
    def test_no_witness_partial_and_wrong_digest(self):
        a=self.report(self.n,self.ref,None,self.inventory(self.rows),self.m)
        self.assertIsNone(a['validated_tokens'])
        w=self.witness(self.n,self.ref,self.observe(self.rows))
        changed=[dict(x) for x in self.rows];changed[-1]['text']='zz';changed[-1]['sha256']=hashlib.sha256(b'zz').hexdigest()
        a=self.report(self.n,self.ref,w,self.inventory(changed),self.m)
        self.assertEqual(a['required_groups'][2]['digest_mismatch_ids'],['t'])
        self.assertIsNone(a['validated_tokens'])
    def test_partial_witness_and_cross_scope_explicit(self):
        w=self.witness(self.n,self.ref,self.observe(self.rows,'PARTIAL'))
        a=self.report(self.n,self.ref,w,self.inventory(self.rows),self.m)
        self.assertEqual(a['status'],'PARTIAL_OR_MISMATCH')
        w2=self.witness(self.n,self.ref,self.observe(self.rows))
        b=self.report(self.n,self.ref,w2,self.inventory(self.rows),self.m)
        self.assertEqual(self.compare(a,b,'equivalent')['status'],'EQUIVALENT_COVERAGE_REJECTED')
        self.assertEqual(self.compare(a,b,'cross_scope')['status'],'EXPLICIT_CROSS_SCOPE')
        self.assertEqual(self.compare(b,b,'equivalent')['status'],'EQUIVALENT_MATCHED_COUNTS')
        wrong=json.loads(json.dumps(b));wrong['contract']['boundary']='another window'
        self.assertEqual(self.compare(b,wrong,'equivalent')['status'],'EQUIVALENT_COVERAGE_REJECTED')
    def test_scope_cannot_be_redeclared_or_reported_under_wrong_witness(self):
        wrong=json.loads(json.dumps(self.contract));wrong['basis']='final only'
        with self.assertRaises(ValueError):self.declare(self.n,2,wrong)
        w=self.witness(self.n,self.ref,self.observe(self.rows))
        self.n.finish(1,'done')
        self.n.begin([{'id':'q2','role':'user','content':'new'}], 'Another criterion')
        ref=self.declare(self.n,self.n.state()['latest_preparation_ref'],wrong)
        with self.assertRaises(ValueError):self.report(self.n,ref,w,self.inventory(self.rows),self.m)
    def test_raw_unknown_encoding_and_outside_scope(self):
        w=self.witness(self.n,self.ref,self.observe(self.rows))
        other={'id':'other','direction':'input','source':'extra','mode_label':None,'text':'x','sha256':hashlib.sha256(b'x').hexdigest()}
        a=self.report(self.n,self.ref,w,self.inventory(self.rows+[other]),self.m)
        self.assertIsNone(a['validated_tokens'])
        self.assertEqual(a['outside_scope_groups'][0]['source'],'extra')

    def test_cli_scoped_reporting_rejects_partial_equivalence(self):
        w=self.witness(self.n,self.ref,self.observe(self.rows))
        self.inventory(self.rows[:2])
        full=self.inv.with_name('full.json');full.write_text(json.dumps(self.rows))
        env={**os.environ,'TRACER_DB':str(self.path)}
        prefix=[str(ROOT/'tracer'),'tokens','--scope-ref',str(self.ref),'--witness-ref',str(w),'--external',str(self.inv),'--compact']
        partial=subprocess.run(prefix,env=env,text=True,capture_output=True)
        self.assertEqual(partial.returncode,0)
        self.assertIsNone(json.loads(partial.stdout)['validated_tokens'])
        compare=prefix+['--compare','equivalent','--other-scope-ref',str(self.ref),'--other-witness-ref',str(w),'--other-external',str(full)]
        rejected=subprocess.run(compare,env=env,text=True,capture_output=True)
        self.assertEqual(rejected.returncode,2)
        self.assertEqual(json.loads(rejected.stdout)['status'],'EQUIVALENT_COVERAGE_REJECTED')
        compare[compare.index('equivalent')]='cross_scope'
        allowed=subprocess.run(compare,env=env,text=True,capture_output=True,check=True)
        self.assertEqual(json.loads(allowed.stdout)['status'],'EXPLICIT_CROSS_SCOPE')
        raw=json.loads(subprocess.check_output([str(ROOT/'tracer'),'tokens','--external',str(full),'--compact'],env=env,text=True))
        self.assertEqual(raw['criterion_accounting'],'RAW_UNBOUND_INVENTORY')



    def test_generic_import_cannot_replace_scope_in_resolver(self):
        from token_accounting import SCOPE_DECL,declared_scope
        witness=self.witness(self.n,self.ref,self.observe(self.rows))
        weak={**self.contract,'required':self.contract['required'][:1]}
        binding=self.n.event(2)['criterion_projection']['criterion_identity']
        s=self.n.import_action_start(2,SCOPE_DECL,{'contract':weak})
        r=self.n.import_action_result(s,'RETURNED',{'contract':weak,'criterion':binding})
        for ref in (self.ref,r):
            with self.assertRaisesRegex(ValueError,'ambiguous scope declaration'):
                declared_scope(self.n,ref)
        with self.assertRaises(ValueError):
            self.report(self.n,self.ref,witness,self.inventory(self.rows),self.m)
        with self.assertRaises(ValueError):
            self.witness(self.n,r,{'source_ref':'probe','groups':[]})
        self.assertEqual(self.inventory(self.rows)['records'][0]['tokens'],3)
        raw=self.n.history();self.assertTrue(any(x['seq']==r for x in raw))
    def test_variable_cohort_mismatch_and_declared_scope_policy(self):
        self.n.finish(1,'done')
        self.n.begin([{'id':'q2','role':'user','content':'compare cohort'}],'Compare variable tool cohort')
        prep=self.n.state()['latest_preparation_ref']
        spec={**self.contract,'required':[{'direction':'output','source':'tool','expected_count':None}]}
        ref=self.declare(self.n,prep,spec)
        one=[self.rows[-1]]
        two=one+[{'id':'t2','direction':'output','source':'tool','mode_label':None,'text':'x','sha256':hashlib.sha256(b'x').hexdigest()}]
        def w(rows):
            return {'source_ref':'independent probe','groups':[{'direction':'output','source':'tool','status':'COMPLETE_REPORTED','records':[{'id':x['id'],'sha256':x['sha256']} for x in rows]}]}
        wa=self.witness(self.n,ref,w(one));wb=self.witness(self.n,ref,w(two))
        a=self.report(self.n,ref,wa,self.inventory(one),self.m)
        b=self.report(self.n,ref,wb,self.inventory(two),self.m)
        self.assertEqual(a['status'],b['status'])
        rejected=self.compare(a,b,'equivalent')
        self.assertEqual(rejected['status'],'EQUIVALENT_COVERAGE_REJECTED')
        self.assertFalse(rejected['observed_group_counts_match'])
        self.assertEqual(self.compare(a,b,'declared_scope')['status'],'DECLARED_SCOPE_COMPARISON')
        self.assertEqual(self.compare(a,b,'cross_scope')['status'],'EXPLICIT_CROSS_SCOPE')
    def test_task_declared_occurrence_policy_checks_ids_and_digests(self):
        self.n.finish(1,'done')
        self.n.begin([{'id':'q2','role':'user','content':'same exact cohort'}],'Exact cohort')
        ref=self.declare(self.n,self.n.state()['latest_preparation_ref'],{**self.contract,'cohort_policy':'MATCH_OCCURRENCES'})
        wa=self.witness(self.n,ref,self.observe(self.rows))
        other=[dict(x) for x in self.rows];other[-1]['id']='another'
        wb=self.witness(self.n,ref,self.observe(other))
        a=self.report(self.n,ref,wa,self.inventory(self.rows),self.m)
        b=self.report(self.n,ref,wb,self.inventory(other),self.m)
        rejected=self.compare(a,b,'equivalent')
        self.assertTrue(rejected['observed_group_counts_match'])
        self.assertFalse(rejected['observed_occurrences_match'])
        self.assertEqual(rejected['status'],'EQUIVALENT_COVERAGE_REJECTED')
        self.assertEqual(self.compare(a,a,'equivalent')['status'],'EQUIVALENT_MATCHED_OCCURRENCES')
    def test_legacy_scope_keeps_raw_report_but_no_unstated_cohort(self):
        from token_accounting import SCOPE_DECL
        self.n.finish(1,'done')
        self.n.begin([{'id':'q2','role':'user','content':'legacy'}],'Legacy scope')
        prep=self.n.state()['latest_preparation_ref']
        old={k:v for k,v in self.contract.items() if k!='cohort_policy'}
        with self.assertRaisesRegex(ValueError,'new scope must declare cohort policy'):
            self.declare(self.n,prep,old)
        start=self.n.import_action_start(prep,SCOPE_DECL,{'contract':old})
        ref=self.n.import_action_result(start,'RETURNED',{'criterion':self.n.event(prep)['criterion_projection']['criterion_identity'],'contract':old})
        w=self.witness(self.n,ref,self.observe(self.rows))
        a=self.report(self.n,ref,w,self.inventory(self.rows),self.m)
        self.assertEqual(a['status'],'MATCH_DECLARED_WITNESS')
        self.assertEqual(self.compare(a,a,'equivalent')['status'],'EQUIVALENT_COVERAGE_REJECTED')
        self.assertEqual(self.compare(a,a,'declared_scope')['status'],'DECLARED_SCOPE_COMPARISON')

    def test_cli_rejects_generic_competing_scope_even_with_forged_witness(self):
        from token_accounting import SCOPE_DECL,SCOPE_WITNESS
        good_w=self.witness(self.n,self.ref,self.observe(self.rows))
        weak={**self.contract,'required':self.contract['required'][:1]}
        binding=self.n.event(2)['criterion_projection']['criterion_identity']
        s=self.n.import_action_start(2,SCOPE_DECL,{'contract':weak})
        bad=self.n.import_action_result(s,'RETURNED',{'contract':weak,'criterion':binding})
        args={'scope_ref':bad,'witness':{'source_ref':'probe','groups':[self.observe(self.rows)['groups'][0]]}}
        s=self.n.import_action_start(2,SCOPE_WITNESS,args)
        bad_w=self.n.import_action_result(s,'RETURNED',args)
        self.inventory(self.rows[:1])
        env={**os.environ,'TRACER_DB':str(self.path)}
        for scope,w in [(self.ref,good_w),(bad,bad_w)]:
            r=subprocess.run([str(ROOT/'tracer'),'tokens','--scope-ref',str(scope),'--witness-ref',str(w),'--external',str(self.inv)],env=env,text=True,capture_output=True)
            self.assertEqual(r.returncode,1)
            self.assertEqual(r.stdout,'')
        self.assertEqual(json.loads(subprocess.check_output([str(ROOT/'tracer'),'tokens','--external',str(self.inv),'--compact'],env=env,text=True))['criterion_accounting'],'RAW_UNBOUND_INVENTORY')


    def sequencing_probe(self,case):
        from token_accounting import SCOPE_DECL,SCOPE_WITNESS
        self.n.finish(1,'done')
        self.n.begin([{'id':'q2','role':'user','content':'sequence probe'}],'Count required I/O')
        prep=self.n.state()['latest_preparation_ref']
        binding=self.n.event(prep)['criterion_projection']['criterion_identity']
        def decl_start():
            return self.n.import_action_start(prep,SCOPE_DECL,{'contract':self.contract})
        def decl_result(start):
            return self.n.import_action_result(start,'RETURNED',{'criterion':binding,'contract':self.contract})
        if case=='after_close':
            self.n.finish(2,'done')
            ref=decl_result(decl_start())
        elif case=='straddle_close':
            start=decl_start()
            self.n.abort(2,'closed before declaration result')
            ref=decl_result(start)
        elif case=='early_witness':
            # Generic import can commit witness contents before the predicted
            # declaration result exists; completing the witness later is not predeclaration.
            expected=self.n.history()[-1]['seq']+3
            args={'scope_ref':expected,'witness':self.observe(self.rows)}
            witness_start=self.n.import_action_start(prep,SCOPE_WITNESS,args)
            ref=decl_result(decl_start())
            self.assertEqual(ref,expected)
            return ref,self.n.import_action_result(witness_start,'RETURNED',args)
        else:
            raise AssertionError(case)
        args={'scope_ref':ref,'witness':self.observe(self.rows)}
        start=self.n.import_action_start(prep,SCOPE_WITNESS,args)
        return ref,self.n.import_action_result(start,'RETURNED',args)

    def assert_sequence_rejected(self,case):
        ref,w=self.sequencing_probe(case)
        self.inventory(self.rows)
        self.n._replay(self.n.history())
        prep=self.n.event(ref)['action']['target_preparation_ref']
        with self.assertRaises(ValueError):
            self.report(self.n,ref,w,self.inventory(self.rows),self.m)
        with self.assertRaises(ValueError):
            self.witness(self.n,ref,self.observe(self.rows))
        if case!='early_witness':
            with self.assertRaises(ValueError):
                self.declare(self.n,prep,self.contract)
        before=self.path.read_bytes()
        env={**os.environ,'TRACER_DB':str(self.path)}
        res=subprocess.run([str(ROOT/'tracer'),'tokens','--scope-ref',str(ref),
                            '--witness-ref',str(w),'--external',str(self.inv),'--compact'],
                           env=env,text=True,capture_output=True)
        self.assertEqual(res.returncode,1,res.stdout)
        self.assertEqual(res.stdout,'')
        raw=json.loads(subprocess.check_output([str(ROOT/'tracer'),'tokens','--external',str(self.inv),'--compact'],env=env,text=True))
        self.assertEqual(raw['criterion_accounting'],'RAW_UNBOUND_INVENTORY')
        self.assertEqual(self.path.read_bytes(),before)

    def test_late_declaration_after_closure_not_validated(self):
        self.assert_sequence_rejected('after_close')

    def test_declaration_result_after_abort_not_validated(self):
        self.assert_sequence_rejected('straddle_close')

    def test_witness_start_before_declaration_result_not_validated(self):
        self.assert_sequence_rejected('early_witness')

    def test_valid_predeclared_scope_allows_retrospective_witness(self):
        self.n.finish(1,'done')
        w=self.witness(self.n,self.ref,self.observe(self.rows))
        self.assertEqual(self.witness(self.n,self.ref,self.observe(self.rows)),w)
        a=self.report(self.n,self.ref,w,self.inventory(self.rows),self.m)
        self.assertEqual(a['validated_tokens'],9)

if __name__=='__main__': unittest.main()
