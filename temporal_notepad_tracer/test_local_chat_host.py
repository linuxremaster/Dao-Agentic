"""Exercise the actual CLI and two different local backend programs."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from owned_chat_hooks import ROOT


def legacy_paused_host(space):
    # Fixture: an older workspace already configured off before migration.
    # The new CLI and host setter cannot create this state.
    with sqlite3.connect(Path(space)/'witness'/'host.db') as con:
        con.execute('UPDATE capture_default SET enabled=0 WHERE singleton=1')
        con.execute('INSERT INTO mode(enabled) VALUES (0)')


class HostTest(unittest.TestCase):
    def test_held_correction_rechecked_before_resume(self):
        from chat_feedback import Notepad, NAME, sha
        from contextlib import closing
        with tempfile.TemporaryDirectory() as d:
            space = Path(d) / 'host'
            def cli(*args, code=0):
                r = subprocess.run([sys.executable, '-B', str(ROOT/'local_chat_host.py'),
                                    '--workspace', str(space), *map(str, args)], text=True, capture_output=True)
                self.assertEqual(r.returncode, code, r.stderr)
                return json.loads(r.stderr if code else r.stdout)
            def send(key, ack, *options):
                adapter = 'import sys,json;json.load(sys.stdin);print(json.dumps(dict(text="Draft",gate_ack=sys.argv[1])))'
                return cli('send', '--id', key, '--text', key, *options,
                           '--backend', sys.executable, '-c', adapter, ack)
            cli('init')
            a = send('first', 'NOT_NEEDED', '--criterion', 'Check audience')
            b = send('private', 'NOT_NEEDED', '--continue-ref', 2)
            with closing(Notepad(space/'ledger.sqlite', readonly=True)) as n:
                ident = n.packet(1)['criterion_identity']
            card = {'criterion': {k: ident[k] for k in ('id','revision','declaration_event_ref')},
                    'mistake': {'role':'assistant', 'finish_event':a['capture']['finish_event'],
                                'id':a['reply_id'], 'quote':'Draft'},
                    'correction': {'role':'user', 'finish_event':b['capture']['finish_event'],
                                   'id':'private', 'quote':'private'}}
            catalog = Path(d)/'catalog'
            catalog.write_text(json.dumps({'schema':'pre-reply/v2', 'cards':{'c':card}}))
            hold = send('held', 'NEEDED', '--continue-ref', 2, '--require-correction',
                        '--catalog', catalog, '--key', 'c')
            self.assertEqual(hold['pre_reply'], 'SOURCE_VERIFIED')
            draft = cli('held-draft', '--id', 'held')
            with closing(Notepad(space/'ledger.sqlite')) as n:
                n.import_action_start(b['capture']['preparation_ref'], NAME,
                    {'request_id':'private', 'reply_id':a['reply_id'], 'body_sha256':sha('Other')})
            blocked = cli('resume', '--id', 'held', '--draft-sha256', draft['draft_sha256'],
                          '--review-source', 'fixture', code=1)
            self.assertEqual(blocked['status'], 'RESUME_BLOCKED')
            self.assertIn('correction receipt unverified', blocked['reason'])
            self.assertEqual(cli('read', '--id', 'held')['status'], 'NOT_PUBLISHED')

    def test_resume_checks_committed_revision_and_release_not_abandoned_attempts(self):
        from chat_feedback import Notepad
        for change in ('revise','release','replace'):
            for close in ('abort','finish'):
                with self.subTest(change=change,close=close), tempfile.TemporaryDirectory() as d:
                    space=Path(d)/'host'
                    command=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(space)]
                    def call(*args):
                        r=subprocess.run([*command,*args],capture_output=True,text=True)
                        return r.returncode,json.loads(r.stdout if r.returncode==0 else r.stderr)
                    def send(id,ack,*options):
                        source='import json,sys;json.load(sys.stdin);print(json.dumps({"text":"Draft","gate_ack":sys.argv[1]}))'
                        return call('send','--id',id,'--text',id,*options,'--backend-output','ack-v1','--backend',sys.executable,'-c',source,ack)
                    self.assertEqual(call('init')[0],0)
                    self.assertEqual(send('base','NOT_NEEDED','--criterion','A')[1]['status'],'CAPTURED')
                    self.assertEqual(send('held','NEEDED','--continue-ref','2')[1]['status'],'HELD')
                    draft=call('held-draft','--id','held')[1]
                    n=Notepad(space/'ledger.sqlite')
                    try:
                        args={'revise_criterion_ref':2} if change=='revise' else {}
                        n.begin([{'id':'change','role':'user','content':'Change'}],
                                None if change=='release' else 'B',**args)
                        turn=n.state()['turn']
                        if close=='abort':n.abort(turn,'abandoned change')
                        else:n.finish(turn,'committed change')
                        if close=='abort':self.assertEqual(n.state()['active_criterion_identity']['revision'],1)
                    finally:n.close()
                    rc,result=call('resume','--id','held','--draft-sha256',draft['draft_sha256'],'--review-source','fixture')
                    blocked=close=='finish' and change in ('revise','release')
                    self.assertEqual(rc,1 if blocked else 0,result)
                    self.assertEqual(result['status'],'RESUME_BLOCKED' if blocked else 'RESUMED')
                    self.assertEqual(call('read','--id','held')[1]['status'],'NOT_PUBLISHED' if blocked else 'PUBLISHED')
                    if not blocked:
                        again=call('resume','--id','held','--draft-sha256',draft['draft_sha256'],'--review-source','fixture')[1]
                        self.assertEqual(again['reply_id'],result['reply_id'])

    def test_backend_encoding_receipts_preserve_available_bytes(self):
        from token_accounting import read_host
        import hashlib
        for name,code,raw,success,valid in (
            ('invalid_stdout','import sys;sys.stdout.buffer.write(b"partial\\xff")',b'partial\xff',False,False),
            ('invalid_stderr','import sys;sys.stdout.buffer.write(b"Valid reply");sys.stderr.buffer.write(b"\\xff")',b'Valid reply',True,True),
            ('nonzero','import sys;sys.stdout.buffer.write(b"Valid reply");sys.exit(3)',b'Valid reply',False,True),
            ('newlines','import sys;sys.stdout.buffer.write(b"A\\r\\nB\\r")',b'A\r\nB\r',True,True)):
            with self.subTest(name=name),tempfile.TemporaryDirectory() as d:
                space=Path(d)/'host'
                command=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(space)]
                subprocess.run([*command,'init'],capture_output=True,check=True)
                result=subprocess.run([*command,'send','--id',name,'--text','fixture','--backend-output','text',
                                       '--backend',sys.executable,'-c',code],capture_output=True,text=True)
                rec=read_host(space)['invocations'][0]
                self.assertEqual(result.returncode,0 if success else 1,result.stderr)
                self.assertEqual(rec['state'],'RETURNED' if success else 'FAILED')
                out=rec['backend_output'];self.assertEqual(out['bytes'],len(raw))
                self.assertEqual(out['sha256'],hashlib.sha256(raw).hexdigest())
                with sqlite3.connect(space/'witness/host.db') as witness:
                    stored=witness.execute('SELECT stdout,invocation_id,backend_state FROM backend_output '
                                           'WHERE request_id=?',(name,)).fetchone()
                self.assertEqual(stored,(raw,rec['invocation_id'],'FAILED' if name=='nonzero' else 'RETURNED'))
                self.assertEqual(out['complete'],success)
                if not valid:
                    self.assertIsNone(out['characters']);self.assertIsNone(out['tokens'])
                reply=json.loads(subprocess.check_output([*command,'read','--id',name],text=True))
                self.assertEqual(reply['status'],'NOT_PUBLISHED')
                if success:
                    result_json=json.loads(result.stdout)
                    self.assertEqual((result_json['status'],result_json['gate_check']['hold_reason']),('HELD','ACK_MISSING'))
                    held=json.loads(subprocess.check_output([*command,'held-draft','--id',name],text=True))
                    if name=='newlines':self.assertEqual(held['text'],'A\nB\n')
                    else:self.assertEqual(held['text'],'Valid reply')

    def test_actual_process_exit_after_publish_reconciles_on_restart(self):
        with tempfile.TemporaryDirectory() as d:
            space=Path(d)/'host'
            command=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(space)]
            def call(*args,code=0):
                r=subprocess.run([*command,*args],text=True,capture_output=True)
                self.assertEqual(r.returncode,code,r.stderr)
                return json.loads(r.stdout) if r.stdout else None
            call('init')
            # Real abrupt process exit at the first post-publication readback.
            # No production crash switch or synthetic ledger row.
            fault="""import os,sys,local_chat_host as host
