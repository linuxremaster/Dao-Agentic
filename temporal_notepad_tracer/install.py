#!/usr/bin/env python3
"""Offline installation, snapshot and restoration of the pinned Tracer package."""
import argparse
from contextlib import ExitStack, closing
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import stat
import subprocess
import sys
sys.dont_write_bytecode=True
import tempfile
import zipfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
REVISION = 'c3-repairs-140-c4'
R11_BUNDLE = 'f5466331134f38ddf42a5d07847f23531efeef206654d7b201b9970fa19e8d8a'
R11_RUNTIME = '1397afc78e2d5b80376f935669cf14b332d7bafa8730b1a32a246879ad17842a'
PIN = 'f46a894232b5137ece2623dddc39a8567b74d4ea040eecc7e2c66f5d855ba2be'
INVENTORY = 'BUNDLE_SHA256SUMS.txt'
BASE = ('R1_CANDIDATE.md', 'test_repair140.py', 'test_140_controls.py', 'test_140_c2.py',
        'test_140_c3.py', 'test_140_c4.py', 'test_r1_authority.py', 'test_r1_corrections.py', 'test_r1_c2_review.py', 'runtime', 'seed', 'history', 'install.py', 'START_HERE.md', 'LICENSE',
        'tracer', 'chat_feedback.py', 'codex_feedback_hook.py', 'CODEX_HOOKS.md',
        'codex-hooks.example.json', 'policy', 'AUDIT.md', 'owned_chat_hooks.py',
        'OWNED_CHAT_HOOKS.md', 'test_owned_chat_hooks.py',
        'local_chat_host.py', 'test_local_chat_host.py', 'LOCAL_CHAT_HOST.md',
        'manual_chat_hook.py', 'MANUAL_CHAT_HOOK.md', 'turn_collector.py', 'test_workspace_baseline.py', 'USER_MANUAL.md', 'test_package_first_run.py',
        'TURN_COLLECTOR.md', 'capture_window.py', 'test_capture_window.py', 'token_accounting.py', 'TOKEN_ACCOUNTING.md', 'test_token_accounting.py', 'tokenizer_setup.py')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def files(root):
    for p in sorted(root.rglob('*')):
        require(not p.is_symlink(), f'symlink not supported: {p}')
        if p.is_file():
            yield p


def verify(root, filename, expected=None, exact=False):
    inventory = root / filename
    if expected is not None:
        require(digest(inventory) == expected, f'wrong inventory: {inventory}')
    paths = set()
    for line in inventory.read_text(encoding='utf-8').splitlines():
        sha, rel = line.split('  ', 1)
        p = root / rel
        require(rel not in paths and p.resolve().is_relative_to(root.resolve())
                and not p.is_symlink() and p.is_file(), f'invalid inventory entry: {rel}')
        require(digest(p) == sha, f'digest mismatch: {rel}')
        paths.add(rel)
    if exact:
        require(paths == {p.relative_to(root).as_posix() for p in files(root)
                          if p != inventory}, 'unexpected or missing file')
    return len(paths)


def write_inventory(root):
    p = root / INVENTORY
    p.write_text(''.join(f'{digest(f)}  {f.relative_to(root).as_posix()}\n'
                         for f in files(root) if f != p), encoding='utf-8')


def verify_runtime(root):
    return verify(root / 'runtime', 'SHA256SUMS.txt', PIN, exact=True)


def invoke(root, *args):
    return json.loads(subprocess.check_output([sys.executable, '-B', str(root / 'runtime/notepad.py'), *map(str,args)], cwd=root, text=True))


def status(root, db):
    with sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True) as c:
        require(c.execute('pragma integrity_check').fetchone() == ('ok',), 'SQLite integrity error')
        count, tail = c.execute('select count(*),max(seq) from events').fetchone()
    state = invoke(root, '--db', db, 'resume')
    return {'events': count, 'last_event': tail, 'turn': state['turn'], 'pending': state['pending']}


def copy_base(src, dst):
    for name in BASE:
        p = src / name
        if p.is_dir():
            list(files(p))
            shutil.copytree(p, dst / name)
        else:
            shutil.copy2(p, dst / name)


