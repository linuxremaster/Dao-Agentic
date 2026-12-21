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


class HostTest(unittest.TestCase):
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
            a.write_text('print("Public / wrong recipient", end="")\n')
            b=tmp/'backend_b.py'
            b.write_text('import json,sys\nx=json.load(sys.stdin)\n'
                         'print(x["correction"]["correction"]["quote"] '
                         'if x["correction"] else "No verified correction",end="")\n')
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
            cli('send','--id','off','--text','Capture disabled','--off','--backend',sys.executable,a)
            self.assertEqual(cli('read','--id','off')['status'],'PUBLISHED')
            self.assertEqual(cli('report')['turns'], {
                'first':'captured','correction':'captured','successor':'captured','hold':'gap'})
            with sqlite3.connect(space/'visible.sqlite') as con:
                self.assertEqual(con.execute('select count(*) from reply').fetchone()[0],4)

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
                           'print("Synthetic reply",end="")')
            cli('init')
            self.assertEqual(cli('automation','status')['default'],'on')
            self.assertEqual(send('on-initial')['status'],'CAPTURED')
            before=(space/'ledger.sqlite').read_bytes()
            self.assertEqual(send('off-once','--automation','off')['status'],'OFF')
            self.assertEqual(cli('automation','status'),
                             {'default':'on','last_recorded_mode':'on'})
            self.assertEqual(before,(space/'ledger.sqlite').read_bytes())
            self.assertEqual(cli('automation','off')['default'],'off')
            self.assertEqual(send('off-default')['status'],'OFF')
            self.assertEqual(before,(space/'ledger.sqlite').read_bytes())
            self.assertEqual(send('on-once','--automation','on')['status'],'CAPTURED')
            self.assertEqual(cli('automation','status'),
                             {'default':'off','last_recorded_mode':'off'})
            self.assertEqual(send('still-off')['status'],'OFF')
            hold=send('off-required','--catalog',space/'irrelevant.json','--key','x',
                      '--require-correction')
            self.assertEqual(hold['status'],'HELD')
            self.assertEqual(cli('read','--id','off-required')['status'],'NOT_PUBLISHED')
            cli('automation','on')
            self.assertEqual(send('on-resumed')['status'],'CAPTURED')
            report=cli('report')
            self.assertEqual(report['turns'], {'on-initial':'captured','on-once':'captured',
                                               'on-resumed':'captured'})
            self.assertEqual(report['mode_history'], ['on','off','on','off','on','off','on'])
            self.assertEqual(sorted(report['witness_epoch'].values()), [1,5,7])
            # No off IDs in either evidence store; the app's visible store is separate.
            for path in (space/'ledger.sqlite',space/'witness'/'host.db'):
                for id in ('off-once','off-default','still-off','off-required'):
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
                       '--backend',sys.executable,'-c','print("Visible",end="")')
            self.assertEqual(output['automation'],'unknown')
            self.assertEqual(output['status'],'UNKNOWN_WITNESS')
            self.assertEqual(cli('read','--id','unknown-mode')['text'],'Visible')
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
            self.assertEqual(send('legacy','PLAIN')['gate_check']['acknowledgment'],'MISSING')
            self.assertEqual(cli('read','--id','legacy')['text'],'Plain reply')
            self.assertEqual(send('bad-label','not_needed')['gate_check']['acknowledgment'],'MISSING')
            self.assertEqual(send('sensitive','PLAIN','--consequential')['status'],'HELD')
            self.assertEqual(cli('read','--id','sensitive')['status'],'NOT_PUBLISHED')
            self.assertEqual(send('after-hold','NOT_NEEDED')['status'],'CAPTURED')

            before = (space/'ledger.sqlite').read_bytes()
            off = send('gate-off','NOT_NEEDED','--off')
            self.assertEqual((off['status'],off['gate_check']['receipt']),('OFF','NOT_RECORDED'))
            self.assertEqual(cli('gate-status','--id','gate-off'),{'receipt':'NOT_RECORDED'})
            self.assertEqual(before,(space/'ledger.sqlite').read_bytes())
            self.assertNotIn(b'gate-off',(space/'witness'/'host.db').read_bytes())

            with sqlite3.connect(space/'visible.sqlite') as con:
                con.execute("UPDATE reply SET body=? WHERE request_id=?",('Edited later','clean'))
            self.assertEqual(cli('gate-status','--id','clean')['published_draft'],'MISMATCH')
            replay = cli('send','--id','clean','--backend','must-not-run')
            self.assertEqual(replay['status'],'ALREADY_PUBLISHED')
            self.assertEqual(replay['gate_check']['published_draft'],'MISMATCH')


if __name__ == '__main__':
    unittest.main()
