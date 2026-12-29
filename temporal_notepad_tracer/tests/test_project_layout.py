"""Integrity, dependency and relocated-source integration checks for current layout."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

PROJECT=Path(__file__).resolve().parents[1]
REPO=PROJECT.parent


class ProjectLayoutTests(unittest.TestCase):
    def test_every_predecessor_file_mode_and_checksum_is_preserved(self):
        mapping=json.loads((REPO/'archive/PATH_MAP.json').read_text())
        archived=REPO/mapping['archive_root']
        for e in mapping['entries']:
            p=REPO/e['archived_path'];raw=p.read_bytes()
            self.assertEqual(hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest(),e['git_blob'])
            self.assertEqual(bool(p.stat().st_mode & 0o111),e['mode']=='100755')
        actual={str(p.relative_to(archived)) for p in archived.rglob('*') if p.is_file()}
        self.assertEqual(actual,{e['old_path'] for e in mapping['entries']})
        for line in (archived/'SHA256SUMS.txt').read_text().splitlines():
            h,p=line.split('  ',1)
            self.assertEqual(hashlib.sha256((archived/p).read_bytes()).hexdigest(),h)

    def test_current_root_and_manifest_do_not_route_to_testing(self):
        self.assertFalse((REPO/'testing').exists())
        m=json.loads((REPO/'manifest.json').read_text())
        distribution=m['distribution']
        variant=distribution['repository_variant']
        self.assertIn(variant, ('private','public'))
        expected={'archive','temporal_notepad_tracer','README.md','index.md','COHORT_HANDOFF.md','LICENSE','manifest.json','SHA256SUMS.txt',
                  'Dao-Agentic-Constitution.md','Dao-Constitution-Retrospective-Audit.md','Dao-Reciprocal-Alignment-Specification.md'}
        expected.add('Temporal-Notepad-Tracer-R1-C3-20261227.zip')
        expected.add('Temporal-Notepad-Tracer-R2-R5a-C2-20261228.zip')
        expected.add('experiments' if variant=='private' else 'ledger')
        self.assertEqual(set(distribution['root_entries']),expected)
        self.assertEqual({p.name for p in REPO.iterdir() if p.name!='.git'},expected)
        candidate=m['current_source_artifacts']['criterion_bound_candidate']
        install_root=REPO/candidate['source']
        self.assertEqual(hashlib.sha256((install_root/'BUNDLE_SHA256SUMS.txt').read_bytes()).hexdigest(),
                         candidate['bundle_inventory_sha256'])
        self.assertTrue((install_root/'tracer').stat().st_mode & 0o111)
        self.assertEqual(candidate['launcher_mode'],'100755')
        self.assertEqual(m['project_root'],'temporal_notepad_tracer/')
        self.assertEqual(m['current_source_artifacts']['temporal_notepad_tracer']['status'],'CURRENT PROJECT / ACTIVE DEVELOPMENT AND ORDINARY USE')
        self.assertNotIn('testing/',json.dumps(m))
        self.assertNotIn('ablation candidate',m['current_source_artifacts']['temporal_notepad_tracer']['status'].lower())
        for p in ['runtime/notepad.py','runtime/academic_evidence.py','runtime/trace_graph.py',
                  'runtime/operational_handoff.py','runtime/local_capture.py',
                  'runtime/integrations/chat_feedback/chat_feedback.py',
                  'runtime/integrations/recovery_checkpoint/checkpoint.py',
                  'seed/initial.sqlite','history/v0.6.12_README.txt','policy/environment.md',
                  'policy/temporal_notepad.md','policy/repository_stewardship.md']:
            self.assertTrue((PROJECT/p).is_file(),p)

    def test_downloaded_distribution_matches_source(self):
        downloads=os.environ.get('TRACER_ARCHIVE_DIR')
        if not downloads:
            self.skipTest('set TRACER_ARCHIVE_DIR to compare the independently downloaded ZIP')
        dist=json.loads((PROJECT/'dist/DISTRIBUTION.json').read_text())
        archive=Path(downloads)/dist['archive']
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(),dist['sha256'])
        expected={line.split('  ',1)[1] for line in (PROJECT/'BUNDLE_SHA256SUMS.txt').read_text().splitlines()}
        expected.add('BUNDLE_SHA256SUMS.txt')
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(len(z.namelist()),dist['file_count'])
            self.assertEqual(set(z.namelist()),expected)
            for name in z.namelist():self.assertEqual((PROJECT/name).read_bytes(),z.read(name),name)

    def test_current_base_installs_offline_without_distribution_zip(self):
        dist=json.loads((PROJECT/'dist/DISTRIBUTION.json').read_text())
        self.assertFalse(list((PROJECT/'dist').glob('*.zip')))
        self.assertEqual(dist['download_url'],dist['storage']['installers'][0]['file_url'])
        spec=importlib.util.spec_from_file_location('layout_installer',PROJECT/'install.py')
        installer=importlib.util.module_from_spec(spec);spec.loader.exec_module(installer)
        self.assertEqual(installer.verify(PROJECT,'BUNDLE_SHA256SUMS.txt'),dist['file_count']-1)
        self.assertEqual(installer.verify_runtime(PROJECT),17)
        with tempfile.TemporaryDirectory() as temp:
            destination=Path(temp)/'run'
            p=subprocess.run([sys.executable,'-B',str(PROJECT/'install.py'),'install','--destination',str(destination)],capture_output=True,text=True,check=True)
            self.assertFalse(json.loads(p.stdout)['pending'])
            subprocess.run([sys.executable,'-B',str(destination/'runtime/notepad.py'),'--db',str(destination/'state/operational.sqlite'),'resume'],capture_output=True,check=True)

    def test_owner_copies_equal_the_exact_predecessor_and_kernel_pin(self):
        mapping=json.loads((REPO/'archive/PATH_MAP.json').read_text());archive=REPO/mapping['archive_root']
        for name in ['environment.md','temporal_notepad.md','repository_stewardship.md','changelog.md','DAO_ENVIRONMENT_PLUS_NOTEPAD_v0.1.34_v0.1.16_CONTEXT_PASTE.md']:
            self.assertEqual((PROJECT/'policy'/name).read_bytes(),(archive/'policy'/name).read_bytes())
        self.assertEqual((PROJECT/'runtime/DAO_ENVIRONMENT_PLUS_NOTEPAD.md').read_bytes(),(PROJECT/'policy/DAO_ENVIRONMENT_PLUS_NOTEPAD_v0.1.34_v0.1.16_CONTEXT_PASTE.md').read_bytes())

    def test_current_repository_checksum_coverage(self):
        entries={}
        for line in (REPO/'SHA256SUMS.txt').read_text().splitlines():
            h,p=line.split('  ',1);self.assertNotIn(p,entries);entries[p]=h
        actual={str(p.relative_to(REPO)) for p in REPO.rglob('*') if p.is_file() and '.git' not in p.relative_to(REPO).parts and p!=REPO/'SHA256SUMS.txt'}
        self.assertEqual(set(entries),actual)
        for p,h in entries.items():self.assertEqual(hashlib.sha256((REPO/p).read_bytes()).hexdigest(),h,p)


if __name__=='__main__':unittest.main()
