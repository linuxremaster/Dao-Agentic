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

    def test_plan_binds_host_lineage_and_survives_restore(self):
        a=self.tmp/'host-a'; b=self.tmp/'host-b'
        for host in (a,b):
            self.cli(ROOT,'inspect','--installation',self.live)
            subprocess.run([sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(host),'init'],
                           capture_output=True,check=True)
        plan=self.tmp/'plan-a.json'
        self.cli(self.live,'workspace-plan','--installation',self.live,'--owned',a,'--output',plan)
        expected=json.loads(plan.read_text())
        self.assertEqual(expected['schema'],'tracer-workspace-expectations/v2')
        self.assertTrue(expected['owned_host_identity'])
        before=plan.read_bytes()
        out=self.tmp/'wrong.zip'
        r=subprocess.run([sys.executable,'-B',str(self.live/'install.py'),'backup','--workspace',
                          '--installation',str(self.live),'--owned',str(b),'--expected',str(plan),
                          '--output',str(out)],capture_output=True,text=True)
        self.assertNotEqual(r.returncode,0)
        self.assertIn('owned host identity mismatch',r.stderr)
        self.assertFalse(out.exists())
        self.assertEqual(plan.read_bytes(),before)
        # Correct host remains accepted after a real turn, and after relocation.
        subprocess.run([sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(a),
                        'send','--id','a','--text','Fixture','--backend',sys.executable,'-c','import json;print(json.dumps({"text":"reply A","gate_ack":"NOT_NEEDED"}))'],
                       capture_output=True,check=True)
        correct=self.tmp/'correct.zip'
        self.cli(self.live,'backup','--workspace','--installation',self.live,
                 '--owned',a,'--expected',plan,'--output',correct)
        with zipfile.ZipFile(correct) as z:z.extractall(self.tmp/'snapshot')
        restored=self.tmp/'restored'
        result=self.cli(self.tmp/'snapshot','install','--resume-snapshot','--destination',restored)
        self.assertEqual(result['workspace_plan'],'RESTORED')
        self.assertEqual(json.loads((restored/'workspace-expected.json').read_text())['owned_host_identity'],
                         expected['owned_host_identity'])
        again=self.tmp/'relocated.zip'
        self.cli(restored,'backup','--workspace','--installation',restored,
                 '--owned',restored/'owned','--output',again)
        self.assertTrue(again.exists())

    def test_legacy_owned_presence_only_plan_requires_explicit_reselection(self):
        host=self.tmp/'owned'
        subprocess.run([sys.executable,'-B',str(ROOT/'local_chat_host.py'),'--workspace',str(host),'init'],
                       capture_output=True,check=True)
        legacy=self.tmp/'legacy.json'
        d=json.loads((self.live/'workspace-expected.json').read_text())
        d['schema']='tracer-workspace-expectations/v1'
        d['owned_host']=True;d.pop('owned_host_identity')
        legacy.write_text(json.dumps(d))
        before=legacy.read_bytes()
        out=self.tmp/'legacy.zip'
        r=subprocess.run([sys.executable,'-B',str(self.live/'install.py'),'backup','--workspace',
                          '--installation',str(self.live),'--owned',str(host),'--expected',str(legacy),
                          '--output',str(out)],capture_output=True,text=True)
        self.assertNotEqual(r.returncode,0)
        self.assertIn('legacy plan does not identify the owned host',r.stderr)
        self.assertFalse(out.exists());self.assertEqual(legacy.read_bytes(),before)
        new=self.tmp/'explicit.json'
        self.cli(self.live,'workspace-plan','--installation',self.live,'--owned',host,'--output',new)
        self.cli(self.live,'backup','--workspace','--installation',self.live,'--owned',host,
                 '--expected',new,'--output',out)
        self.assertTrue(out.exists())

if __name__=='__main__':
    unittest.main()