def sqlite_copy(src, dst):
    require(src.is_file() and not dst.exists(), 'source database missing or target exists')
    with sqlite3.connect(src.resolve().as_uri() + '?mode=ro', uri=True) as a, sqlite3.connect(dst) as b:
        a.backup(b)
    os.chmod(dst, 0o600)


OWNED_FILES=('ledger.sqlite','visible.sqlite','witness/host.db')
EXPECTED='workspace-expected.json'


def copy_workspace(src, dst, owned=None):
    stored=[]
    codex=src/'state/codex'
    if codex.exists():
        require(codex.is_dir() and not codex.is_symlink(), 'invalid Codex ledger directory')
        for f in sorted(codex.iterdir()):
            if f.suffix!='.sqlite':
                continue
            require(f.is_file() and not f.is_symlink(),'invalid Codex ledger')
            rel=Path('state/codex')/f.name
            (dst/rel).parent.mkdir(parents=True,exist_ok=True)
            sqlite_copy(f,dst/rel)
            stored.append(rel.as_posix())
    if owned is not None:
        for name in OWNED_FILES:
            source=owned/name
            require(source.is_file() and source.resolve()==source,'missing or linked local host store')
            rel=Path('owned')/name
            (dst/rel).parent.mkdir(parents=True,exist_ok=True)
            sqlite_copy(source,dst/rel)
            stored.append(rel.as_posix())
    for rel in stored:
        with sqlite3.connect((dst/rel).as_uri()+'?mode=ro',uri=True) as db:
            require(db.execute('PRAGMA integrity_check').fetchall()==[('ok',)],'invalid workspace database')
    return stored


def restore_workspace(src,dst):
    restored=[]
    for f in files(src):
        rel=f.relative_to(src)
        require((len(rel.parts)==3 and rel.parts[:2]==('state','codex') and f.suffix=='.sqlite')
                or str(rel) in {'owned/'+x for x in OWNED_FILES}, 'unsupported workspace snapshot path')
        out=dst/rel
        out.parent.mkdir(parents=True,exist_ok=True)
        sqlite_copy(f,out)
        with sqlite3.connect(out.as_uri()+'?mode=ro',uri=True) as db:
            require(db.execute('PRAGMA integrity_check').fetchall()==[('ok',)],'invalid restored workspace database')
        restored.append(rel.as_posix())
    require(set(x for x in restored if x.startswith('owned/')) in
            (set(),{'owned/'+x for x in OWNED_FILES}),'incomplete local host backup')
    return restored


