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
                                          '--backend',sys.executable,'-c','print("Answer",end="")')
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
            host(restored,'send','--id','two','--text','Hello world','--backend',sys.executable,'-c','print("Answer",end="")')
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
            call('send','--id','off','--text','Off','--off',*args)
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

if __name__=='__main__': unittest.main()
