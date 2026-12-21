"""Runnable Linux host for the Tracer hooks, without a provider dependency."""
import argparse
from contextlib import closing, contextmanager
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import uuid

from owned_chat_hooks import ChatHooks, ROOT, VisibleReply

from turn_collector import snapshot

RUN = 'local-chat-host'

HOST_SCHEMA = """CREATE TABLE reply (
    request_id TEXT PRIMARY KEY, reply_id TEXT UNIQUE NOT NULL,
    body TEXT NOT NULL, sent_at TEXT NOT NULL
)"""


def db(path, *, mode):
    return closing(sqlite3.connect(path.as_uri() + '?mode=' + mode, uri=True))


def initialize(space):
    space.mkdir(mode=0o700, parents=False, exist_ok=False)
    host_db = space/'visible.sqlite'
    host_db.touch(mode=0o600, exist_ok=False)
    with db(host_db, mode='rw') as con, con:
        con.execute(HOST_SCHEMA)
    subprocess.run([str(ROOT/'tracer'), 'init', '--purpose',
                    'Preserve criterion-linked corrections across handler processes'],
                   env={**os.environ, 'TRACER_DB': str(space/'ledger.sqlite')},
                   stdout=subprocess.DEVNULL, check=True)
    hooks(space).initialize_witness()
    change_capture(space, default=True)


def hooks(space, *, enabled=True):
    return ChatHooks(space/'ledger.sqlite', space/'witness',
                     run=RUN, enabled=enabled)


@contextmanager
def serial(space):
    with (space/'handler.lock').open('a+b') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def state(con):
    # Adopt legacy local-host workspaces with default ON; no ledger migration.
    if con.execute('SELECT run FROM identity').fetchall() != [(RUN,)]:
        raise ValueError('witness run mismatch')
    current = con.execute('SELECT enabled FROM mode ORDER BY seq DESC LIMIT 1').fetchone()
    has_config = con.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='capture_default'").fetchone()
    default = (con.execute('SELECT enabled FROM capture_default WHERE singleton=1').fetchone()
               if has_config else (1,))
    if current not in ((0,), (1,)) or default not in ((0,), (1,)):
        raise ValueError('invalid capture configuration')
    return bool(default[0]), bool(current[0])


def change_capture(space, *, default=None, turn=None):
    path = space/'witness'/'host.db'
    if default is None and turn is None:
        with db(path, mode='ro') as con, con:
            con.execute('BEGIN')
            return state(con)
    with db(path, mode='rw') as con, con:
        con.execute('BEGIN IMMEDIATE')
        configured, current = state(con)
        if default is not None:
            con.execute('CREATE TABLE IF NOT EXISTS capture_default ('
                        'singleton INTEGER PRIMARY KEY CHECK(singleton=1), '
                        'enabled INTEGER NOT NULL CHECK(enabled IN (0,1)))')
            con.execute('INSERT INTO capture_default VALUES (1,?) '
                        'ON CONFLICT(singleton) DO UPDATE SET enabled=excluded.enabled',
                        (default,))
            configured = default
        effective = configured if turn is None else turn
        if effective != current:
            # A mode edge carries no turn ID, request text or receipt.
            con.execute('INSERT INTO mode(enabled) VALUES (?)', (effective,))
        return configured, effective


def read_visible(space, value, *, request=False):
    key = 'request_id' if request else 'reply_id'
    with db(space/'visible.sqlite', mode='ro') as con:
        row = con.execute(f'SELECT request_id,reply_id,body,sent_at FROM reply WHERE {key}=?',
                          (value,)).fetchone()
    return None if row is None else VisibleReply(*row)


