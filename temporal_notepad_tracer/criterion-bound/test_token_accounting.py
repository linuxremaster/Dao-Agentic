import hashlib, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from token_accounting import Meter, count_ledger, provider_usage, summarize, read_host, external_inventory, DEFAULT_ENCODING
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
