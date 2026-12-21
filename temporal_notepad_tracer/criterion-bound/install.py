#!/usr/bin/env python3
"""Offline installation, snapshot and restoration of the pinned Tracer package."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import zipfile
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parent
PIN = '9a2d1eec45ef3e7b9c6d906d42356ca633c1914b5f0f3305170894baada26806'
INVENTORY = 'BUNDLE_SHA256SUMS.txt'
BASE = ('runtime', 'seed', 'history', 'install.py', 'START_HERE.md', 'LICENSE',
        'tracer', 'chat_feedback.py', 'codex_feedback_hook.py', 'CODEX_HOOKS.md',
        'codex-hooks.example.json', 'policy', 'AUDIT.md', 'owned_chat_hooks.py',
        'OWNED_CHAT_HOOKS.md', 'test_owned_chat_hooks.py',
        'local_chat_host.py', 'test_local_chat_host.py', 'LOCAL_CHAT_HOST.md')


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


def install(destination, resume_snapshot):
    verify(ROOT, INVENTORY)
    verify_runtime(ROOT)
    source = ROOT / ('snapshot/state.sqlite' if resume_snapshot else 'seed/initial.sqlite')
    require(source.is_file(), 'requested database not found; no implicit new run')
    destination = destination.resolve()
    require(not destination.exists(), 'destination already exists; use a new directory')
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.mkdir(mode=0o700)
    try:
        copy_base(ROOT, destination)
        (destination / 'state').mkdir(mode=0o700)
        (destination / 'evidence').mkdir(mode=0o700)
        sqlite_copy(source, destination / 'state/operational.sqlite')
        if resume_snapshot and (ROOT / 'snapshot/evidence').exists():
            list(files(ROOT / 'snapshot/evidence'))
            shutil.copytree(ROOT / 'snapshot/evidence', destination / 'evidence', dirs_exist_ok=True)
        verify_runtime(destination)
        result = status(destination, destination / 'state/operational.sqlite')
        # Immutable installation inventory, separate from changing live data.
        with tempfile.TemporaryDirectory() as t:
            base = Path(t); copy_base(destination, base); write_inventory(base)
            shutil.copy2(base / INVENTORY, destination / INVENTORY)
        return {'installation': str(destination), 'database': str(destination / 'state/operational.sqlite'), **result}
    except BaseException:
        shutil.rmtree(destination)
        raise


def backup(installation, output):
    installation, output = installation.resolve(), output.resolve()
    verify(installation, INVENTORY)
    verify_runtime(installation)
    require(not output.exists(), 'backup destination already exists')
    require(not output.is_relative_to(installation), 'store the backup outside the live installation directory')
    require(output.parent.is_dir(), 'backup parent directory missing')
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
        result = status(stage, snap / 'state.sqlite')
        require(receipt['last_event'] == result['last_event'], 'backup receipt disagrees with snapshot')
        (snap / 'metadata.json').write_text(json.dumps({'captured_utc': datetime.now(timezone.utc).isoformat(),
            'source_database': str(source), 'format': '0.6.13', 'package_revision': 10,
            'scope': 'single-writer snapshot; evidence files must not be edited during backup', **result}, indent=2)+'\n')
        write_inventory(stage)
        verify(stage, INVENTORY, exact=True)
        tempzip = Path(t) / 'snapshot.zip'
        with zipfile.ZipFile(tempzip, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for p in files(stage): z.write(p, p.relative_to(stage).as_posix())
        with zipfile.ZipFile(tempzip) as z:
            require(z.testzip() is None, 'archive CRC error')
        os.chmod(tempzip, 0o600)
        os.link(tempzip, output)
    return {'backup': str(output), 'sha256': digest(output), 'bytes': output.stat().st_size, **result}


def main():
    os.umask(0o077)
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest='cmd', required=True)
    q = s.add_parser('install'); q.add_argument('--destination', type=Path, required=True); q.add_argument('--resume-snapshot', action='store_true')
    q = s.add_parser('backup'); q.add_argument('--installation', type=Path, required=True); q.add_argument('--output', type=Path, required=True)
    q = s.add_parser('inspect'); q.add_argument('--installation', type=Path, required=True)
    a = p.parse_args()
    if a.cmd == 'install': result = install(a.destination, a.resume_snapshot)
    elif a.cmd == 'backup': result = backup(a.installation, a.output)
    else:
        root = a.installation.resolve(); verify(root, INVENTORY); verify_runtime(root)
        result = status(root, root / 'state/operational.sqlite')
    print(json.dumps(result, indent=2))

if __name__ == '__main__': main()