def submit(space, args):
    if not args.backend:
        raise ValueError('give a local backend command after --backend')
    text = args.text if args.text is not None else sys.stdin.read()
    with serial(space):
        previous = read_visible(space, args.id, request=True)
        if previous is not None:
            return {'status':'ALREADY_PUBLISHED', 'reply_id':previous.reply_id,
                    'text':previous.text, 'capture':'NOT_RECHECKED'}

        def generate(prompt, correction):
            payload = {'text':prompt, 'correction':correction}
            result = subprocess.run(args.backend, input=json.dumps(payload), text=True,
                                    encoding='utf-8', stdout=subprocess.PIPE,
                                    stderr=subprocess.PIPE, check=True, timeout=60)
            if not result.stdout:
                raise ValueError('backend returned no text')
            return result.stdout

        def send(draft):
            rid = uuid.uuid4().hex
            stamp = datetime.now(timezone.utc).isoformat()
            with db(space/'visible.sqlite', mode='rw') as con, con:
                con.execute('INSERT INTO reply VALUES (?,?,?,?)', (args.id,rid,draft,stamp))
            # The committed row, not the draft, is what the readback consumes.
            return rid

        requested = None if args.automation is None else args.automation == 'on'
        try:
            default, current = change_capture(space)
            should_enable = default if requested is None else requested
            if should_enable != current:
                change_capture(space, turn=should_enable)
            available = True
        except (OSError, ValueError, sqlite3.Error):
            # Never capture if we cannot verify the mode. Ordinary chat can proceed.
            default = should_enable = available = False
        result = None
        try:
            result = hooks(space, enabled=should_enable).handle(
                args.id,text,generate=generate,send=send,
                read_visible=lambda rid: read_visible(space,rid),
                criterion=args.criterion,continue_ref=args.continue_ref,
                catalog=args.catalog,key=args.key,require_correction=args.require_correction)
            result['automation'] = ('on' if should_enable else 'off') if available else 'unknown'
            if not available:
                if result['status'] == 'OFF':
                    result['status'] = 'UNKNOWN_WITNESS'
                elif result['status'] == 'HELD':
                    result['pre_reply'] = 'UNKNOWN_WITNESS'
        finally:
            if available and should_enable != default:
                try:
                    change_capture(space, turn=default)
                except (OSError, ValueError, sqlite3.Error):
                    # Default remains intact; the next call repairs the effective mode.
                    # Never turn a published reply into a retry because restoration failed.
                    if result is not None:
                        result['mode_restore'] = 'UNVERIFIED'
        persisted = None
        if result.get('reply_id'):
            persisted = read_visible(space,result['reply_id'])
            if persisted is not None:
                result['text'] = persisted.text
        if should_enable:
            try:
                host=space/'witness'/'host.db'
                with db(host,mode='ro') as con:
                    witnessed=con.execute('SELECT 1 FROM seen WHERE id=?',(args.id,)).fetchone() is not None
                result['evidence_index']=snapshot(space/'ledger.sqlite',args.id,
                                                  local_reply=persisted,witnessed=witnessed)
            except (OSError, ValueError, KeyError, TypeError, sqlite3.Error):
                result['evidence_index']={'status':'UNAVAILABLE'}
        return result


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    commands = parser.add_subparsers(dest='cmd', required=True)
    commands.add_parser('init')
    commands.add_parser('report')
    control = commands.add_parser('automation', help='inspect or set the local capture default')
    control.add_argument('setting', choices=['status','on','off'])
    read = commands.add_parser('read')
    read.add_argument('--id', required=True)
    send = commands.add_parser('send')
    send.add_argument('--id', required=True)
    send.add_argument('--text', help='or read request from stdin')
    mode = send.add_mutually_exclusive_group()
    mode.add_argument('--criterion')
    mode.add_argument('--continue-ref', type=int)
    send.add_argument('--catalog', type=Path)
    send.add_argument('--key')
    send.add_argument('--require-correction', action='store_true')
    switch = send.add_mutually_exclusive_group()
    switch.add_argument('--automation', choices=['on','off'], help='override for this turn')
    switch.add_argument('--off', dest='automation', action='store_const', const='off',
                        help='alias for --automation off')
    send.add_argument('--backend', nargs=argparse.REMAINDER)
    args=parser.parse_args()
    space=args.workspace.resolve()
    try:
        if args.cmd=='init':
            initialize(space)
            result={'status':'READY'}
        elif args.cmd=='report':
            result=hooks(space).report()
        elif args.cmd=='automation':
            with serial(space):
                chosen = None if args.setting=='status' else args.setting=='on'
                default, effective = change_capture(space, default=chosen)
                result={'default':'on' if default else 'off',
                        'last_recorded_mode':'on' if effective else 'off'}
        elif args.cmd=='read':
            v=read_visible(space,args.id,request=True)
            result={'status':'NOT_PUBLISHED'} if v is None else {'status':'PUBLISHED', **vars(v)}
        else:
            result=submit(space,args)
    except (OSError, ValueError, subprocess.SubprocessError, sqlite3.Error) as exc:
        # No backend stderr or submitted text in diagnostics.
        print(json.dumps({'status': 'NOT_COMPLETED', 'error_type':type(exc).__name__}),
              file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