def install(destination, resume_snapshot, restore_tokenizer=False, *, continue_r11=None):
    verify(ROOT, INVENTORY)
    verify_runtime(ROOT)
    source = ROOT / ('snapshot/state.sqlite' if resume_snapshot else 'seed/initial.sqlite')
    destination = destination.resolve()
    if continue_r11 is not None:
        # Restore with the matching installer first. Never execute code from
        # the old run or substitute its runtime for the successor's.
        from runtime.integrations.recovery_checkpoint.checkpoint import rows
        old = continue_r11.resolve()
        require(not resume_snapshot and not destination.is_relative_to(old),
                'continue a separate restored installation into a new directory')
        verify(old, INVENTORY, R11_BUNDLE)
        verify(old / 'runtime', 'SHA256SUMS.txt', R11_RUNTIME, exact=True)
        source = old / 'state/operational.sqlite'
        require(source.resolve() == source and source.is_file()
                and not (old / 'owned').exists() and not (old / 'state/codex').exists(),
                'expected a restored r11 core installation')
        original = rows(source, check=True)
        evidence = evidence_state(old)
        require(evidence is not None, 'restored evidence directory missing')
        prior = status(ROOT, source)
    require(source.is_file(), 'requested database not found; no implicit new run')
    require(not destination.exists(), 'destination already exists; use a new directory')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.mkdir(mode=0o700)
    try:
        copy_base(ROOT, destination)
        # Byte inventories do not retain execute bits across every ZIP extractor.
        launcher=destination/'tracer'
        launcher.chmod(stat.S_IMODE(launcher.stat().st_mode)|stat.S_IXUSR)
        require(os.access(launcher,os.X_OK),'installed tracer cannot execute; choose an executable filesystem')
        (destination / 'state').mkdir(mode=0o700)
        (destination / 'evidence').mkdir(mode=0o700)
        sqlite_copy(source, destination / 'state/operational.sqlite')
        evidence_dir = old / 'evidence' if continue_r11 is not None else ROOT / 'snapshot/evidence'
        if continue_r11 is not None or (resume_snapshot and evidence_dir.exists()):
            list(files(evidence_dir))
            shutil.copytree(evidence_dir, destination / 'evidence', dirs_exist_ok=True)
        workspace=(restore_workspace(ROOT/'snapshot/workspace',destination)
                   if resume_snapshot and (ROOT/'snapshot/workspace').is_dir() else [])
        expected_src=ROOT/'snapshot'/EXPECTED
        if resume_snapshot and expected_src.exists():
            plan=load_expectations(expected_src)
            if plan['codex_directory']:
                (destination/'state/codex').mkdir(exist_ok=True)
            check_expectations(plan,workspace_inventory(destination,
                               destination/'owned' if plan['owned_host'] else None),
                               allow_legacy_restore=True)
            shutil.copy2(expected_src,destination/EXPECTED)
        if not resume_snapshot:
            workspace_plan(destination,None,None,[])
        plan_status=('CREATED_FRESH_BASELINE' if not resume_snapshot else
                     ('RESTORED_LEGACY_HOST_UNBOUND' if plan['owned_host'] and
                      not plan.get('owned_host_identity') else 'RESTORED')
                     if expected_src.exists() else 'UNVERIFIED_NOT_CREATED')
        verify_runtime(destination)
        result = status(destination, destination / 'state/operational.sqlite')
        if continue_r11 is not None:
            require(result == prior and original == rows(source, check=True)
                    == rows(destination / 'state/operational.sqlite', check=True)
                    and evidence == evidence_state(old) == evidence_state(destination),
                    'r11 events, pending state or evidence changed during continuation')
            result['continuation'] = 'R11_CORE_COPY_VERIFIED'
        # Immutable installation inventory, separate from changing live data.
        with tempfile.TemporaryDirectory() as t:
            base = Path(t); copy_base(destination, base); write_inventory(base)
            shutil.copy2(base / INVENTORY, destination / INVENTORY)
        tokenizer='NOT_CONFIGURED'
        if (destination/'evidence/tokenizer').is_dir():
            tokenizer='REBUILD_REQUIRED'
            if restore_tokenizer:
                try:
                    from tokenizer_setup import setup
                    tokenizer=setup(destination,restore=True)['status']
                except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
                    tokenizer='REBUILD_UNAVAILABLE'
        return {'installation': str(destination), 'database': str(destination / 'state/operational.sqlite'), 'workspace_files':workspace, 'workspace_plan':plan_status, 'tokenizer':tokenizer, **result}
    except BaseException:
        shutil.rmtree(destination)
        raise


def live_databases(installation,owned):
    result={installation/'state/operational.sqlite'}
    codex=installation/'state/codex'
    if codex.exists():
        require(codex.is_dir() and not codex.is_symlink(),'invalid Codex ledger directory')
        result.update(codex.glob('*.sqlite'))
    if owned is not None:
        result.update(owned/file for file in OWNED_FILES)
    for p in result:
        require(p.is_file() and p.resolve()==p,'missing or linked workspace database')
    return result


def evidence_state(installation):
    root=installation/'evidence'
    if not root.exists():
        return None
    require(root.is_dir() and not root.is_symlink(),'invalid evidence directory')
    return {p.relative_to(root).as_posix():digest(p) for p in files(root)}


def owned_identity(owned):
    """Stable logical host lineage, independent of its filesystem location.

    A restore or deliberate clone retains the same identity. This is not
    authentication of a physical host or proof against a malicious clone.
    """
    if owned is None:
        return None
    with closing(sqlite3.connect((owned/'ledger.sqlite').as_uri()+'?mode=ro',uri=True)) as db:
        row=db.execute('SELECT CAST(body AS BLOB) FROM events WHERE seq=1').fetchone()
        require(row is not None and isinstance(row[0],bytes)
                and json.loads(row[0]).get('kind')=='init','invalid owned ledger identity')
        return hashlib.sha256(row[0]).hexdigest()


