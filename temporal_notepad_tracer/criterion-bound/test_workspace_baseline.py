"""New-user workspace inventory and conservative recovery smoke tests."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parent

class WorkspaceBaseline(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp=Path(t.name)
        self.live=self.tmp/'fresh'
        self.result=self.cli(ROOT,'install','--destination',self.live)

    def cli(self,root,*args):
        return json.loads(subprocess.check_output(
            [sys.executable,'-B',str(root/'install.py'),*map(str,args)],text=True))

    def snapshot_restore(self,kind):
        path=self.tmp/'snapshot.zip'
        args=['backup','--installation',self.live,'--output',path]
        if kind=='workspace':args+=['--workspace']
        self.cli(self.live,*args)
        src=self.tmp/'extracted'
        with zipfile.ZipFile(path) as z:z.extractall(src)
        restored=self.tmp/'restored'
        result=self.cli(src,'install','--resume-snapshot','--destination',restored)
        return restored,result

    def test_fresh_plan_is_minimal_and_first_backup_needs_no_plan_command(self):
        self.assertEqual(self.result['workspace_plan'],'CREATED_FRESH_BASELINE')
        baseline=json.loads((self.live/'workspace-expected.json').read_text())
        self.assertTrue(baseline['evidence_directory'])
        self.assertEqual(baseline['evidence_files'],[])
        self.assertFalse(baseline['codex_directory'])
        self.assertFalse(baseline['owned_host'])
        restored,result=self.snapshot_restore('workspace')
        self.assertEqual(result['workspace_plan'],'RESTORED')
        self.assertEqual(json.loads((restored/'workspace-expected.json').read_text()),baseline)

    def test_core_only_restore_does_not_enroll_incomplete_inventory(self):
        restored,result=self.snapshot_restore('core')
        self.assertEqual(result['workspace_plan'],'UNVERIFIED_NOT_CREATED')
        self.assertFalse((restored/'workspace-expected.json').exists())

    def test_explicit_plan_can_require_owned_host_before_first_backup(self):
        host=self.tmp/'owned'
        subprocess.run([sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(host),'init'],
                       capture_output=True,check=True)
        required=self.tmp/'expected-with-host.json'
        self.cli(self.live,'workspace-plan','--installation',self.live,'--owned',host,'--output',required)
        out=self.tmp/'confirmed.zip'
        result=subprocess.run([sys.executable,'-B',str(self.live/'install.py'),'backup',
                               '--installation',str(self.live),'--workspace','--expected',str(required),
                               '--output',str(out)],text=True,capture_output=True)
        self.assertNotEqual(result.returncode,0)
        self.assertIn('selected local host',result.stderr)
        self.assertFalse(out.exists())
        self.cli(self.live,'backup','--installation',self.live,'--workspace','--expected',required,
                 '--owned',host,'--output',out)
        self.assertTrue(out.is_file())

if __name__=='__main__':
    unittest.main()