original=host.read_visible
def crash(space,value,*,request=False):
    actual=original(space,value,request=request)
    if not request and actual is not None: os._exit(71)
    return actual
host.read_visible=crash
sys.exit(host.main())
"""
            r=subprocess.run([sys.executable,'-B','-c',fault,'--workspace',str(space),
                              'send','--id','interrupted','--text','Fixture','--backend',
                              sys.executable,'-c','import json;print(json.dumps({"text":"Published once","gate_ack":"NOT_NEEDED"}))'],
                              cwd=ROOT,text=True,capture_output=True)
            self.assertEqual(r.returncode,71,r.stderr)
            old=call('read','--id','interrupted')
            self.assertEqual(old['status'],'PUBLISHED')
            # A repeat never invokes the backend and must keep the old reply.
            again=call('send','--id','interrupted','--text','Fixture','--backend',
                       sys.executable,'-c','raise SystemExit(99)')
            self.assertEqual(again['status'],'ALREADY_PUBLISHED')
            self.assertEqual(again['reply_id'],old['reply_id'])
            self.assertEqual(again['startup_reconciliation']['turn']['result'],'PREPARED_PENDING')
            self.assertEqual(again['capture_reconciliation']['turn']['host_capture_outcome'],'UNRESOLVED')
            ledger=space/'ledger.sqlite'
            before=ledger.read_bytes()
            report=call('report')
            self.assertEqual(report['startup_reconciliation']['turn']['result'],'PREPARED_PENDING')
            self.assertEqual(ledger.read_bytes(),before)
            legacy_paused_host(space)
            off=call('send','--id','off-after-crash','--text','Off fixture','--backend',
                     sys.executable,'-c','import json;print(json.dumps({"text":"Opted out","gate_ack":"NOT_NEEDED"}))')
            self.assertEqual(off['startup_reconciliation']['turn']['result'],'PREPARED_PENDING')
            self.assertEqual(off['capture_reconciliation']['turn']['host_capture_outcome'],'OPTED_OUT')
            self.assertEqual(ledger.read_bytes(),before)
            call('automation','on')
            follow=call('send','--id','next','--text','Next fixture','--backend',
                        sys.executable,'-c','import json;print(json.dumps({"text":"Second reply","gate_ack":"NOT_NEEDED"}))')
            self.assertEqual(follow['startup_reconciliation']['turn']['host_capture_outcome'],'OPTED_OUT')
            self.assertEqual(follow['restart_recovery']['status'],'PARKED_INTERRUPTED_PUBLICATION')
            self.assertEqual(follow['restart_recovery']['observation']['turn']['host_capture_outcome'],
                             'CONFIRMED_MISS')
            self.assertEqual(follow['capture_reconciliation']['turn']['host_capture_outcome'],
                             'CAPTURED_IN_WINDOW')
            self.assertEqual(call('read','--id','interrupted'),old)
            complete=call('coverage','--first','interrupted','--last','next')
            self.assertEqual(complete['owned_capture_outcomes']['CONFIRMED_MISS'],1)
            self.assertEqual(complete['owned_capture_outcomes']['CAPTURED_IN_WINDOW'],1)

    def test_actual_process_exit_before_publish_recovers_without_resend(self):
        with tempfile.TemporaryDirectory() as d:
            space=Path(d)/'host'
            command=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(space)]
            def call(*args,code=0):
                r=subprocess.run([*command,*args],text=True,capture_output=True)
                self.assertEqual(r.returncode,code,r.stderr)
                return json.loads(r.stdout or r.stderr)
            call('init')
            fault="""import os,sys,local_chat_host as host
def crash(*args,**kwargs): os._exit(72)
host.record_gate_ack=crash
sys.exit(host.main())
"""
            r=subprocess.run([sys.executable,'-B','-c',fault,'--workspace',str(space),
                              'send','--id','unpublished','--text','Fixture','--backend',
                              sys.executable,'-c','import json;print(json.dumps({"text":"Never published","gate_ack":"NOT_NEEDED"}))'],
                              cwd=ROOT,text=True,capture_output=True)
            self.assertEqual(r.returncode,72,r.stderr)
            self.assertEqual(call('read','--id','unpublished')['status'],'NOT_PUBLISHED')
            pending=call('report')['startup_reconciliation']['turn']
            self.assertEqual(pending['result'],'PREPARED_PENDING')
            self.assertEqual(pending['host_capture_outcome'],'NOT_PUBLISHED')
            follow=call('send','--id','next','--text','Next fixture','--backend',
                        sys.executable,'-c','import json;print(json.dumps({"text":"Next answer","gate_ack":"NOT_NEEDED"}))')
            parked=follow['restart_recovery']
            self.assertEqual(parked['status'],'PARKED_INTERRUPTED_UNPUBLISHED')
            self.assertEqual(parked['observation']['turn']['result'],'PREPARED_ABORTED')
            self.assertEqual(parked['observation']['turn']['host_capture_outcome'],'NOT_PUBLISHED')
            self.assertEqual(follow['capture_reconciliation']['turn']['host_capture_outcome'],
                             'CAPTURED_IN_WINDOW')
            call('send','--id','unpublished','--text','Must not resend','--backend',
                 sys.executable,'-c','import json;print(json.dumps({"text":"Would resend","gate_ack":"NOT_NEEDED"}))',code=1)
            self.assertEqual(call('read','--id','unpublished')['status'],'NOT_PUBLISHED')
            complete=call('coverage','--first','unpublished','--last','next')
            self.assertEqual(complete['owned_capture_outcomes']['CONFIRMED_MISS'],0)
            self.assertEqual(complete['owned_capture_outcomes']['NOT_PUBLISHED'],1)

    def test_exit_after_hold_receipt_preserves_explicit_review_path(self):
        # Test both paths through the same helper: direct reviewed resume
        # after a restart, and a different ordinary capture before review.
        for direct in (True,False):
            with self.subTest(direct=direct), tempfile.TemporaryDirectory() as d:
                space=Path(d)/'host'
                command=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(space)]
                def call(*args,code=0):
                    r=subprocess.run([*command,*args],text=True,capture_output=True)
                    self.assertEqual(r.returncode,code,r.stderr)
                    return json.loads(r.stdout or r.stderr)
                call('init')
                fault="""import os,sys,local_chat_host as host
original=host.record_gate_ack
def crash(*args,**kwargs):
    original(*args,**kwargs)
    os._exit(73)
