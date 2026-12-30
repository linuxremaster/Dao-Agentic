#!/usr/bin/env python3
"""Local capture wrapper for Muse's Tracer sandbox.

Uses existing checkpoint/run-action records. The read-only review uses the
core reader in the same SQLite snapshot. It records local mechanics only;
provider delivery, packet use, and operative reasons remain NOT ESTABLISHED.
"""
import argparse, base64, hashlib, json, os, shutil, subprocess, sys, tempfile
from contextlib import closing
from pathlib import Path
from datetime import datetime, timezone

sys.dont_write_bytecode = True
CAPTURE_REVISION = 5

def _root():
    if os.environ.get('TRACER_ROOT'): return Path(os.environ['TRACER_ROOT']).resolve()
    here=Path(__file__).resolve().parent
    for c in [here,here.parent,here.parent.parent]:
        if (c/'state/operational.sqlite').exists() and ((c/'runtime/notepad.py').exists() or (c/'notepad.py').exists()): return c
    return here
ROOT = _root()
DB = Path(os.environ.get('TRACER_DB', ROOT / 'state/operational.sqlite')).resolve()
RECEIPTS = Path(os.environ.get('TRACER_RECEIPTS', ROOT / 'evidence/checkpoint-receipts')).resolve()
def _first(*paths):
    return next((p for p in paths if p.exists()), paths[0])
CHECKPOINT = _first(ROOT/'runtime/integrations/recovery_checkpoint/checkpoint.py', ROOT/'integrations/recovery_checkpoint/checkpoint.py', Path(__file__).resolve().parent/'integrations/recovery_checkpoint/checkpoint.py')
NOTEPAD = _first(ROOT/'runtime/notepad.py', ROOT/'notepad.py', Path(__file__).resolve().parent/'notepad.py')
ENV = {**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}
for key, path in [('TRACER_DB', DB), ('TRACER_RECEIPTS', RECEIPTS), ('TRACER_ROOT', ROOT)]:
    if key in ENV:
        ENV[key] = str(path)

def run(argv, *, capture=True):
    return subprocess.run(argv, cwd=ROOT, env=ENV, text=True,
                          stdout=subprocess.PIPE if capture else None,
                          stderr=subprocess.PIPE if capture else None)

def checked(argv):
    r = run(argv)
    if r.stderr:
        sys.stderr.write(r.stderr)
    if r.returncode:
        raise SystemExit(r.returncode)
    return r

def copy_readback(source, destination):
    """Copy exact bytes privately; never replace an existing readback."""
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, 'wb') as dst, Path(source).open('rb') as src:
            shutil.copyfileobj(src, dst)
            dst.flush()
            os.fsync(dst.fileno())
    except BaseException:
        Path(destination).unlink(missing_ok=True)
        raise

