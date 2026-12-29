"""Verify the package in isolation after an extractor strips execute bits."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent

class FirstRun(unittest.TestCase):
    def test_mode_stripped_install_and_owned_host(self):
        import install
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            src=base/'package'
            src.mkdir()
            install.copy_base(ROOT,src)
            install.write_inventory(src)
            (src/'tracer').chmod(0o600)
            self.assertFalse(os.access(src/'tracer',os.X_OK))
            dst=base/'installed'
            subprocess.run([sys.executable,'-B',str(src/'install.py'),'install',
                            '--destination',str(dst)],check=True,capture_output=True,text=True)
            self.assertFalse(os.access(src/'tracer',os.X_OK))
            self.assertTrue(os.access(dst/'tracer',os.X_OK))
            checkpoint=Path('runtime/integrations/recovery_checkpoint')
            for guide in ('START_HERE.md','USER_MANUAL.md'):
                for note in ('AGENTS.md','README.md'):
                    self.assertIn(str(checkpoint/note),(dst/guide).read_text())
                    self.assertTrue((dst/checkpoint/note).is_file())
            current=json.loads(subprocess.check_output(
                [sys.executable,'-B',dst/checkpoint/'checkpoint.py','--db','state/operational.sqlite',
                 '--receipts','evidence/checkpoint-receipts','status'],cwd=dst,text=True))
            self.assertEqual(current['next_milestone'],10)
            self.assertIsNone(current['due_milestone'])
            view=json.loads(subprocess.check_output([str(dst/'tracer'),'view'],text=True))
            self.assertFalse(view['pending'])
            host=base/'owned'
            def cli(*args):
                return json.loads(subprocess.check_output([sys.executable,'-B',str(dst/'local_chat_host.py'),
                                                            '--workspace',str(host),*args],text=True))
            self.assertEqual(cli('init')['status'],'READY')
            self.assertEqual(cli('automation','status')['default'],'on')
            self.assertEqual(cli('send','--id','first','--text','Verify capture.',
                                 '--backend',sys.executable,'-c','import json;print(json.dumps({"text":"Verified.","gate_ack":"NOT_NEEDED"}))')['status'],'CAPTURED')
            self.assertEqual(cli('read','--id','first')['text'],'Verified.')
            self.assertEqual(cli('report')['turns'],{'first':'captured'})
            result=subprocess.run([str(dst/'tracer'),'relay-read'],capture_output=True,text=True)
            self.assertNotEqual(result.returncode,0)
            self.assertIn('invalid choice',result.stderr)
            self.assertNotIn('relay_read.py',result.stderr)

if __name__=='__main__':
    unittest.main()