host.record_gate_ack=crash
sys.exit(host.main())
"""
                r=subprocess.run([sys.executable,'-B','-c',fault,'--workspace',str(space),
                                  'send','--id','held','--text','Fixture','--backend-output','ack-v1',
                                  '--backend',sys.executable,'-c',
                                  'import json; print(json.dumps({"text":"Held answer","gate_ack":"NEEDED"}))'],
                                  cwd=ROOT,text=True,capture_output=True)
                self.assertEqual(r.returncode,73,r.stderr)
                held=call('held-draft','--id','held')
                self.assertEqual(held['text'],'Held answer')
                self.assertEqual(call('read','--id','held')['status'],'NOT_PUBLISHED')
                if not direct:
                    follow=call('send','--id','next','--text','Next','--backend',
                                sys.executable,'-c','import json;print(json.dumps({"text":"Next response","gate_ack":"NOT_NEEDED"}))')
                    self.assertEqual(follow['restart_recovery']['status'],'PARKED_INTERRUPTED_GATE_HOLD')
                    self.assertEqual(follow['capture_reconciliation']['turn']['host_capture_outcome'],
                                     'CAPTURED_IN_WINDOW')
                    self.assertEqual(call('read','--id','held')['status'],'NOT_PUBLISHED')
                call('resume','--id','held','--draft-sha256','wrong','--review-source','fixture',code=1)
                self.assertEqual(call('read','--id','held')['status'],'NOT_PUBLISHED')
                resume=call('resume','--id','held','--draft-sha256',held['draft_sha256'],
                            '--review-source','fixture-reviewed')
                self.assertEqual(resume['status'],'RESUMED')
                self.assertEqual(resume['capture'],'RETROSPECTIVE')
                if direct:
                    self.assertEqual(resume['restart_recovery']['status'],'PARKED_INTERRUPTED_GATE_HOLD')
                self.assertEqual(call('read','--id','held')['text'],'Held answer')

    def test_cross_process_handoff_and_idempotent_publish(self):
        with tempfile.TemporaryDirectory() as d:
            tmp=Path(d)
            space=tmp/'host'
            def cli(*args):
                return json.loads(subprocess.check_output(
                    [sys.executable,'-B',str(ROOT/'local_chat_host.py'),
                     '--workspace',str(space),*map(str,args)],text=True))
            cli('init')
            a=tmp/'backend_a.py'
            a.write_text('import json;print(json.dumps({"text":"Public / wrong recipient","gate_ack":"NOT_NEEDED"}))\n')
            b=tmp/'backend_b.py'
            b.write_text('import json,sys\nx=json.load(sys.stdin)\n'
                         'print(json.dumps({"text":x["correction"]["correction"]["quote"] '
                         'if x["correction"] else "No verified correction","gate_ack":"NOT_NEEDED"}))\n')
            first=cli('send','--id','first','--text','Which audience?',
                      '--criterion','Select the authorized audience','--backend',sys.executable,a)
            h=json.loads(subprocess.check_output(
                [str(ROOT/'tracer'),'packet','--turn','1'],
                env={**os.environ,'TRACER_DB':str(space/'ledger.sqlite')},text=True)
            )['criterion_identity']
            scope={k:h[k] for k in ('id','revision','declaration_event_ref')}
            ref=scope['declaration_event_ref']
            correction=cli('send','--id','correction','--text','Private reviewers only.',
                           '--continue-ref',ref,'--backend',sys.executable,b)
            card={'criterion':scope,
                  'mistake':{'finish_event':first['capture']['finish_event'],'role':'assistant',
                             'id':first['reply_id'],'quote':first['text']},
                  'correction':{'finish_event':correction['capture']['finish_event'],'role':'user',
                                'id':'correction','quote':'Private reviewers only.'}}
            cat=tmp/'catalog.json'
            cat.write_text(json.dumps({'schema':'pre-reply/v2','cards':{'audience':card}}))
            final=cli('send','--id','successor','--text','Where should we send it?',
                      '--continue-ref',ref,'--catalog',cat,'--key','audience',
                      '--require-correction','--backend',sys.executable,b)
            self.assertEqual(final['text'],'Private reviewers only.')
            self.assertEqual(final['status'],'CAPTURED')
            self.assertEqual(final['pre_reply'],'SOURCE_VERIFIED')
            self.assertEqual(final['capture']['status'],'MATCH')
            self.assertEqual(cli('read','--id','successor')['text'],final['text'])
            replay=cli('send','--id','successor','--text','Do not send twice',
                       '--backend','nonexistent-backend')
            self.assertEqual(replay['status'],'ALREADY_PUBLISHED')
            self.assertEqual(replay['reply_id'],final['reply_id'])
            withheld=cli('send','--id','hold','--text','Different question',
                         '--criterion','Pick a public venue','--catalog',cat,'--key','audience',
                         '--require-correction','--backend','nonexistent-backend')
            self.assertEqual(withheld['status'],'HELD')
            self.assertEqual(cli('read','--id','hold')['status'],'NOT_PUBLISHED')
            legacy_paused_host(space)
            cli('send','--id','off','--text','Capture disabled','--backend',sys.executable,a)
            self.assertEqual(cli('read','--id','off')['status'],'NOT_PUBLISHED')
            self.assertEqual(cli('report')['turns'], {
                'first':'captured','correction':'captured','successor':'captured','hold':'gap'})
            with sqlite3.connect(space/'visible.sqlite') as con:
                self.assertEqual(con.execute('select count(*) from reply').fetchone()[0],3)

    def test_persistent_default_and_turn_override_do_not_leak_ids(self):
        with tempfile.TemporaryDirectory() as d:
            space=Path(d)/'host'
            def cli(*args):
                return json.loads(subprocess.check_output(
                    [sys.executable,'-B',str(ROOT/'local_chat_host.py'),
                     '--workspace',str(space),*map(str,args)],text=True))
            def send(id, *options):
                return cli('send','--id',id,'--text','Synthetic body',*options,
                           '--backend',sys.executable,'-c',
                           'import json;print(json.dumps({"text":"Synthetic reply","gate_ack":"NOT_NEEDED"}))')
            cli('init')
            self.assertEqual(cli('automation','status')['default'],'on')
            self.assertEqual(send('on-initial')['status'],'CAPTURED')
            before=(space/'ledger.sqlite').read_bytes()
            legacy_paused_host(space)
            self.assertEqual(send('off-default')['status'],'HELD')
            self.assertEqual(cli('read','--id','off-default')['status'],'NOT_PUBLISHED')
            self.assertEqual(before,(space/'ledger.sqlite').read_bytes())
            # An explicit enable-only compatibility argument cannot bypass the
            # paused state; migration requires the dedicated enable command.
            self.assertEqual(send('on-once','--automation','on')['status'],'HELD')
            self.assertEqual(cli('automation','status'),
                             {'default':'off','last_recorded_mode':'off'})
            self.assertEqual(send('still-off')['status'],'HELD')
            hold=send('off-required','--catalog',space/'irrelevant.json','--key','x',
                      '--require-correction')
            self.assertEqual(hold['status'],'HELD')
            self.assertEqual(cli('read','--id','off-required')['status'],'NOT_PUBLISHED')
            cli('automation','on')
            self.assertEqual(send('on-resumed')['status'],'CAPTURED')
            report=cli('report')
            self.assertEqual(report['turns'], {'on-initial':'captured','on-resumed':'captured'})
            self.assertEqual(report['mode_history'], ['on','off','on'])
            self.assertEqual(sorted(report['witness_epoch'].values()), [1,3])
            for path in (space/'ledger.sqlite',space/'witness'/'host.db'):
                for id in ('off-default','on-once','still-off','off-required'):
                    self.assertNotIn(id.encode(),path.read_bytes())

    def test_missing_mode_store_does_not_create_unapproved_capture(self):
        with tempfile.TemporaryDirectory() as d:
            space=Path(d)/'host'
            command=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(space)]
            def cli(*args):
                return json.loads(subprocess.check_output([*command,*args],text=True))
            cli('init')
            before=(space/'ledger.sqlite').read_bytes()
            (space/'witness'/'host.db').rename(space/'witness'/'host.away')
            output=cli('send','--id','unknown-mode','--text','Use ordinary chat',
                       '--backend',sys.executable,'-c','import json;print(json.dumps({"text":"Visible","gate_ack":"NOT_NEEDED"}))')
            self.assertEqual(output['automation'],'unknown')
            self.assertEqual(output['status'],'HELD')
            self.assertEqual(output['gate_check']['hold_reason'],'CAPTURE_MODE_UNVERIFIED')
            self.assertEqual(cli('read','--id','unknown-mode')['status'],'NOT_PUBLISHED')
            bypass=subprocess.run([*command,'send','--id','explicit-off','--text','Use ordinary chat',
                                   '--off','--backend-output','text','--backend','must-not-run'],capture_output=True)
            self.assertEqual(bypass.returncode,2)
            self.assertEqual(cli('read','--id','explicit-off')['status'],'NOT_PUBLISHED')
            self.assertEqual(before,(space/'ledger.sqlite').read_bytes())
            self.assertFalse((space/'witness'/'host.db').exists())


    def test_gate_ack_is_pre_send_and_separate_from_visible_reply(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            space = root/'host'
            backend = root/'backend.py'
            backend.write_text(
                'import json, sys\n'
                'p=json.load(sys.stdin)\n'
                'g=p["gate_check"]\n'
                'assert "current request" in g["instruction"]\n'
                'ack=sys.argv[1]\n'
                'if ack == "PLAIN": print("Plain reply", end="")\n'
                'elif ack == "CHECK_FRESH":\n'
                '    assert g["criterion"] is None and g["criterion_identity"] is None\n'
                '    print(json.dumps({"text":"New topic","gate_ack":"NOT_NEEDED"}))\n'
                'elif ack == "CHECK_SCOPE":\n'
                '    assert g["criterion"]["value"] == "Verify the substantive reply"\n'
                '    assert g["criterion_identity"]["declaration_event_ref"] == 2\n'
                '    print(json.dumps({"text":"Scoped draft","gate_ack":"NOT_NEEDED"}))\n'
                'else: print(json.dumps({"text":"Substantive draft","gate_ack":ack}))\n')
            def cli(*args):
                return json.loads(subprocess.check_output(
                    [sys.executable,'-B',str(ROOT/'local_chat_host.py'),
                     '--workspace',str(space),*map(str,args)],text=True))
            def send(id, ack, *opts):
                protocol = 'text' if ack == 'PLAIN' else 'ack-v1'
                return cli('send','--id',id,'--text','Request without hidden state',*opts,
                           '--backend-output',protocol,'--backend',sys.executable,backend,ack)

            cli('init')
            a = send('clean','NOT_NEEDED','--criterion','Verify the substantive reply')
            self.assertEqual(a['text'],'Substantive draft')
            self.assertEqual(a['gate_check']['gate_execution'],'NOT_RUN_BY_WRAPPER')
            r = cli('gate-status','--id','clean')
            self.assertEqual((r['receipt'],r['published_draft']),('RECORDED','MATCH'))
            self.assertEqual(send('scoped','CHECK_SCOPE','--continue-ref','2')['status'],'CAPTURED')
            self.assertEqual(send('fresh','CHECK_FRESH')['text'],'New topic')
            held = send('swap','NEEDED')
            self.assertEqual(held['status'],'HELD')
            self.assertEqual(held['gate_check']['hold_reason'],'ACTIVE_GATE_NEEDED')
            self.assertEqual(cli('read','--id','swap')['status'],'NOT_PUBLISHED')
            self.assertEqual(cli('gate-status','--id','swap')['published_draft'],'NOT_PUBLISHED')
            missing=send('legacy','PLAIN')
            self.assertEqual((missing['status'],missing['gate_check']['acknowledgment']),('HELD','MISSING'))
            self.assertEqual(cli('read','--id','legacy')['status'],'NOT_PUBLISHED')
            held_legacy=cli('held-draft','--id','legacy')
            self.assertEqual(held_legacy['text'],'Plain reply')
            resumed=cli('resume','--id','legacy','--draft-sha256',held_legacy['draft_sha256'],'--review-source','fixture-review')
            self.assertEqual(resumed['status'],'RESUMED')
            self.assertEqual(cli('read','--id','legacy')['text'],'Plain reply')
            self.assertEqual(cli('resume','--id','legacy','--draft-sha256',held_legacy['draft_sha256'],'--review-source','fixture-review')['reply_id'],resumed['reply_id'])
            bad=send('bad-label','not_needed')
            self.assertEqual((bad['status'],bad['gate_check']['acknowledgment']),('HELD','MISSING'))
            self.assertEqual(cli('read','--id','bad-label')['status'],'NOT_PUBLISHED')
            self.assertEqual(send('sensitive','PLAIN','--consequential')['status'],'HELD')
            self.assertEqual(cli('read','--id','sensitive')['status'],'NOT_PUBLISHED')
            self.assertEqual(send('after-hold','NOT_NEEDED')['status'],'CAPTURED')

            before = (space/'ledger.sqlite').read_bytes()
            legacy_paused_host(space)
            off = send('gate-off','PLAIN')
            self.assertEqual((off['status'],off['gate_check']['receipt']),('HELD','NOT_RECORDED'))
            self.assertEqual(off['gate_check']['hold_reason'],'AUTOMATION_SUSPENDED')
            self.assertEqual(cli('read','--id','gate-off')['status'],'NOT_PUBLISHED')
            self.assertEqual(cli('gate-status','--id','gate-off'),{'receipt':'NOT_RECORDED'})
            self.assertEqual(before,(space/'ledger.sqlite').read_bytes())
            self.assertNotIn(b'gate-off',(space/'witness'/'host.db').read_bytes())
            cli('automation','on')

            with sqlite3.connect(space/'visible.sqlite') as con:
                con.execute("UPDATE reply SET body=? WHERE request_id=?",('Edited later','clean'))
            self.assertEqual(cli('gate-status','--id','clean')['published_draft'],'MISMATCH')
            replay = cli('send','--id','clean','--backend','must-not-run')
            self.assertEqual(replay['status'],'ALREADY_PUBLISHED')
            self.assertEqual(replay['gate_check']['published_draft'],'MISMATCH')


    def test_no_off_toggle_and_legacy_suspension_cannot_bypass_gate(self):
        with tempfile.TemporaryDirectory() as d:
            space=Path(d)/'host'
            cmd=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(space)]
            def call(*args):
                return json.loads(subprocess.check_output([*cmd,*args],text=True))
            call('init')
            base=(space/'ledger.sqlite').read_bytes()
            witness=(space/'witness'/'host.db').read_bytes()
            for request, options in (('one',['--off']),('two',['--automation','off'])):
                result=subprocess.run([*cmd,'send','--id',request,'--text','Fixture',*options,
                                       '--backend','must-not-run'],capture_output=True)
                self.assertEqual(result.returncode,2)
                self.assertEqual(call('read','--id',request)['status'],'NOT_PUBLISHED')
                self.assertEqual(call('gate-status','--id',request),{'receipt':'NOT_RECORDED'})
            result=subprocess.run([*cmd,'automation','off'],capture_output=True)
            self.assertEqual(result.returncode,2)
            from local_chat_host import change_capture
            with self.assertRaises(ValueError): change_capture(space,default=False)
            with self.assertRaises(ValueError): change_capture(space,turn=False)
            self.assertEqual(call('automation','status')['default'],'on')
            self.assertEqual((space/'witness'/'host.db').read_bytes(),witness)
            legacy_paused_host(space)
            result=call('send','--id','three','--text','Fixture','--backend','must-not-run')
            self.assertEqual(result['gate_check']['hold_reason'],'AUTOMATION_SUSPENDED')
            self.assertEqual(call('read','--id','three')['status'],'NOT_PUBLISHED')
            self.assertEqual((space/'ledger.sqlite').read_bytes(),base)
            call('automation','on')
            result=call('send','--id','four','--text','Fixture','--backend',sys.executable,'-c',
                'import json;print(json.dumps({"text":"Acknowledged","gate_ack":"NOT_NEEDED"}))')
            self.assertEqual(result['status'],'CAPTURED')
            self.assertEqual(call('gate-status','--id','four')['published_draft'],'MATCH')

    def test_required_gate_receipt_write_failure_cannot_publish(self):
        with tempfile.TemporaryDirectory() as d:
            space=Path(d)/'host'
            cmd=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(space)]
            def call(*args):
                return json.loads(subprocess.check_output([*cmd,*args],text=True))
            call('init')
            fault="""import sqlite3,sys,local_chat_host as host