def workspace_inventory(root,owned):
    databases=live_databases(root,owned)
    codex=root/'state/codex'
    evidence=evidence_state(root)
    return {'schema':'tracer-workspace-expectations/v2',
            'codex_directory':codex.is_dir(),
            'codex_files':sorted(p.name for p in databases if p.parent==codex),
            'evidence_directory':evidence is not None,
            'evidence_files':sorted(evidence or {}),
            'owned_host':owned is not None,
            'owned_host_identity':owned_identity(owned)}


def load_expectations(path):
    require(path.is_file() and not path.is_symlink(),'workspace expectation manifest required; run workspace-plan first')
    data=json.loads(path.read_text(encoding='utf-8'))
    fields={'schema','codex_directory','codex_files','evidence_directory','evidence_files','owned_host'}
    require(isinstance(data,dict) and data.get('schema') in
            ('tracer-workspace-expectations/v1','tracer-workspace-expectations/v2'),
            'invalid workspace expectation schema')
    v2=data['schema']=='tracer-workspace-expectations/v2'
    require(set(data)==(fields|{'owned_host_identity'} if v2 else fields),
            'invalid workspace expectation fields')
    for k in ('codex_directory','evidence_directory','owned_host'):
        require(type(data[k]) is bool,'invalid workspace expectation flag')
    if v2:
        ident=data['owned_host_identity']
        require((not data['owned_host'] and ident is None) or
                (data['owned_host'] and isinstance(ident,str) and len(ident)==64
                 and all(c in '0123456789abcdef' for c in ident)),
                'invalid workspace expected owned host identity')
    for k in ('codex_files','evidence_files'):
        v=data[k]
        require(isinstance(v,list) and all(isinstance(x,str) and x and not Path(x).is_absolute()
                and '..' not in Path(x).parts and Path(x).as_posix()==x for x in v)
                and len(set(v))==len(v),'invalid workspace expectation files')
    require((data['codex_directory'] or not data['codex_files']) and
            (data['evidence_directory'] or not data['evidence_files']) and
            all(Path(f).name==f and f.endswith('.sqlite') for f in data['codex_files']),
            'invalid expected workspace paths')
    return data


def check_expectations(expected,found,*,allow_legacy_restore=False):
    missing=[]
    if expected['codex_directory'] and not found['codex_directory']:
        missing.append('state/codex/')
    if expected['evidence_directory'] and not found['evidence_directory']:
        missing.append('evidence/')
    if expected['owned_host'] and not found['owned_host']:
        missing.append('selected local host (--owned)')
    for field,prefix in (('codex_files','state/codex/'),('evidence_files','evidence/')):
        missing.extend(prefix+p for p in sorted(set(expected[field])-set(found[field])))
    require(not missing,'required workspace entries missing: '+', '.join(missing))
    if expected['owned_host']:
        ident=expected.get('owned_host_identity')
        if ident is None:
            require(allow_legacy_restore,
                    'legacy plan does not identify the owned host; explicitly create a new workspace plan')
        else:
            require(found.get('owned_host_identity')==ident,
                    'owned host identity mismatch; select the planned host or explicitly create a new workspace plan')


def workspace_plan(installation,owned,output,required_evidence):
    root=installation.resolve()
    owned=owned.resolve() if owned is not None else None
    expected=workspace_inventory(root,owned)
    if required_evidence:
        # Require explicitly selected files to be present; never scan outside evidence.
        missing=set(required_evidence)-set(expected['evidence_files'])
        require(not missing,'register required evidence under evidence/ before planning')
    path=output if output is not None else root/EXPECTED
    with path.open('x',encoding='utf-8') as f:
        json.dump(expected,f,indent=2)
        f.write('\n')
    return {'expectations':str(path),**expected}


def sqlite_boundary(p,db):
    # data_version is only meaningful when compared on the same connection.
    stat=p.stat()
    return (stat.st_dev,stat.st_ino,db.execute('PRAGMA data_version').fetchone()[0])


