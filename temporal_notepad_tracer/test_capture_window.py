"""Coverage is distinct from matching, retrospection, and policy enforcement."""
from contextlib import closing
from datetime import datetime,timezone,timedelta
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from capture_window import SCHEMA, SPAN_SCHEMA, audit, owned_span
from chat_feedback import NAME, Notepad, sha
from turn_collector import RECOVERY_ACTION

ROOT=Path(__file__).resolve().parent
BASE=datetime(2026,12,21,tzinfo=timezone.utc)

def stamp(seconds):
    return (BASE+timedelta(seconds=seconds)).isoformat()

def row(index, pairing='HOST_LINK'):
    return {'request_id':f'req{index}','request_at':stamp(index*20),
            'reply_id':f'rep{index}' if pairing in ('HOST_LINK','ORDER_REVIEWED') else None,
            'reply_at':stamp(index*20+5) if pairing in ('HOST_LINK','ORDER_REVIEWED') else None,
            'pairing':pairing}

def manifest(*turns, complete=True):
    return {'schema':SCHEMA,'source':'independent test host window',
            'bounded_complete':complete,'turns':list(turns)}

class CaptureWindow(unittest.TestCase):
    def test_cli_distinguishes_exact_wrong_late_recovered_opted_out_and_unknown(self):
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d); ledger=tmp/'active.sqlite'
            def block(i):return [{'id':f'req{i}','role':'user','content':'fixture body not exported'}]
            with closing(Notepad(ledger)) as n, patch('notepad.datetime') as clock:
                def at(s):clock.now.return_value=BASE+timedelta(seconds=s)
                at(0); n.init('Coverage test')
                # In-window capture of substantive reply, wrong progress receipt,
                # and late retrospective-looking match using ordinary receipt type.
                for i,rep,late in [(1,'rep1',0),(2,'progress2',0),(3,'rep3',20)]:
                    body='fixture response not exported'
                    at(i*20+1+late);p=n.begin(block(i))
                    prep=n.history()[-1]['seq']
                    at(i*20+6+late); h=sha(body)
                    start=n.import_action_start(prep,NAME,
                                                {'request_id':f'req{i}','reply_id':rep,'body_sha256':h})
                    n.import_action_result(start,'RETURNED',{'message_id':rep,'body_sha256':h,
                                                           'host_sent_at':stamp(i*20+5)})
                    n.finish(p['turn'],body,_observed_reply_id=rep)
                at(82);p=n.begin(block(4));prep=n.history()[-1]['seq']
                from evidence_authority import PARK
                at(83);n.abort(p['turn'],PARK);park=n.history()[-1]['seq']
                at(120);body='recovered'
                start=n.import_action_start(prep,RECOVERY_ACTION,
                                            {'request_id':'req4','reply_id':'rep4','body_sha256':sha(body),
                                             'park_ref':park,'room_id':'fixture','direct_parent':'req4'})
                n.import_action_result(start,'RETURNED',{'visible_text':body,'pairing':'HOST_PARENT_MATCH'})
            document=manifest(row(1,'ORDER_REVIEWED'),row(2),row(3),row(4),row(5),
                              row(6,'UNKNOWN'),row(7,'OPTED_OUT'))
            input_path=tmp/'window.json';input_path.write_text(json.dumps(document))
            original=ledger.read_bytes()
            call=subprocess.check_output([str(ROOT/'tracer'),'capture-window','--window',str(input_path),
                                          '--receipt-grace-seconds','10'],
                                         env={**os.environ,'TRACER_DB':str(ledger)},text=True)
            out=json.loads(call)
            self.assertEqual([t['result'] for t in out['turns']],[
                'TURN_WINDOW_MATCH','DIFFERENT_REPLY','MATCH_TIMING_UNKNOWN','RETROSPECTIVE',
                'NOT_FOUND','UNKNOWN','OPTED_OUT'])
            self.assertIsNone(out['turn_window_coverage'])
            self.assertEqual(out['completeness']['reason'],'INDEPENDENT_HOST_SOURCE_REQUIRED')
            self.assertEqual(out['turns'][0]['relative_to_next_request'],'BEFORE_NEXT_REQUEST')
            self.assertEqual(out['pairings']['ORDER_REVIEWED'],1)
            self.assertEqual(out['pairings']['HOST_LINK'],4)
            self.assertNotIn('not exported',call)
            self.assertEqual(ledger.read_bytes(),original)
            self.assertIsNone(audit(ledger,{**document,'bounded_complete':False},10)['turn_window_coverage'])

    def test_missing_or_unreadable_ledger_is_unknown_not_a_miss(self):
        with tempfile.TemporaryDirectory() as d:
            q=Path(d)/'missing.sqlite'
            out=audit(q,manifest(row(1)),10)
            self.assertFalse(q.exists())
            self.assertEqual(out['ledger_status'],'UNAVAILABLE')
            self.assertEqual(out['counts']['UNKNOWN'],1)
            self.assertIsNone(out['turn_window_coverage'])

    def test_duplicate_ids_and_content_in_metadata_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            q=Path(d)/'missing.sqlite'
            with self.assertRaises(ValueError):
                audit(q,manifest(row(1),{**row(2),'reply_id':'rep1'}),10)
            with self.assertRaises(ValueError):
                audit(q,manifest({**row(1),'content':'do not include'}),10)


    def test_visible_span_equal_count_is_not_completeness(self):
        def msg(i,author):
            return {'id':f'req{i}' if author=='user' else f'rep{i}','author':author,
                    'at':stamp(i*20 if author=='user' else i*20+5),
                    'parent':f'req{i}' if author!='user' else None}
        source={'schema':SPAN_SCHEMA,'room_id':'fixture','partial':False,
                'first_message_id':'req1','last_message_id':'rep3',
                'messages':[msg(i,a) for i in (1,2,3) for a in ('user','assistant')]}
        with tempfile.TemporaryDirectory() as d:
            ledger=Path(d)/'db'
            with closing(Notepad(ledger)) as n:
                n.init('Visible host source check')
            good=audit(ledger,manifest(row(1),row(2),row(3)),600,host_span=source)
            self.assertEqual(good['completeness']['status'],'VISIBLE_HOST_SPAN_RECONCILED')
            self.assertEqual(good['turn_window_coverage'],{'matches':0,'eligible':3})
            mismatch=audit(ledger,manifest(row(1),row(3),row(4)),600,host_span=source)
            self.assertEqual(mismatch['completeness']['reason'],'REQUEST_IDS_OR_ORDER_DIFFER')
            self.assertIsNone(mismatch['turn_window_coverage'])
            copy=json.loads(json.dumps(source));copy['messages'][3]['parent']=None
            bad_parent=audit(ledger,manifest(row(1),row(2),row(3)),600,host_span=copy)
            self.assertEqual(bad_parent['completeness']['reason'],'HOST_PARENT_NOT_VERIFIED')
            partial=audit(ledger,manifest(row(1),row(2),row(3)),600,host_span={**source,'partial':True})
            self.assertIsNone(partial['turn_window_coverage'])
            wrong_anchor=audit(ledger,manifest(row(1),row(2),row(3)),600,
                               host_span={**source,'last_message_id':'rep2'})
            self.assertEqual(wrong_anchor['completeness']['reason'],'ANCHORS_NOT_PRESENT_AT_BOUNDARIES')
            # An order-reviewed reply that falls after the next request is not inferred.
            copy=json.loads(json.dumps(source))
            copy['messages'][3],copy['messages'][4]=copy['messages'][4],copy['messages'][3]
            copy['messages'][4].update(at=stamp(62),parent=None)
            crossed={**row(2,'ORDER_REVIEWED'),'reply_at':stamp(62)}
            over=audit(ledger,manifest(row(1),crossed,row(3)),600,host_span=copy)
            self.assertEqual(over['completeness']['reason'],'ORDER_PAIRING_AMBIGUOUS')

    def test_owned_host_independently_counts_unpublished_request_and_explicit_off(self):
        with tempfile.TemporaryDirectory() as d:
            host=Path(d)/'host'
            cmd=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(host)]
            def call(*args,ok=True):
                q=subprocess.run([*cmd,*args],capture_output=True,text=True)
                self.assertEqual(q.returncode,0 if ok else 1,q.stderr)
            call('init')
            def send(id,*opts,ok=True):
                source='import json;print(json.dumps({"text":"Fixture reply","gate_ack":"NOT_NEEDED"}))' if ok else 'raise SystemExit(1)'
                call('send','--id',id,'--text','Private fixture text',*opts,
                     '--backend',sys.executable,'-c',source,ok=ok)
            send('one');send('failed',ok=False)
            from test_local_chat_host import legacy_paused_host
            legacy_paused_host(host);send('off');call('automation','on');send('last')
            visible=host/'visible.sqlite';ledger=host/'ledger.sqlite'
            report=audit(ledger,None,600,owned_window=(visible,'one','last'))
            self.assertEqual(report['completeness']['status'],'LOCAL_HOST_RANGE_VERIFIED')
            self.assertEqual(report['turn_window_coverage'],{'matches':2,'eligible':3})
            self.assertEqual([r['result'] for r in report['turns']],
                             ['TURN_WINDOW_MATCH','PREPARED_ABORTED','OPTED_OUT','TURN_WINDOW_MATCH'])
            self.assertNotIn(b'Private fixture text',visible.read_bytes())
            self.assertNotIn(b"'off'",(host/'witness'/'host.db').read_bytes())
            _,selection=owned_span(visible,'one','last')
            offered=json.loads(json.dumps(selection))
            offered['turns'][1]['request_id']='a different request, same count'
            self.assertIsNone(audit(ledger,offered,600,owned_window=(visible,'one','last'))['turn_window_coverage'])
            import sqlite3
            with sqlite3.connect(visible) as db:
                db.execute("DELETE FROM request_admission WHERE request_id='failed'")
            gap=audit(ledger,None,600,owned_window=(visible,'one','last'))
            self.assertEqual(gap['completeness']['reason'],'HOST_SEQUENCE_GAP')
            self.assertIsNone(gap['turn_window_coverage'])


    def test_owned_audit_refuses_unrelated_ledger_and_busy_host(self):
        import fcntl
        with tempfile.TemporaryDirectory() as d:
            host=Path(d)/'host'
            cmd=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(host)]
            subprocess.run([*cmd,'init'],check=True,capture_output=True)
            subprocess.run([*cmd,'send','--id','one','--text','Fixture','--backend',
                            sys.executable,'-c','import json;print(json.dumps({"text":"Fixture","gate_ack":"NOT_NEEDED"}))'],check=True,capture_output=True)
            unrelated=Path(d)/'unrelated.sqlite'
            with closing(Notepad(unrelated)) as n: n.init('Other ledger')
            visible=host/'visible.sqlite'
            expected=host/'ledger.sqlite'
            def cli(ledger):
                r=subprocess.run([str(ROOT/'tracer'),'capture-window','--owned-host',str(host),
                                  '--first','one','--last','one'],check=True,capture_output=True,text=True,
                                  env={**os.environ,'TRACER_DB':str(ledger)})
                return json.loads(r.stdout)
            self.assertEqual(cli(expected)['owned_capture_outcomes']['CAPTURED_IN_WINDOW'],1)
            wrong=audit(unrelated,None,600,owned_window=(visible,'one','one'))
            self.assertEqual(wrong['completeness']['reason'],'HOST_LEDGER_PATH_MISMATCH')
            self.assertIsNone(wrong['owned_capture_outcomes'])
            self.assertIsNone(cli(unrelated)['turn_window_coverage'])
            before=expected.read_bytes()
            with (host/'handler.lock').open('rb') as held:
                fcntl.flock(held,fcntl.LOCK_EX)
                busy=cli(expected)
                self.assertEqual(busy['completeness']['reason'],'HOST_BUSY')
                self.assertIsNone(busy['owned_capture_outcomes'])
            self.assertEqual(before,expected.read_bytes())
            self.assertEqual(cli(expected)['owned_capture_outcomes']['CAPTURED_IN_WINDOW'],1)

    def test_owned_host_cli_withholds_when_preparation_unavailable(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as d:
            host=Path(d)/'host'
            command=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(host)]
            def call(*args,code=0):
                run=subprocess.run([*command,*map(str,args)],text=True,capture_output=True)
                self.assertEqual(run.returncode,code,run.stderr)
                return json.loads(run.stdout or run.stderr)
            def send(key,*options,code=0,backend='import json;print(json.dumps({"text":"Test backend reply","gate_ack":"NOT_NEEDED"}))'):
                return call('send','--id',key,'--text','Synthetic request',*options,
                            '--backend',sys.executable,'-c',backend,code=code)
            def coverage():
                return call('coverage','--first','first','--last','last')
            call('init')
            self.assertEqual(send('first')['capture']['status'],'MATCH')
            ledger=host/'ledger.sqlite'
            # Model an interrupted local turn with a valid open preparation.
            # Required pre-reply path must not publish when preparation is unavailable.
            # Assert zero writes to the existing pending ledger.
            with closing(Notepad(ledger)) as n:
                p=n.begin([{'id':'interrupted-fixture','role':'user','content':'Fixture'}])
            before=ledger.read_bytes()
            self.assertEqual(send('miss')['status'],'HELD')
            self.assertEqual(ledger.read_bytes(),before)
            self.assertEqual(call('read','--id','miss')['status'],'NOT_PUBLISHED')
            with closing(Notepad(ledger)) as n:
                n.abort(p['turn'],'Test interruption cleared')
            send('failed',code=1,backend='raise SystemExit(1)')
            from test_local_chat_host import legacy_paused_host
            legacy_paused_host(host)
            self.assertEqual(send('off')['status'],'HELD')
            call('automation','on')
            self.assertEqual(call('read','--id','off')['status'],'NOT_PUBLISHED')
            self.assertEqual(send('last')['capture']['status'],'MATCH')
            self.assertEqual(send('last',backend='raise SystemExit(1)')['status'],'ALREADY_PUBLISHED')
            r=coverage()
            self.assertEqual(r['completeness']['host_requests'],5)
            self.assertEqual([row['host_capture_outcome'] for row in r['turns']],
                             ['CAPTURED_IN_WINDOW','NOT_PUBLISHED','NOT_PUBLISHED',
                              'OPTED_OUT','CAPTURED_IN_WINDOW'])
            self.assertEqual(r['owned_capture_outcomes']['CONFIRMED_MISS'],0)
            self.assertNotIn('Test backend reply',json.dumps(r))
            with sqlite3.connect(host/'visible.sqlite') as db:
                db.execute("UPDATE reply SET body='Changed body' WHERE request_id='first'")
            r=coverage()
            self.assertEqual(r['turns'][0]['host_capture_outcome'],'REPLY_MISMATCH')
            self.assertEqual(r['owned_capture_outcomes']['CONFIRMED_MISS'],0)
            with sqlite3.connect(host/'visible.sqlite') as db:
                db.execute("DELETE FROM request_admission WHERE request_id='miss'")
            r=coverage()
            self.assertEqual(r['completeness']['reason'],'HOST_SEQUENCE_GAP')
            self.assertIsNone(r['owned_capture_outcomes'])



    def test_late_within_grace_is_not_before_next_request_and_pending_is_seen(self):
        with tempfile.TemporaryDirectory() as d:
            ledger=Path(d)/'timing.sqlite'
            with closing(Notepad(ledger)) as n, patch('notepad.datetime') as clock:
                def at(sec): clock.now.return_value=BASE+timedelta(seconds=sec)
                at(0);n.init('Timing fixture')
                at(21);p=n.begin([{'id':'req1','role':'user','content':'synthetic'}])
                prep=n.history()[-1]['seq']
                at(110);h=sha('actual reply')
                r=n.import_action_start(prep,NAME,dict(request_id='req1',reply_id='rep1',body_sha256=h))
                n.import_action_result(r,'RETURNED',dict(message_id='rep1',body_sha256=h,host_sent_at=stamp(25)))
                n.finish(p['turn'],'actual reply',_observed_reply_id='rep1')
                at(111);n.begin([{'id':'req2','role':'user','content':'still pending'}])
            rows=[row(1),row(2)]
            m=[dict(id='req1',author='user',at=stamp(20),parent=None),
               dict(id='rep1',author='assistant',at=stamp(25),parent='req1'),
               dict(id='req2',author='user',at=stamp(40),parent=None),
               dict(id='rep2',author='assistant',at=stamp(45),parent='req2')]
            span=dict(schema=SPAN_SCHEMA,room_id='test-room',first_message_id='req1',
                      last_message_id='rep2',partial=False,messages=m)
            out=audit(ledger,manifest(*rows),600,host_span=span)
            self.assertEqual(out['turns'][0]['relative_to_next_request'],'NOT_BEFORE_NEXT_REQUEST')
            self.assertEqual(out['turns'][1]['result'],'PREPARED_PENDING')
            self.assertEqual(out['turn_window_coverage'],{'matches':1,'eligible':2})
            self.assertEqual(out['before_next_request_coverage'],{'matches':0,'eligible':1})

    def test_manual_capture_no_off_or_implicit_materiality_exception(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);ledger=base/'bridge.sqlite'
            with closing(Notepad(ledger)) as n:n.init('Bridge mandatory capture')
            request=base/'request.json'
            request.write_text(json.dumps({'room_id':'fixture-room','message':
                {'channel':'chatgpt','author':'user','message_id':'ordinary',
                 'content':{'text':'ordinary chat'}}}))
            cmd=[sys.executable,'-B',str(ROOT/'manual_chat_hook.py'),'--db',str(ledger),'before']
            before=ledger.read_bytes()
            for args, env in [(['--automation','off'],dict(os.environ)),
                              ([],{**os.environ, 'TRACER_MANUAL_AUTOMATION':'off'})]:
                r=subprocess.run(cmd+args+['--request',str(request)],env=env,text=True,capture_output=True)
                self.assertNotEqual(r.returncode,0)
                self.assertEqual(ledger.read_bytes(),before)
            env=dict(os.environ);env.pop('TRACER_MANUAL_AUTOMATION',None)
            r=subprocess.run(cmd+['--request',str(request)],env=env,text=True,capture_output=True,check=True)
            self.assertEqual(json.loads(r.stdout)['status'],'PREPARED')

    def test_bridge_parks_unresolved_and_captures_next_direct_reply(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);ledger=base/'bridge.sqlite'
            with closing(Notepad(ledger)) as n:n.init('Bridge schedule audit')
            command=[sys.executable,'-B',str(ROOT/'manual_chat_hook.py'),'--db',str(ledger)]
            def call(*args,code=0):
                r=subprocess.run([*command,*map(str,args)],text=True,capture_output=True)
                self.assertEqual(r.returncode,code,r.stderr)
                return json.loads(r.stdout)
            def envelope(filename,role,id,parent=None):
                data=dict(channel='chatgpt',author=role,message_id=id,
                          content={'text':'synthetic only'})
                if parent is not None:
                    data['reply_to_id']=parent
                p=base/filename
                p.write_text(json.dumps({'room_id':'fixture-room','message':data}))
                return p
            def before(n):
                request=envelope(f'req-{n}.json','user',f'req{n}')
                ticket=base/f'ticket-{n}.json'
                ticket.write_text(json.dumps(call('before','--request',request)))
                return ticket
            t1=before(1)
            top=envelope('top.json','aeon','rep1')
            held=call('after','--ticket',t1,'--reply',top,code=2)
            self.assertEqual(held['status'],'PARKED_UNRESOLVED')
            self.assertEqual(held['request_pairing'],'PARENT_UNVERIFIED')
            self.assertEqual(call('after','--ticket',t1,'--reply',top,code=2)['status'],
                             'PARKED_USE_RECOVER')
            t2=before(2)
            direct=envelope('final-two.json','aeon','rep2','req2')
            self.assertEqual(call('after','--ticket',t2,'--reply',direct)['status'],'MATCH')
            retro=envelope('late-direct-one.json','aeon','rep1','req1')
            self.assertEqual(call('recover','--ticket',t1,'--reply',retro)['status'],
                             'RECOVERED_RETROSPECTIVELY')
            t3=before(3)
            missing=call('after','--ticket',t3,'--keep-open',code=2)
            self.assertEqual(missing['status'],'PAIRING_UNRESOLVED')
            with closing(Notepad(ledger,readonly=True)) as n:self.assertTrue(n.state()['pending'])
            call('park','--ticket',t3)
            t4=before(4)
            missing=call('after','--ticket',t4,code=2)
            self.assertEqual(missing['status'],'PARKED_UNRESOLVED')
            self.assertEqual(missing['request_pairing'],'REPLY_UNAVAILABLE')
            with closing(Notepad(ledger,readonly=True)) as n:
                events=n.history(); self.assertFalse(n.state()['pending'])
                self.assertEqual([e['turn'] for e in events if e['kind']=='finish'],[2])

if __name__=='__main__':
    unittest.main()
