"""Explicit chat feedback using the existing Tracer event stream."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
# Bridge v0.3.1: suppress cache writes before importing the selected runtime.
sys.dont_write_bytecode = True
import tempfile

# Select the actual installed Tracer explicitly; no implicit version promotion.

NAME = 'chatgpt_visible_reply'


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def message(path, author):
    raw = sys.stdin.buffer.read() if path == '-' else Path(path).read_bytes()
    m = json.loads(raw)
    require(isinstance(m, dict) and m.get('channel') == 'chatgpt'
            and m.get('author') == author and isinstance(m.get('message_id'), str)
            and bool(m['message_id']) and isinstance(m.get('content'), dict)
            and isinstance(m['content'].get('text'), str), 'expected a ChatGPT message readback')
    return m['message_id'], m['content']['text']


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def backup(source, dest):
    dest = Path(dest)
    require(not dest.exists() and dest.resolve() != source, 'choose a new backup file')
    fd, tmp = tempfile.mkstemp(prefix='.tracer-backup-', dir=dest.parent)
    os.close(fd)
    try:
        with sqlite3.connect(source.as_uri() + '?mode=ro', uri=True) as src, sqlite3.connect(tmp) as dst:
            src.backup(dst)
            require(dst.execute('pragma integrity_check').fetchone() == ('ok',), 'backup integrity failed')
            last = dst.execute('select max(seq) from events').fetchone()[0]
        os.link(tmp, dest)
    finally:
        os.unlink(tmp)
    return {'last_event': last}


def begin(n, args):
    ident, body = message(args.request, 'user')
    blocks = [{'id': ident, 'role': 'user', 'content': body}]
    events = n.history()
    require(not any(e['kind'] == 'begin' and e['packet']['context']
                    and e['packet']['context'][0]['role'] == 'user'
                    and e['packet']['context'][0]['id'] == ident for e in events),
            'request ID already recorded; recover its existing preparation')
    for ref in args.recover:
        event = n.event(ref)
        require(event['kind'] == 'finish', 'recovery must identify a prior reply event')
        blocks.append({'id': f"tracer-finish-event-{event['seq']}", 'role': 'assistant',
                       'content': event['response']})
    from notepad import KEEP, projection_ref, select_correction
    refs = [projection_ref(x) for x in getattr(args, 'projection_source', [])]
    for number in args.recover:
        ref = {'event_ref': number, 'block_id': None}
        if ref not in refs:
            refs.append(ref)
    continued = getattr(args, 'continue_criterion', None)
    import inspect
    selection=({'selection_mode':'CAPTURE_ONLY'} if getattr(args,'capture_only',False)
               and 'selection_mode' in inspect.signature(n.begin).parameters else {})
    return n.begin(blocks, KEEP if continued is not None or getattr(args, 'capture_only', False) else args.criterion, feedback=False,
                   cycles=args.recover_sequence, continue_criterion_ref=continued,
                   revise_criterion_ref=getattr(args, 'revise_criterion_ref', None), projection_sources=refs,
                   correction_card=select_correction(args.correction_catalog, args.correction_key),**selection)


def _primary():
    # Use this bridge's adapter with the already imported, explicitly selected
    # core. This does not replace or promote that runtime's Notepad implementation.
    companion=Path(__file__).resolve().parents[2]
    require((companion/'protocol_bridge.py').is_file(), 'bridge companion is missing')
    sys.path.insert(0,str(companion))
    import protocol_bridge
    return protocol_bridge


def bindings(events):
    return _primary().bindings(events)


def finish(n,args):
    from types import SimpleNamespace
    values=vars(args).copy()
    values['_strict_note_conflicts']=True
    values['_capture_only']=True
    values['next_inference_note']=(Path(args.next_inference_note).read_bytes().decode('utf-8')
                                   if args.next_inference_note is not None else None)
    return _primary().finish(n,SimpleNamespace(**values))


def readback(n,args,observed=None):
    # Preserve legacy two-field observed API; root adds optional host timing.
    return _primary().readback(n,args,observed=(*observed,None) if observed else None)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--db', required=True)
    p.add_argument('--tracer-dir', required=True, type=Path)
    sub = p.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('chat-begin')
    a.add_argument('--request', required=True)
    sel = a.add_mutually_exclusive_group(required=True)
    sel.add_argument('--criterion'); sel.add_argument('--continue-criterion', type=int); sel.add_argument('--capture-only', action='store_true')
    a.add_argument('--revise-criterion-ref', type=int)
    a.add_argument('--recover', type=int, action='append', default=[])
    a.add_argument('--projection-source', action='append', default=[])
    a.add_argument('--correction-catalog'); a.add_argument('--correction-key')
    a.add_argument('--recover-sequence', type=int, action='append', default=[])
    a = sub.add_parser('chat-finish')
    a.add_argument('--request-id', required=True)
    a.add_argument('--turn', required=True, type=int)
    a.add_argument('--reply', required=True)
    a.add_argument('--next-inference-note', help='UTF-8 note file for the next preparation (v0.6.13+)')
    a = sub.add_parser('chat-readback')
    a.add_argument('--reply', required=True)
    a = sub.add_parser('backup')
    a.add_argument('--output', required=True)
    args = p.parse_args()
    db = Path(args.db).resolve()
    try:
        core = args.tracer_dir.resolve()
        require((core / 'notepad.py').is_file(), 'selected Tracer source is missing')
        sys.path.insert(0, str(core))
        from notepad import Notepad, VERSION
        require(VERSION in ('0.6.11', '0.6.12', '0.6.13'), 'unsupported Tracer version')
        require(getattr(args, 'next_inference_note', None) is None or VERSION == '0.6.13',
                'inference notes require Tracer v0.6.13')
        require(db.is_file(), 'live database is missing; restore it or initialize a new one explicitly')
        if args.cmd == 'backup':
            result = backup(db, args.output)
        else:
            n = Notepad(db, readonly=(args.cmd == 'chat-readback'))
            try:
                result = {'chat-begin': begin, 'chat-finish': finish,
                          'chat-readback': readback}[args.cmd](n, args)
            finally:
                n.close()
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, sqlite3.Error, KeyError, TypeError, ImportError) as exc:
        p.exit(1, f'tracer: {exc}\n')


if __name__ == '__main__':
    main()