def fail(*args,**kwargs):
    raise sqlite3.OperationalError('fixture receipt write failure')
host.record_gate_ack=fail
sys.exit(host.main())
"""
            backend='import json;print(json.dumps({"text":"Draft","gate_ack":"NOT_NEEDED"}))'
            result=json.loads(subprocess.check_output([sys.executable,'-B','-c',fault,
                        '--workspace',str(space),'send','--id','fault','--text','Fixture',
                        '--backend',sys.executable,'-c',backend],cwd=ROOT,text=True))
            self.assertEqual(result['status'],'HELD')
            self.assertEqual(result['gate_check']['hold_reason'],'ACK_RECEIPT_UNAVAILABLE')
            self.assertEqual(call('read','--id','fault')['status'],'NOT_PUBLISHED')
            self.assertEqual(call('gate-status','--id','fault')['receipt'],'NOT_RECORDED')
            # A silent no-op writer is also rejected by readback, not presumed committed.
            noop=fault.replace("raise sqlite3.OperationalError('fixture receipt write failure')", "return None")
            result=json.loads(subprocess.check_output([sys.executable,'-B','-c',noop,
                        '--workspace',str(space),'send','--id','noop','--text','Fixture',
                        '--backend',sys.executable,'-c',backend],cwd=ROOT,text=True))
            self.assertEqual((result['status'],result['gate_check']['hold_reason']),
                             ('HELD','ACK_RECEIPT_UNAVAILABLE'))
            self.assertEqual(call('read','--id','noop')['status'],'NOT_PUBLISHED')
            good=call('send','--id','good','--text','Fixture','--backend',sys.executable,'-c',backend)
            self.assertEqual(good['status'],'CAPTURED')
            ack=call('gate-status','--id','good')
            visible=call('read','--id','good')
            self.assertEqual((ack['receipt'],ack['published_draft']),('RECORDED','MATCH'))
            self.assertLessEqual(ack['acknowledged_at'],visible['sent_at'])

    def test_missing_ack_hold_survives_interruption_and_review(self):
        with tempfile.TemporaryDirectory() as d:
            space=Path(d)/'host'
            cmd=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(space)]
            def call(*args,code=0):
                result=subprocess.run([*cmd,*args],text=True,capture_output=True)
                self.assertEqual(result.returncode,code,result.stderr)
                return json.loads(result.stdout or result.stderr)
            call('init')
            fault="""import os,sys,local_chat_host as host
