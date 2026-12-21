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


if __name__ == '__main__':
    unittest.main()