def digest(x):
    raw = json.dumps(x, ensure_ascii=True, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()

def claims(target_ref):
    out = checked([sys.executable, '-B', str(NOTEPAD), '--db', str(DB), 'actions', '--target-ref', str(target_ref)]).stdout
    actions = json.loads(out)['actions']
    starts = {}
    facts = []
    for e in actions:
        a = e['action']
        if a.get('origin') != 'LOCAL_EXECUTION':
            continue
        if e['kind'] == 'action_start':
            starts[e['seq']] = a
        elif e['kind'] == 'action_result' and a.get('start_ref') in starts:
            start = starts.pop(a['start_ref'])
            fact = {'kind': 'LOCAL_PROCESS_RETURNED' if a['status'] == 'RETURNED' else 'LOCAL_WRAPPER_RAISED',
                    'start_ref': a['start_ref'], 'result_ref': e['seq'],
                    'start_sha256': digest(start), 'result_sha256': digest(a['result'])}
            if a['status'] == 'RETURNED':
                fact['returncode'] = a['result']['returncode']
            facts.append(fact)
    return facts


def review_read(target_ref, draft_ref, source_refs):
    """Read exact recorded draft/request before a manual review. No judgment or writes."""
    runtime = str(NOTEPAD.parent)
    if runtime not in sys.path:
        sys.path.insert(0, runtime)
    from notepad import Notepad
    with closing(Notepad(DB, readonly=True)) as n:
        c = n.db
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        rows=c.execute("SELECT seq,CAST(body AS BLOB) FROM events ORDER BY seq").fetchall()
        raw=dict(rows)
        def record(ref):
            if type(ref) is not int or ref not in raw:
                raise ValueError("unknown recorded event")
            return json.loads(raw[ref])
        def stamped(ref):
            e=record(ref)
            return {"event_ref":ref,"recorded_time":e.get("time"),
                    "body_sha256":hashlib.sha256(raw[ref]).hexdigest()}
        def prefix(through):
            h=hashlib.sha256()
            for seq,body in rows:
                if seq>through: break
                h.update(seq.to_bytes(8,"big")+len(body).to_bytes(8,"big")+body)
            return {"through_event_ref":through,"sha256":h.hexdigest()}
        b=record(target_ref)
        d=record(draft_ref)
        if b.get("kind")!="begin" or d.get("kind")!="action_result":
            raise ValueError("requires preparation and draft action result")
        a=d["action"]
        if (a["target_preparation_ref"]!=target_ref or a["origin"]!="LOCAL_EXECUTION"
            or a["status"]!="RETURNED" or a["result"]["returncode"]!=0):
            raise ValueError("draft requires a successful local action from this turn")
        start=record(a["start_ref"])
        if start.get("kind")!="action_start" or not target_ref<a["start_ref"]<draft_ref:
            raise ValueError("invalid draft start")
        if any(record(i).get("kind") in ("finish","abort") and
               record(i).get("turn")==b["turn"] for i in raw if i>target_ref):
            raise ValueError("manual pre-send read requires pending turn")
        draft=base64.b64decode(a["result"]["stdout_base64"],validate=True)
        # The pending event identifies the turn even when r11 stored no projection.
        packet = n.packet(expected_pending_ref=target_ref)
        projection = packet['criterion_projection']
        if packet['turn'] != b['turn']:
            raise ValueError("review target differs from pending preparation")
        if 'criterion_projection' in b:
            through = projection.get('history_through_event')
            if type(through) is not int or through != target_ref - 1:
                raise ValueError("review projection differs from pending preparation")
        elif projection.get('status') != 'PREPARATION_NOT_BOUND':
            raise ValueError("unexpected binding for historical preparation")
        context=packet["context"]
        return {"mode":"MANUAL_PRE_SEND_READ","turn":b["turn"],"preparation":stamped(target_ref),
                "context":context,
                "current_purpose":packet.get("current_purpose"),
                "purpose_declaration":packet.get("purpose_declaration"),
                "criterion_projection": packet.get("criterion_projection"),
                "previous_inference":packet.get("previous_inference"),
                "draft_start":stamped(a["start_ref"]),"draft_result":stamped(draft_ref),
                "draft_text":draft.decode("utf-8"),"draft_sha256":hashlib.sha256(draft).hexdigest(),
                "ledger_before_draft":prefix(a["start_ref"]-1),
                "ledger_at_read":prefix(rows[-1][0]),
                "prefix_encoding":"seq and byte length uint64 big-endian followed by exact body",
                "source_readbacks":[{**stamped(i),"exact_event_body":raw[i].decode("utf-8")} for i in source_refs],
                "capture_time_utc":datetime.now(timezone.utc).isoformat(),
                "native_send_hook":"NOT_ESTABLISHED","host_turn_id":"NOT_ESTABLISHED",
                "provider_delivery":"UNKNOWN"}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest='cmd', required=True)
    s.add_parser('status')
    q = s.add_parser('begin'); q.add_argument('--context', required=True); q.add_argument('--purpose', required=True); q.add_argument('--purpose-source', default='operator_request'); selection=q.add_mutually_exclusive_group(required=True); selection.add_argument('--criterion'); selection.add_argument('--continue-criterion', type=int); q.add_argument('--revise-criterion-ref', type=int); q.add_argument('--packet-out', required=True); q.add_argument('--projection-source', action='append', default=[]); q.add_argument('--correction-catalog'); q.add_argument('--correction-key')
    q = s.add_parser('action'); q.add_argument('--target-ref', type=int, required=True); q.add_argument('--criterion-observation'); q.add_argument('argv', nargs=argparse.REMAINDER)
    q = s.add_parser('claims'); q.add_argument('--target-ref', type=int, required=True); q.add_argument('--out')
    q = s.add_parser('finish'); q.add_argument('--turn', type=int, required=True); q.add_argument('--target-ref', type=int, required=True); q.add_argument('--response', required=True); q.add_argument('--decisions'); q.add_argument('--next-inference-note', required=True)
    q = s.add_parser("review-read"); q.add_argument("--target-ref", type=int, required=True); q.add_argument("--draft-ref", type=int, required=True); q.add_argument("--source-ref", type=int, action="append", default=[])
    q = s.add_parser('snapshot'); q.add_argument('--output', required=True); q.add_argument('--restore-to')
    a = p.parse_args()
    # Resolve user-supplied files in the caller's directory before entering ROOT.
    # The action command itself still runs in the installation root.
    for key in ('context', 'correction_catalog', 'criterion_observation', 'response',
                'decisions', 'next_inference_note', 'restore_to'):
        if getattr(a, key, None) is not None:
            setattr(a, key, str(Path(getattr(a, key)).absolute()))

    if a.cmd == 'status':
        r = checked([sys.executable, '-B', str(CHECKPOINT), '--db', str(DB), '--receipts', str(RECEIPTS), 'status'])
        print(r.stdout, end='')
    elif a.cmd == 'begin':
        selection = ['--criterion', a.criterion] if a.continue_criterion is None else ['--continue-criterion', str(a.continue_criterion)]
        if a.revise_criterion_ref is not None:
            selection += ['--revise-criterion-ref', str(a.revise_criterion_ref)]
        for flag in ('correction_catalog', 'correction_key'):
            value = getattr(a, flag)
            if value is not None:
                selection += ['--' + flag.replace('_','-'), value]
        for ref in a.projection_source:
            selection += ['--projection-source', ref]
        r = checked([sys.executable, '-B', str(CHECKPOINT), '--db', str(DB), '--receipts', str(RECEIPTS), 'run', 'begin',
                     '--context', a.context, '--purpose', a.purpose, '--purpose-source', a.purpose_source, *selection])
        packet = json.loads(r.stdout)
        ref = packet['criterion_projection']['history_through_event'] + 1
        try:
            Path(a.packet_out).write_text(r.stdout, encoding='utf-8')
        except OSError as exc:
            p.error(f"turn {packet['turn']} prepared at event {ref}, packet export failed: {exc}. "
                    f"Recover with tracer packet using TRACER_DB={DB}")
        print(json.dumps({'turn': packet['turn'], 'begin_ref': ref, 'packet': a.packet_out}, indent=2))
    elif a.cmd == 'action':
        argv = a.argv[1:] if a.argv[:1] == ['--'] else a.argv
        if not argv:
            raise SystemExit('action command required after --')
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(argv, f); argv_path = f.name
        try:
            flags = ['--criterion-observation', a.criterion_observation] if a.criterion_observation else []
            r = checked([sys.executable, '-B', str(NOTEPAD), '--db', str(DB), 'run-action', '--target-ref', str(a.target_ref), '--argv', argv_path, *flags])
        finally:
            os.unlink(argv_path)
        result = json.loads(r.stdout)
        sys.stdout.write(base64.b64decode(result.get('stdout_base64', '')).decode('utf-8', 'replace'))
        sys.stderr.write(base64.b64decode(result.get('stderr_base64', '')).decode('utf-8', 'replace'))
        print(json.dumps({'start_ref': result['start_ref'], 'result_ref': result['result_ref'], 'returncode': result['returncode']}), file=sys.stderr)
        raise SystemExit(result['returncode'])
    elif a.cmd == 'claims':
        facts = claims(a.target_ref)
        text = json.dumps(facts, indent=2) + '\n'
        if a.out:
            Path(a.out).write_text(text, encoding='utf-8')
        print(text, end='')
    elif a.cmd == 'finish':
        facts = claims(a.target_ref)
        with tempfile.NamedTemporaryFile('w', suffix='.json', delete=False, encoding='utf-8') as f:
            json.dump(facts, f); claims_path = f.name
        argv = [sys.executable, '-B', str(CHECKPOINT), '--db', str(DB), '--receipts', str(RECEIPTS), 'run', 'finish',
                '--turn', str(a.turn), '--target-ref', str(a.target_ref),
                '--response', a.response, '--operational-claims', claims_path,
                '--next-inference-note', a.next_inference_note]
        if a.decisions:
            argv += ['--decisions', a.decisions]
        try:
            r = checked(argv)
        finally:
            os.unlink(claims_path)
        print(r.stdout, end='')
    elif a.cmd == "review-read":
        print(json.dumps(review_read(a.target_ref, a.draft_ref, a.source_ref), ensure_ascii=True))
    elif a.cmd == 'snapshot':
        install_db = (ROOT / 'state' / 'operational.sqlite').resolve()
        if DB.resolve() != install_db:
            p.error('snapshot database differs from installation database; no backup written')
        output = Path(a.output).resolve()
        readback = output.with_suffix('.readback.zip') if output.suffix == '.zip' else Path(str(output) + '.readback')
        if readback.exists() or readback.is_symlink():
            p.error('readback destination already exists; choose a new output path')
        r = checked([sys.executable, '-B', str(ROOT / 'install.py'), 'backup', '--installation', str(ROOT), '--output', str(output)])
        result = json.loads(r.stdout)
        copy_readback(output, readback)
        h = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
        result.update({'readback': str(readback), 'readback_sha256': h(readback), 'exact_readback': h(output) == h(readback)})
        if a.restore_to:
            with tempfile.TemporaryDirectory() as t:
                subprocess.run([sys.executable, '-m', 'zipfile', '-e', str(readback), t], check=True, env=ENV)
                rr = checked([sys.executable, '-B', str(Path(t) / 'install.py'), 'install', '--destination', a.restore_to, '--resume-snapshot'])
                result['restored'] = json.loads(rr.stdout)
        print(json.dumps(result, indent=2))

if __name__ == '__main__':
    main()