def advance_expectations(path, previous, archive):
    # Enroll only entries observed in the verified archive; never shrink the plan.
    with zipfile.ZipFile(archive) as z:
        observed=json.loads(z.read('snapshot/'+EXPECTED))
    check_expectations(previous,observed)
    require(load_expectations(path)==previous,'workspace plan changed before enrollment')
    if observed==previous:
        return {'status':'UNCHANGED'}
    additions={k:sorted(set(observed[k])-set(previous[k])) for k in ('codex_files','evidence_files')}
    acquired=[k for k in ('codex_directory','evidence_directory','owned_host') if observed[k] and not previous[k]]
    fd,tmp=tempfile.mkstemp(prefix='.workspace-plan-',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as f:
            json.dump(observed,f,indent=2)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        require(load_expectations(path)==previous,'workspace plan changed before enrollment')
        os.replace(tmp,path)
        require(load_expectations(path)==observed,'workspace plan enrollment not verified')
        parent=os.open(path.parent,os.O_RDONLY)
        try:
            os.fsync(parent)
        finally:
            os.close(parent)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return {'status':'ADVANCED','added_files':additions,'added_stores':acquired}


def backup(installation,output,*,workspace=False,owned=None,expected=None):
    if not workspace:
        require(expected is None,'--expected requires --workspace')
        return _backup(installation,output,workspace=False,owned=owned)
    root=installation.resolve()
    owned=owned.resolve() if owned is not None else None
    plan_path=expected if expected is not None else root/EXPECTED
    plan_path=plan_path.absolute()
    with ExitStack() as stack:
        plan_lock=plan_path.with_name(plan_path.name+'.lock')
        require(not plan_lock.is_symlink(),'linked workspace plan lock')
        lock=stack.enter_context(plan_lock.open('a+b'))
        try:
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise ValueError('workspace plan busy; retry after the active backup') from exc
        expected_plan=load_expectations(plan_path)
        if owned is not None:
            require(owned.is_dir(),'local host directory missing')
            lock_path=owned/'handler.lock'
            require(not lock_path.is_symlink(),'linked local host lock')
            fd=stack.enter_context(lock_path.open('a+b'))
            try:
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError as exc:
                raise ValueError('local host busy; retry after the active turn') from exc
        check_expectations(expected_plan,workspace_inventory(root,owned))
        sources=live_databases(root,owned)
        contexts={p:stack.enter_context(closing(sqlite3.connect(p.as_uri()+'?mode=ro',uri=True))) for p in sources}
        boundary={p:sqlite_boundary(p,db) for p,db in contexts.items()}
        evidence=evidence_state(root)

        def unchanged():
            require(load_expectations(plan_path)==expected_plan
                    and live_databases(root,owned)==sources
                    and all(sqlite_boundary(p,db)==boundary[p] for p,db in contexts.items())
                    and evidence_state(root)==evidence,
                    'workspace changed during backup; no archive published')

        result=_backup(root,output,workspace=True,owned=owned,check_unchanged=unchanged,expectations=expected_plan)
        try:
            result['live_plan']=advance_expectations(plan_path,expected_plan,Path(result['backup']))
        except (OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile):
            # An already verified archive remains usable. Never claim the live plan advanced.
            result['live_plan']={'status':'UNVERIFIED','action':'inspect the archived inventory before retrying enrollment'}
        return result


def _backup(installation, output, *, workspace=False, owned=None, check_unchanged=None, expectations=None):
    installation, output = installation.resolve(), output.resolve()
    verify(installation, INVENTORY)
    verify_runtime(installation)
    require(not output.exists(), 'backup destination already exists')
    require(not output.is_relative_to(installation), 'store the backup outside the live installation directory')
    require(output.parent.is_dir(), 'backup parent directory missing')
    require(workspace or owned is None, '--owned requires --workspace')
    if owned is not None:
        owned=owned.resolve()
        require(not output.is_relative_to(owned), 'store the archive outside the owned host')
    source = installation / 'state/operational.sqlite'
    require(source.is_file(), 'live database missing')
    with tempfile.TemporaryDirectory(dir=output.parent) as t:
        stage = Path(t) / 'bundle'; stage.mkdir(mode=0o700)
        copy_base(installation, stage)
        snap = stage / 'snapshot'; snap.mkdir(mode=0o700)
        # Use the existing bridge's SQLite online backup, not a live main-file copy.
        bridge = installation / 'runtime/integrations/chat_feedback/chat_feedback.py'
        receipt = json.loads(subprocess.check_output([sys.executable, '-B', str(bridge),
            '--tracer-dir', str(installation / 'runtime'), '--db', str(source),
            'backup', '--output', str(snap / 'state.sqlite')], cwd=installation, text=True))
        evidence = installation / 'evidence'
        if evidence.exists():
            list(files(evidence)); shutil.copytree(evidence, snap / 'evidence')
        workspace_files=copy_workspace(installation,snap/'workspace',owned) if workspace else []
        if expectations is not None:
            # Pin the observed stores too, so a later backup cannot silently lose newly seen stores.
            found=workspace_inventory(installation,owned)
            check_expectations(expectations,found)
            (snap/EXPECTED).write_text(json.dumps(found,indent=2)+'\n',encoding='utf-8')
            archived_codex={Path(p).name for p in workspace_files if p.startswith('state/codex/')}
            archived_evidence={p.relative_to(snap/'evidence').as_posix() for p in files(snap/'evidence')}
            require(archived_codex==set(found['codex_files']) and archived_evidence==set(found['evidence_files']),
                    'archive contents disagree with workspace inventory')
            if owned is not None:
                require(owned_identity(snap/'workspace'/'owned')==found['owned_host_identity'],
                        'archived owned host identity differs from workspace plan')
        result = status(stage, snap / 'state.sqlite')
        require(receipt['last_event'] == result['last_event'], 'backup receipt disagrees with snapshot')
        (snap / 'metadata.json').write_text(json.dumps({'captured_utc': datetime.now(timezone.utc).isoformat(),
            'source_database': str(source), 'format': '0.6.13', 'package_revision': REVISION,
            'scope': 'workspace snapshot; pause all writers' if workspace else 'core ledger and evidence only; pause writes',
            'workspace_files':workspace_files, **result}, indent=2)+'\n')
        write_inventory(stage)
        verify(stage, INVENTORY, exact=True)
        tempzip = Path(t) / 'snapshot.zip'
        with zipfile.ZipFile(tempzip, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for p in files(stage): z.write(p, p.relative_to(stage).as_posix())
        with zipfile.ZipFile(tempzip) as z:
            require(z.testzip() is None, 'archive CRC error')
        os.chmod(tempzip, 0o600)
        if check_unchanged is not None:
            check_unchanged()
        os.link(tempzip, output)
    return {'backup': str(output), 'sha256': digest(output), 'bytes': output.stat().st_size, 'workspace_files':workspace_files, **result}


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest='cmd', required=True)
    q = s.add_parser('install'); q.add_argument('--destination', type=Path, required=True)
    mode = q.add_mutually_exclusive_group()
    mode.add_argument('--resume-snapshot', action='store_true')
    mode.add_argument('--continue-r11',type=Path,metavar='RESTORED_DIR',
                      help='copy a paused, separately restored r11 core and evidence without closing a turn')
    q.add_argument('--restore-tokenizer',action='store_true',help='explicitly rebuild optional recorded tokenizer from verified local wheels')
    q = s.add_parser('backup'); q.add_argument('--installation', type=Path, required=True); q.add_argument('--output', type=Path, required=True)
    q.add_argument('--workspace',action='store_true'); q.add_argument('--owned',type=Path)
    q.add_argument('--expected',type=Path)
    q = s.add_parser('workspace-plan'); q.add_argument('--installation',type=Path,required=True)
    q.add_argument('--owned',type=Path); q.add_argument('--output',type=Path)
    q.add_argument('--require-evidence',action='append',default=[])
    q = s.add_parser('inspect'); q.add_argument('--installation', type=Path, required=True)
    a = p.parse_args()
    if a.cmd == 'install':
        result = install(a.destination, a.resume_snapshot, a.restore_tokenizer, continue_r11=a.continue_r11)
    elif a.cmd == 'backup': result = backup(a.installation, a.output, workspace=a.workspace, owned=a.owned, expected=a.expected)
    elif a.cmd == 'workspace-plan': result = workspace_plan(a.installation,a.owned,a.output,a.require_evidence)
    else:
        root = a.installation.resolve(); verify(root, INVENTORY); verify_runtime(root)
        result = status(root, root / 'state/operational.sqlite')
    print(json.dumps(result, indent=2))

if __name__ == '__main__': main()
