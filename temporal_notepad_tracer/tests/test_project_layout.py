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
        expected.add('Temporal-Notepad-Tracer-consolidation-20261229-c3.zip')
        expected.add('Temporal-Notepad-Tracer-c3-repairs-138-r3.zip')
        expected.add('Temporal-Notepad-Tracer-c3-repairs-140-c4.zip')
        expected.add('experiments' if variant=='private' else 'ledger')
        self.assertEqual(set(distribution['root_entries']),expected)
        self.assertEqual({p.name for p in REPO.iterdir() if p.name!='.git'},expected)
        active=m['current_source_artifacts']['temporal_notepad_tracer']
        candidate=active['offline_installation']
        install_root=REPO/active['source']
        self.assertEqual(install_root,PROJECT)
        self.assertFalse((PROJECT/'criterion-bound').exists())
        self.assertEqual(hashlib.sha256((install_root/'BUNDLE_SHA256SUMS.txt').read_bytes()).hexdigest(),
                         candidate['bundle_inventory_sha256'])
        self.assertTrue((install_root/'tracer').stat().st_mode & 0o111)
        self.assertEqual(candidate['launcher_mode'],'100755')
        c3=m['preserved_releases']['consolidation_c3']['offline_installation']
        self.assertEqual(hashlib.sha256((REPO/c3['standalone_archive']).read_bytes()).hexdigest(),
                         c3['standalone_archive_sha256'])
        r3=m['preserved_releases']['c3_repairs_r3']
        previous=r3['offline_installation']
        self.assertEqual(r3['source_delta']['predecessor_git_tree'],c3['payload_git_tree'])
        self.assertEqual(hashlib.sha256((REPO/previous['standalone_archive']).read_bytes()).hexdigest(),
                         previous['standalone_archive_sha256'])
        self.assertEqual(active['source_delta']['predecessor_git_tree'],previous['payload_git_tree'])
        self.assertEqual(active['baseline_payload_git_tree'],previous['payload_git_tree'])
        self.assertEqual(active['baseline'],r3['package_revision'])
        self.assertEqual(candidate['version'],'c3-repairs-140-c4')
        self.assertEqual(candidate['payload_git_tree'],'86310db30426a674d7ca88436060ce5ca2e13919')
        self.assertEqual(candidate['standalone_archive_sha256'],
                         '99c0cf41cc5629f23a4fce69a95e0f66d0c6cb8d64408fc2453044e1b8a91bec')
        self.assertEqual(hashlib.sha256((REPO/active['executable']).read_bytes()).hexdigest(),
                         active['executable_sha256'])
        self.assertTrue((REPO/active['verification']).is_file())
        c2=m['preserved_releases']['c2']
        self.assertEqual(hashlib.sha256((REPO/c2['standalone_archive']).read_bytes()).hexdigest(),
                         c2['standalone_archive_sha256'])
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

    def test_accepted_consolidation_archive_matches_operational_source(self):
        manifest = json.loads((REPO / 'manifest.json').read_text())
        active = manifest['current_source_artifacts']['temporal_notepad_tracer']
        package = active['offline_installation']
        inventory = (PROJECT / 'BUNDLE_SHA256SUMS.txt').read_text().splitlines()
        members = {line.split('  ', 1)[1] for line in inventory} | {'BUNDLE_SHA256SUMS.txt'}
        self.assertEqual(len(members), 97)
        self.assertEqual(package['version'], active['package_revision'])
        self.assertEqual(package['runtime_inventory_sha256'],
                         hashlib.sha256((PROJECT / 'runtime/SHA256SUMS.txt').read_bytes()).hexdigest())
        archive = REPO / package['standalone_archive']
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(), package['standalone_archive_sha256'])
        with zipfile.ZipFile(archive) as z:
            self.assertCountEqual(z.namelist(), ['temporal_notepad_tracer/' + p for p in members])
            for path in members:
                name = 'temporal_notepad_tracer/' + path
                self.assertEqual(z.read(name), (PROJECT / path).read_bytes(), path)
                self.assertEqual(z.getinfo(name).external_attr >> 16,
                                 0o100755 if path == 'tracer' else 0o100644, path)
                self.assertEqual(bool((PROJECT / path).stat().st_mode & 0o111), path == 'tracer', path)
        delta = active['source_delta']
        self.assertEqual(hashlib.sha256((REPO / delta['path']).read_bytes()).hexdigest(), delta['sha256'])

    def test_downloaded_distribution_matches_source(self):
        downloads=os.environ.get('TRACER_ARCHIVE_DIR')
        if not downloads:
            self.skipTest('set TRACER_ARCHIVE_DIR to compare the independently downloaded ZIP')
        dist=json.loads((PROJECT/'dist/DISTRIBUTION.json').read_text())
        archive=Path(downloads)/dist['archive']
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(),dist['sha256'])
        with zipfile.ZipFile(archive) as z:
            self.assertEqual(len(z.namelist()),dist['file_count'])
            inventory=z.read('BUNDLE_SHA256SUMS.txt')
            self.assertEqual(hashlib.sha256(inventory).hexdigest(),dist['inventory_sha256'])
            entries={k:h for h,k in (line.split('  ',1) for line in inventory.decode().splitlines())}
            self.assertEqual(set(z.namelist()),set(entries)|{'BUNDLE_SHA256SUMS.txt'})
            for name,digest in entries.items():
                self.assertEqual(hashlib.sha256(z.read(name)).hexdigest(),digest,name)
            self.assertEqual(z.read('seed/initial.sqlite'),(PROJECT/'seed/initial.sqlite').read_bytes())
            self.assertEqual(z.read('runtime/integrations/recovery_checkpoint/AGENTS.md'),
                             (PROJECT/'history/R11_CHECKPOINT_AGENTS.md').read_bytes())

    def test_current_base_installs_offline_without_distribution_zip(self):
        dist=json.loads((PROJECT/'dist/DISTRIBUTION.json').read_text())
        self.assertFalse(list((PROJECT/'dist').glob('*.zip')))
        self.assertEqual(dist['download_url'],dist['storage']['installers'][0]['file_url'])
        spec=importlib.util.spec_from_file_location('layout_installer',PROJECT/'install.py')
        installer=importlib.util.module_from_spec(spec);spec.loader.exec_module(installer)
        self.assertEqual(installer.REVISION,'c3-repairs-140-c4')
        self.assertEqual(installer.verify(PROJECT,'BUNDLE_SHA256SUMS.txt'),96)
        self.assertEqual(installer.verify_runtime(PROJECT),37)
        with tempfile.TemporaryDirectory() as temp:
            destination=Path(temp)/'run'
            p=subprocess.run([sys.executable,'-B',str(PROJECT/'install.py'),'install','--destination',str(destination)],capture_output=True,text=True,check=True)
            self.assertFalse(json.loads(p.stdout)['pending'])
            for name in ('test_140_c3.py','test_140_c4.py'):
                self.assertEqual((destination/name).read_bytes(),(PROJECT/name).read_bytes())
            self.assertEqual((PROJECT/'BUNDLE_SHA256SUMS.txt').read_bytes(),
                             (destination/'BUNDLE_SHA256SUMS.txt').read_bytes())
            view=json.loads(subprocess.check_output([destination/'tracer','view'],text=True))
            self.assertEqual(view['kernel_ref']['git_blob'],'881ef1d3fc7bbd098b6763d88aa7c501b683f4dd')
            self.assertEqual((destination/'policy/environment.md').read_bytes(),
                             (PROJECT/'policy/environment.md').read_bytes())
            self.assertFalse((destination/'retrieval_live').exists())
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