original=host.record_gate_ack
def crash(*args,**kwargs):
    original(*args,**kwargs)
    os._exit(73)
host.record_gate_ack=crash
sys.exit(host.main())
"""
            result=subprocess.run([sys.executable,'-B','-c',fault,'--workspace',str(space),
                'send','--id','held-missing','--text','Fixture','--backend',sys.executable,'-c',
                'import json;print(json.dumps({"text":"Unacknowledged draft"}))'],cwd=ROOT)
            self.assertEqual(result.returncode,73)
            self.assertEqual(call('read','--id','held-missing')['status'],'NOT_PUBLISHED')
            held=call('held-draft','--id','held-missing')
            self.assertEqual(held['text'],'Unacknowledged draft')
            self.assertEqual(call('resume','--id','held-missing','--draft-sha256','0'*64,
                                  '--review-source','fixture',code=1)['status'],'RESUME_BLOCKED')
            resumed=call('resume','--id','held-missing','--draft-sha256',held['draft_sha256'],
                         '--review-source','fixture-review')
            self.assertEqual(resumed['status'],'RESUMED')
            self.assertEqual(resumed['restart_recovery']['status'],'PARKED_INTERRUPTED_GATE_HOLD')
            self.assertEqual(call('gate-status','--id','held-missing')['acknowledgment'],'MISSING')
            self.assertEqual(call('read','--id','held-missing')['text'],'Unacknowledged draft')
            repeated=call('resume','--id','held-missing','--draft-sha256',held['draft_sha256'],
                          '--review-source','fixture-review')
            self.assertEqual(repeated['reply_id'],resumed['reply_id'])

    def test_same_request_resume_binds_exact_reviewed_draft_once(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); space=root/'host'
            cmd=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(space)]
            def run(*args,ok=True):
                r=subprocess.run([*cmd,*args],text=True,capture_output=True)
                self.assertEqual(r.returncode,0 if ok else 1,r.stderr)
                return json.loads(r.stdout if ok else r.stderr)
            def send(id,ack,*options):
                source='import json,sys; json.load(sys.stdin); print(json.dumps({"text":"Draft "+sys.argv[1],"gate_ack":sys.argv[2]}))'
                return run('send','--id',id,'--text','Check the final reply',*options,
                           '--backend-output','ack-v1','--backend',sys.executable,'-c',source,id,ack)
            def resume(id,sha,ref='review:1',ok=True):
                return run('resume','--id',id,'--draft-sha256',sha,'--review-source',ref,ok=ok)
            run('init')
            held=send('same','NEEDED','--criterion','Verify the substantive reply')
            self.assertEqual(held['status'],'HELD')
            self.assertNotIn('text',held)
            host_ack=run('gate-status','--id','same')
            from datetime import datetime, timezone
            self.assertEqual(datetime.fromisoformat(host_ack['acknowledged_at']).tzinfo,timezone.utc)
            self.assertGreaterEqual(host_ack['handler_to_ack_ns'],host_ack['backend_ns'])
            self.assertGreater(host_ack['backend_ns'],0)
            draft=run('held-draft','--id','same')
            self.assertEqual(draft['text'],'Draft same')
            self.assertEqual(run('read','--id','same')['status'],'NOT_PUBLISHED')
            self.assertEqual(resume('same','0'*64,ok=False)['status'],'RESUME_BLOCKED')
            legacy_paused_host(space)
            self.assertEqual(resume('same',draft['draft_sha256'],ok=False)['status'],'RESUME_BLOCKED')
            run('automation','on')
            # An unrelated turn can complete while the first is held.
            self.assertEqual(send('other','NOT_NEEDED')['status'],'CAPTURED')
            saved=resume('same',draft['draft_sha256'])
            self.assertEqual((saved['status'],saved['capture']),('RESUMED','RETROSPECTIVE'))
            read=run('read','--id','same')
            self.assertEqual((read['request_id'],read['text']),('same','Draft same'))
            ack=run('gate-status','--id','same')
            self.assertEqual((ack['acknowledgment'],ack['published_draft']),('NEEDED','MATCH'))
            self.assertGreaterEqual(ack['review']['resume_to_publish_attempt_ns'],0)
            self.assertEqual(ack['gate_execution'],'NOT_RUN_BY_WRAPPER')
            retry=resume('same',draft['draft_sha256'])
            self.assertEqual(retry['status'],'ALREADY_RESUMED')
            self.assertEqual(retry['reply_id'],saved['reply_id'])
            self.assertEqual(retry['retrospective_ref'],saved['retrospective_ref'])
            self.assertEqual(resume('same',draft['draft_sha256'],'review:2',ok=False)['status'],'RESUME_BLOCKED')
            with sqlite3.connect(space/'ledger.sqlite') as con:
                events=[json.loads(b) for b, in con.execute('select body from events order by seq')]
            original=[e for e in events if e['kind'] in ('abort','finish') and e['turn']==1]
            self.assertEqual([e['kind'] for e in original],['abort'])
            from turn_collector import snapshot
            self.assertEqual(snapshot(space/'ledger.sqlite','same')['steps']['recovery']['status'],
                             'LOCAL_RESUME_RECORDED')
            # If inspected later, the app-level reply can diverge from its original draft.
            with sqlite3.connect(space/'visible.sqlite') as con:
                self.assertEqual(con.execute('SELECT count(*) FROM reply').fetchone()[0],2)
                con.execute('UPDATE reply SET body=? WHERE request_id=?',('Different reply','same'))
            self.assertEqual(resume('same',draft['draft_sha256'],ok=False)['status'],'RESUME_BLOCKED')

            # A wrong original draft may be replaced only with exact reviewed bytes.
            send('replace','NEEDED')
            old=run('held-draft','--id','replace')
            corrected=root/'reviewed.txt'
            corrected.write_text('Verified substantive reply.')
            from local_chat_host import draft_hash
            cmdline=('resume','--id','replace','--draft-sha256',old['draft_sha256'],
                     '--review-source','review:replacement','--reviewed-draft',str(corrected),
                     '--reviewed-sha256',draft_hash(corrected.read_text()))
            corrected.write_text('Edited after review.')
            self.assertEqual(run(*cmdline,ok=False)['status'],'RESUME_BLOCKED')
            self.assertEqual(run('read','--id','replace')['status'],'NOT_PUBLISHED')
            corrected.write_text('Verified substantive reply.')
            self.assertEqual(run(*cmdline)['text'],corrected.read_text())
            self.assertEqual(run(*cmdline)['status'],'ALREADY_RESUMED')
            verification=run('gate-status','--id','replace')
            self.assertEqual(verification['published_draft'],'MISMATCH')
            self.assertEqual(verification['reviewed_draft'],'MATCH')
            # An acknowledged publication is never resent or used to recreate a missing ledger.
            ledger=space/'ledger.sqlite'
            ledger.rename(space/'ledger.away')
            repeated=run(*cmdline)
            self.assertEqual((repeated['status'],repeated['capture']),('ALREADY_RESUMED','UNVERIFIED'))
            self.assertFalse(ledger.exists())
            (space/'ledger.away').rename(ledger)
            self.assertEqual(run(*cmdline)['capture'],'RETROSPECTIVE')

    def test_old_ack_row_stays_unknown_and_nonresumable(self):
        with tempfile.TemporaryDirectory() as d:
            space=Path(d)/'host'
            cmd=[sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(space)]
            def run(*args,ok=True):
                r=subprocess.run([*cmd,*args],text=True,capture_output=True)
                self.assertEqual(r.returncode,0 if ok else 1,r.stderr)
                return json.loads(r.stdout if ok else r.stderr)
            run('init')
            from local_chat_host import ACK_SCHEMA
            with sqlite3.connect(space/'witness'/'host.db') as con:
                con.execute('INSERT INTO seen(id,epoch) VALUES (?,?)',('old',1))
                con.execute(ACK_SCHEMA)
                con.execute('INSERT INTO gate_ack VALUES (?,?,?,?)',
                            ('old','NEEDED','a'*64,'ACTIVE_GATE_NEEDED'))
            self.assertIsNone(run('gate-status','--id','old')['acknowledged_at'])
            self.assertEqual(run('held-draft','--id','old',ok=False)['status'],'RESUME_BLOCKED')
            routine=run('send','--id','new','--text','Routine','--backend',
                        sys.executable,'-c','import json;print(json.dumps({"text":"Plain reply","gate_ack":"NOT_NEEDED"}))')
            self.assertEqual(routine['status'],'CAPTURED')
            self.assertIsNone(run('gate-status','--id','old')['backend_ns'])
            self.assertIsNotNone(run('gate-status','--id','new')['acknowledged_at'])


class BackendOutputTest(unittest.TestCase):
    """Exercise each CLI transition in a fresh process with a private synthetic host."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.space = Path(tmp.name)/'host'
        self.calls = self.space/'invocations'
        self.run_host('init')

    def run_host(self, *args, code=0, patch=None):
        cmd = ['-c', 'import local_chat_host as h, os, sys\n' + patch + '\nsys.exit(h.main())'] if patch else ['local_chat_host.py']
        r = subprocess.run([sys.executable, '-B', *cmd, '--workspace', self.space, *args],
                           cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, code, r.stderr)
        if code in (0, 1):
            return json.loads(r.stderr if code else r.stdout)

    def send(self, key, raw, **kw):
        backend = ('import sys; from pathlib import Path; data=sys.stdin.buffer.read(); '
                   'open(sys.argv[1],"ab").write(b"x"); Path(sys.argv[2]).write_bytes(data); '
                   'sys.stdout.buffer.write(bytes.fromhex(sys.argv[3]))')
        return self.run_host('send', '--id', key, '--text', 'fixture', '--token-encoding', 'offline-test',
                             '--backend', sys.executable, '-c', backend, self.calls,
                             self.space/(key+'.stdin'), raw.hex(), **kw)

    def rows(self, name, sql, *args):
        from contextlib import closing
        with closing(sqlite3.connect((self.space/name).as_uri()+'?mode=ro', uri=True)) as db:
            return db.execute(sql, args).fetchall()

    def check_output(self, key, raw):
        import hashlib
        def sha(data):
            return hashlib.sha256(data).hexdigest()
        evidence = self.run_host('gate-status', '--id', key)['backend']
        stored, invocation = self.rows('witness/host.db',
            'SELECT stdout,invocation_id FROM backend_output WHERE request_id=?', key)[0]
        self.assertEqual((stored, invocation), (raw, evidence['invocation_id']))
        self.assertEqual((evidence['bytes'], evidence['stdout_sha256']), (len(raw), sha(raw)))
        self.assertEqual(evidence['input_sha256'], sha((self.space/(key+'.stdin')).read_bytes()))
        prep = self.rows('ledger.sqlite', 'SELECT CAST(body AS BLOB) FROM events WHERE seq=?',
                         evidence['preparation_ref'])[0][0]
        self.assertEqual(sha(prep), evidence['preparation_sha256'])
        self.assertEqual(json.loads(prep)['packet']['context'][0]['id'], key)
        init = self.rows('ledger.sqlite', 'SELECT CAST(body AS BLOB) FROM events WHERE seq=1')[0][0]
        self.assertEqual(sha(init), evidence['ledger_lineage'])
        return evidence

    def reject_abort(self, key, raw):
        from contextlib import closing
        ledger = self.space/'ledger.sqlite'
        with closing(sqlite3.connect(ledger)) as con, con:
            con.execute("""CREATE TRIGGER reject_abort BEFORE INSERT ON events
                WHEN json_extract(NEW.body,'$.kind')='abort'
                BEGIN SELECT RAISE(ABORT,'abort rejected'); END""")
        result = self.send(key,raw,code=1 if key=='invalid' else 0)
        with closing(sqlite3.connect(ledger)) as con, con:
            con.execute('DROP TRIGGER reject_abort')
        self.assertEqual(self.rows('ledger.sqlite',"SELECT json_extract(body,'$.kind') FROM events ORDER BY seq"),
                         [('init',),('begin',)])
        self.assertEqual(self.rows('witness/host.db','SELECT id,settled FROM seen'),[(key,0)])
        self.assertIsNone(self.check_output(key,raw)['attempted_reply_id'])
        self.assertEqual(self.run_host('read','--id',key)['status'],'NOT_PUBLISHED')
        return result

    def test_failed_rejection_abort_leaves_restart_path(self):
        blocked = self.reject_abort('invalid',b'{"text":null}')
        self.assertEqual(blocked['status'],'OUTPUT_BLOCKED')
        result = self.send('next',b'{"text":"next","gate_ack":"NOT_NEEDED"}')
        self.assertEqual(result['status'],'CAPTURED')
        self.assertEqual(result['restart_recovery']['status'],'PARKED_INTERRUPTED_UNPUBLISHED')
        self.assertEqual(self.rows('visible.sqlite','SELECT request_id,body FROM reply'),[('next','next')])
        self.assertEqual(self.rows('witness/host.db','SELECT id,settled FROM seen ORDER BY id'),
                         [('invalid',1),('next',1)])
        self.assertEqual(self.calls.read_bytes(),b'xx')

    def test_failed_hold_abort_then_review_only_once(self):
        raw = b'{"text":"one","gate_ack":"NEEDED","gate_ack":"NOT_NEEDED"}'
        held = self.reject_abort('held',raw)
        self.assertEqual(held['gate_check']['acknowledgment'],'MISSING')
        draft = self.run_host('held-draft','--id','held')
        self.assertEqual(draft['text'],'one')
        cmd = ('resume','--id','held','--draft-sha256',draft['draft_sha256'],'--review-source','approved')
        first = self.run_host(*cmd)
        again = self.run_host(*cmd)
        self.assertEqual(first['restart_recovery']['status'],'PARKED_INTERRUPTED_GATE_HOLD')
        self.assertEqual(first['capture'],'RETROSPECTIVE')
        self.assertEqual(first['retrospective_ref'],again['retrospective_ref'])
        self.assertEqual(again['reply_id'],first['reply_id'])
        self.assertEqual(self.run_host('read','--id','held')['reply_id'],first['reply_id'])
        self.assertEqual(self.rows('visible.sqlite','SELECT reply_id,body FROM reply'),[(first['reply_id'],'one')])
        self.assertEqual(self.rows('witness/host.db','SELECT settled FROM seen'),[(1,)])
        self.assertEqual(self.calls.read_bytes(),b'x')
        events = [json.loads(r[0]) for r in self.rows('ledger.sqlite','SELECT body FROM events ORDER BY seq')]
        self.assertEqual([e['kind'] for e in events],['init','begin','abort','action_start','action_result'])
        self.assertEqual(events[3]['action']['arguments']['hold_ref'],3)
        window = self.run_host('coverage','--first','held','--last','held')
        self.assertEqual(window['turn_window_coverage'],{'eligible':1,'matches':0})
        self.assertEqual(window['owned_capture_outcomes']['RECOVERED_LATER'],1)

    def test_settlement_uses_committed_turn_despite_lost_or_false_ack(self):
        raw = b'{"text":null}'
        self.send('committed',raw,code=1,patch="""
cli=h.ChatHooks._cli
def lost(self, command, *args):
    result=cli(self, command, *args)
    if command=='abort': raise OSError('lost acknowledgment')
    return result
h.ChatHooks._cli=lost""")
        self.send('pending',raw,code=1,patch="""
cli=h.ChatHooks._cli
h.ChatHooks._cli=lambda self,cmd,*args: {} if cmd=='abort' else cli(self,cmd,*args)""")
        self.assertEqual(self.rows('witness/host.db','SELECT id,settled FROM seen ORDER BY id'),
                         [('committed',1),('pending',0)])
        self.assertEqual(self.rows('ledger.sqlite',"SELECT json_extract(body,'$.turn') FROM events "
                                   "WHERE json_extract(body,'$.kind')='abort'"),[(1,)])
        self.assertEqual(self.send('next',b'{"text":"next","gate_ack":"NOT_NEEDED"}')['status'],'CAPTURED')

    def test_unambiguous_usage_cannot_change_gate(self):
        from token_accounting import read_host
        for ack in ('NOT_NEEDED','NEEDED'):
            for label,suffix,status in (
                    ('absent','','NOT_REPORTED'),
                    ('valid',',"usage":{"output_tokens":3,"total_tokens":3}','ADAPTER_REPORTED'),
                    ('inconsistent',',"usage":{"output_tokens":3,"total_tokens":2}','INVALID_REPORT'),
                    ('null',',"usage":null','INVALID_REPORT')):
                key = label+'-'+ack
                raw = ('{"text":"12","gate_ack":"'+ack+'"'+suffix+'}').encode()
                result = self.send(key,raw)
                self.assertEqual(result['gate_check']['acknowledgment'],ack)
                rec = read_host(self.space)['invocations'][-1]
                self.assertEqual(rec['request_id'],key)
                self.assertEqual(rec['provider_usage']['status'],status)
                if ack=='NOT_NEEDED':
                    self.assertEqual(result['status'],'CAPTURED')
                    self.assertEqual(self.send(key,raw)['reply_id'],result['reply_id'])
                else:
                    self.assertEqual(result['status'],'HELD')
                    self.assertEqual(result['gate_check']['hold_reason'],'ACTIVE_GATE_NEEDED')
        self.assertEqual(self.calls.read_bytes(),b'x'*8)
        self.assertEqual(self.rows('visible.sqlite','SELECT count(*) FROM reply'),[(4,)])
        group, = read_host(self.space)['by_mode_and_encoding']
        self.assertEqual(group['provider_usage'],{k:{'known_total':6,'reported_invocations':2}
                                                 for k in ('output_tokens','total_tokens')})

    def test_duplicate_orders_nested_and_usage(self):
        from token_accounting import read_host
        for index, fields in enumerate((
                '"gate_ack":"NEEDED","gate_ack":"NOT_NEEDED"',
                '"gate_ack":"NOT_NEEDED","gate_ack":"NEEDED"',
                '"gate_ack":"NOT_NEEDED","gate_\\u0061ck":"NOT_NEEDED"',
                '"gate_ack":"NOT_NEEDED","extra":[{"a":0,"a":1}]',
                '"gate_ack":"NOT_NEEDED","usage":{"total_tokens":7,"total_tokens":21}',
                '"gate_ack":"NOT_NEEDED","usage":{"input_tokens":3},"usage":{"input_tokens":9}')):
            key = str(index)
            raw = ('{"text":"  exact\\r\\nλ  ",'+fields+'}\r\n').encode()
            result = self.send(key, raw)
            self.assertEqual((result['status'], result['gate_check']['acknowledgment']), ('HELD','MISSING'))
            self.assertNotIn('exact', json.dumps(result))
            evidence = self.check_output(key, raw)
            self.assertEqual(evidence['protocol'], 'DUPLICATE_KEY')
            self.assertIsNone(evidence['attempted_reply_id'])
            self.assertEqual(self.run_host('held-draft','--id',key)['text'], '  exact\r\nλ  ')
        self.assertEqual(self.rows('visible.sqlite','SELECT * FROM reply'), [])
        report = read_host(self.space)
        self.assertEqual(len(report['invocations']), 6)
        for record in report['invocations']:
            self.assertEqual(record['backend_state'], 'RETURNED')
            self.assertEqual(record['protocol'], 'DUPLICATE_KEY')
            self.assertIsNone(record['backend_output']['tokens'])
            self.assertNotEqual(record['provider_usage']['status'], 'ADAPTER_REPORTED')
        self.assertEqual(report['by_mode_and_encoding'][0]['provider_usage'], {})

    def test_no_selection_or_retry_without_a_unique_draft(self):
        for i, (raw, reason) in enumerate((
                (b'{"text":"secret1","text":"secret2","gate_ack":"NOT_NEEDED"}','AMBIGUOUS_TEXT'),
                (b'{"text":"secret2","text":"secret1","gate_ack":"NOT_NEEDED"}','AMBIGUOUS_TEXT'),
                (b'{"text":"secret","gate_ack":"NOT_NEEDED"}{}','MALFORMED_JSON'),
                (b'{"text":"secret","gate_ack":"NOT_NEEDED","meta":NaN}','MALFORMED_JSON'),
                (b'{"text":"secret","gate_ack":"NOT_NEEDED","extra":1e999}','MALFORMED_JSON'),
                (b'{"text":"secret\\ud800","gate_ack":"NOT_NEEDED"}','MALFORMED_JSON'),
                (b'\xffsecret\r\n','INVALID_UTF8'),
                (b'','MALFORMED_JSON'))):
            key = str(i)
            failure = self.send(key, raw, code=1)
            self.assertEqual((failure['status'],failure['gate_check']['hold_reason']),('OUTPUT_BLOCKED',reason))
            self.assertNotIn('secret', json.dumps(failure))
            self.assertEqual(self.check_output(key, raw)['protocol'], reason)
            self.assertEqual(self.run_host('held-draft','--id',key,code=1)['status'],'RESUME_BLOCKED')
        self.send('0', b'{"text":"second","gate_ack":"NOT_NEEDED"}', code=1)
        self.assertEqual(self.calls.read_bytes(), b'x'*8)
        self.assertEqual(self.rows('visible.sqlite','SELECT * FROM reply'), [])
        self.assertEqual(self.rows('ledger.sqlite',"SELECT count(*) FROM events WHERE json_extract(body,'$.kind')='abort'"),[(8,)])

    def test_restart_ambiguous_ack_reviewed_replacement_and_interrupted_readback(self):
        from local_chat_host import draft_hash
        raw = b'{"text":"draft\\r\\n","gate_ack":"NEEDED","gate_ack":"NOT_NEEDED"}'
        self.send('held',raw,code=71,patch="""
save=h.record_gate_ack
def stop(*args, **kwargs):
    save(*args, **kwargs)
    os._exit(71)
h.record_gate_ack=stop""")
        original = self.run_host('held-draft','--id','held')
        self.assertEqual(original['draft_sha256'], draft_hash('draft\r\n'))
        approved = '  reviewed λ\r\n'
        file = self.space/'approved'
        cmd = ('resume','--id','held','--review-source','attested','--draft-sha256',
               original['draft_sha256'],'--reviewed-draft',file,'--reviewed-sha256',draft_hash(approved))
        file.write_bytes(approved.strip().encode())
        self.assertEqual(self.run_host(*cmd,code=1)['status'],'RESUME_BLOCKED')
        self.assertEqual(self.run_host('read','--id','held')['status'],'NOT_PUBLISHED')
        file.write_bytes(approved.encode())
        self.run_host(*cmd,code=72,patch='h.bind_resume=lambda *a: os._exit(72)')
        read = self.run_host('read','--id','held')
        self.assertEqual(read['text'], approved)
        first = self.run_host(*cmd)
        repeated = self.run_host(*cmd)
        self.assertEqual(first['status'],'ALREADY_RESUMED')
        self.assertEqual(first['capture'],'RETROSPECTIVE')
        self.assertEqual(first['retrospective_ref'], repeated['retrospective_ref'])
        self.assertEqual(first['reply_id'],read['reply_id'])
        self.assertEqual(repeated['reply_id'],read['reply_id'])
        self.assertEqual(self.check_output('held',raw)['attempted_reply_id'],read['reply_id'])
        self.assertEqual(self.calls.read_bytes(),b'x')
        self.assertEqual(self.rows('visible.sqlite','SELECT reply_id,body FROM reply'),[(read['reply_id'],approved)])
        events = [dict(json.loads(body), seq=seq) for seq,body in
                  self.rows('ledger.sqlite','SELECT seq,body FROM events ORDER BY seq')]
        self.assertEqual([e['kind'] for e in events], ['init','begin','abort','action_start','action_result'])
        self.assertEqual(events[3]['action']['arguments']['hold_ref'],events[2]['seq'])
        self.assertEqual(events[3]['action']['arguments']['released_sha256'],draft_hash(approved))
        self.assertEqual(events[4]['action']['result']['visible_text'],approved)
        coverage = self.run_host('coverage','--first','held','--last','held')
        self.assertEqual(coverage['turn_window_coverage'],{'matches':0,'eligible':1})
        self.assertEqual(coverage['owned_capture_outcomes']['RECOVERED_LATER'],1)

    def test_measurement_failure_and_unavailable_receipts(self):
        from token_accounting import read_host
        raw = b'{"text":"private","gate_ack":"NOT_NEEDED","gate_ack":"NEEDED"}'
        failed = self.send('count',raw,patch='h.Meter.count=lambda *a: 1/0')
        self.assertEqual(failed['status'],'HELD')
        evidence = self.check_output('count',raw)
        rec = read_host(self.space)['invocations'][0]
        self.assertEqual(rec['invocation_id'],evidence['invocation_id'])
        self.assertEqual(rec['backend_output']['measurement'],'COUNTER_FAILED')
        self.assertEqual(rec['backend_output']['bytes'],len(raw))
        self.assertIsNone(rec['backend_output']['tokens'])
        offline = self.send('offline',raw,patch='h.store_host_receipt=lambda *a: 1/0')
        self.assertEqual(offline['token_accounting'],'UNAVAILABLE')
        self.assertEqual(read_host(self.space)['capture_on_without_observation'],1)
        self.check_output('offline',raw)
        hold = self.run_host('held-draft','--id','offline')
        cmd = ('resume','--id','offline','--review-source','fixture','--draft-sha256',hold['draft_sha256'])
        saved = self.run_host(*cmd)
        self.assertEqual(self.run_host(*cmd)['reply_id'],saved['reply_id'])
        self.assertEqual(self.run_host('read','--id','offline')['text'],'private')
        self.assertEqual(self.calls.read_bytes(), b'xx')

    def test_uncertain_attempt_and_changed_evidence_cannot_release(self):
        for key in ('attempt','changed'):
            raw = b'{"text":"draft","gate_ack":"NEEDED"}'
            self.send(key,raw)
            hold = self.run_host('held-draft','--id',key)
            cmd = ('resume','--id',key,'--review-source','fixture','--draft-sha256',hold['draft_sha256'])
            if key=='attempt':
                self.run_host(*cmd,code=73,patch="""
mark=h.mark_attempt
def stop(*args):
    mark(*args)
    os._exit(73)
h.mark_attempt=stop""")
                self.assertTrue(self.check_output(key,raw)['attempted_reply_id'])
            else:
                with sqlite3.connect(self.space/'witness/host.db') as db:
                    db.execute("UPDATE backend_output SET stdout=? WHERE request_id=?", (b'different',key))
            self.assertEqual(self.run_host(*cmd,code=1)['status'],'RESUME_BLOCKED')
            self.assertEqual(self.run_host('read','--id',key)['status'],'NOT_PUBLISHED')
        self.assertEqual(self.calls.read_bytes(), b'xx')

    def test_evidence_required_but_accounting_optional(self):
        raw = b'{"text":"answer","gate_ack":"NOT_NEEDED"}'
        blocked = self.send('failed',raw,code=1,patch="""
def fail(*a):
    raise OSError()
h.preserve_output=fail""")
        self.assertEqual(blocked['gate_check']['hold_reason'],'OUTPUT_EVIDENCE_UNAVAILABLE')
        self.assertEqual(self.run_host('read','--id','failed')['status'],'NOT_PUBLISHED')
        success = self.send('ok',raw,patch='h.Meter=lambda *a: 1/0')
        self.assertEqual(success['token_accounting'],'UNAVAILABLE')
        self.assertEqual(self.check_output('ok',raw)['attempted_reply_id'],success['reply_id'])
        self.assertEqual(self.run_host('read','--id','ok')['text'],'answer')

    def test_exit_during_optional_measurement_preserves_reviewable_draft(self):
        raw = b'{"text":"draft","gate_ack":"NOT_NEEDED","gate_ack":"NEEDED"}'
        self.send('held',raw,code=74,patch="""
store=h.store_host_receipt
def stop(path, receipt):
    if receipt['backend_state']=='RETURNED':
        os._exit(74)
    store(path,receipt)
h.store_host_receipt=stop""")
        self.assertIsNone(self.check_output('held',raw)['attempted_reply_id'])
        held = self.run_host('held-draft','--id','held')
        saved = self.run_host('resume','--id','held','--draft-sha256',held['draft_sha256'],
                              '--review-source','reviewed')
        self.assertEqual(saved['restart_recovery']['status'],'PARKED_INTERRUPTED_GATE_HOLD')
        self.assertEqual(self.run_host('read','--id','held')['text'],'draft')
        self.assertEqual(self.calls.read_bytes(), b'x')


if __name__ == '__main__':
    unittest.main()
