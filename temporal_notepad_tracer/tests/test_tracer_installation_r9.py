"""Disposable installation/recovery regressions; all messages and actions are synthetic."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = (ROOT.parent / 'archive/before-tracer-root-2026-12-18/testing'
           / 'TEMPORAL_NOTEPAD_TRACER_INSTALLATION_v0.6.13-r9'
           / 'Dao-Temporal-Notepad-Tracer-v0.6.13-r9-installation.zip')


class InstallationR9Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.package = self.root / 'package'
        with zipfile.ZipFile(ARCHIVE) as z:
            z.extractall(self.package)
        self.installation = self.root / 'installed'
        self.call(self.package / 'install.py', 'install', '--destination', self.installation)
        self.runtime = self.installation / 'runtime'
        self.db = self.installation / 'state/operational.sqlite'
        self.env = {k: v for k, v in os.environ.items() if k not in ('PYTHONDONTWRITEBYTECODE', 'PYTHONPYCACHEPREFIX')}

    def call(self, script, *args):
        p = subprocess.run([sys.executable, str(script), *map(str, args)], check=True,
                           text=True, capture_output=True, env=getattr(self, 'env', None))
        return json.loads(p.stdout)

    def core(self, *args):
        return self.call(self.runtime / 'notepad.py', '--db', self.db, *args)

    def evidence(self, name, value, structured=False):
        p = self.installation / 'evidence' / name
        p.write_text(json.dumps(value) if structured else value, encoding='utf-8')
        return p

    @staticmethod
    def rows(db):
        with sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True) as c:
            return c.execute('SELECT seq,CAST(body AS BLOB) FROM events ORDER BY seq').fetchall()

    def test_action_capture_pending_snapshot_and_exact_restore(self):
        context = self.evidence('request.json', [{'id': 'operator_request', 'role': 'user', 'content': 'synthetic request'}], True)
        packet = self.core('begin', '--context', context, '--criterion', 'synthetic recovery')
        begin = self.core('view')['pending_packet_ref']
        argv = self.evidence('argv.json', [sys.executable, '-c', "print('synthetic draft')"], True)
        action = self.core('run-action', '--target-ref', begin, '--argv', argv)
        review = self.call(self.runtime / 'local_capture.py', 'review-read', '--target-ref', begin,
                           '--draft-ref', action['result_ref'])
        self.assertEqual(review['draft_text'], 'synthetic draft\n')
        self.assertEqual(review['native_send_hook'], 'NOT_ESTABLISHED')
        reply = self.evidence('reply.txt', 'synthetic reply')
        note = self.evidence('note.txt', 'carry exact note\n')
        self.core('finish', '--turn', packet['turn'], '--response', reply, '--next-inference-note', note)
        self.core('begin', '--context', context, '--criterion', 'synthetic abort')
        self.core('abort', '--turn', 2, '--reason', 'synthetic interruption', '--next-inference-note', note)
        self.core('begin', '--context', context, '--criterion', 'pending snapshot')
        view = self.call(self.runtime / 'operational_handoff.py', 'emergency', '--db', self.db)
        self.assertEqual(view['closed_turns'], 2)
        self.assertIsNotNone(view['pending_begin_ref'])
        self.assertEqual(view['next_inference_note'], 'carry exact note\n')
        self.assertEqual(view['constraint_status'], 'NOT_SUPPLIED')
        self.evidence('HANDOFF-test.md', 'Synthetic fixture: retain pending packet; no host delivery claim.\n')
        before_rows = self.rows(self.db)
        before_view = self.core('view')
        self.call(self.runtime / 'trace_graph.py', '--db', self.db, '--resume')
        self.call(self.installation / 'install.py', 'inspect', '--installation', self.installation)
        backup = self.root / 'snapshot.zip'
        self.call(self.installation / 'install.py', 'backup', '--installation', self.installation, '--output', backup)
        extracted = self.root / 'snapshot'
        with zipfile.ZipFile(backup) as z:
            z.extractall(extracted)
        restored = self.root / 'restored'
        self.call(extracted / 'install.py', 'install', '--destination', restored, '--resume-snapshot')
        self.call(restored / 'install.py', 'inspect', '--installation', restored)
        self.assertEqual(self.rows(restored / 'state/operational.sqlite'), before_rows)
        self.assertEqual(self.rows(self.db), before_rows)
        restored_view = self.call(restored / 'runtime/notepad.py', '--db', restored / 'state/operational.sqlite', 'view')
        self.assertEqual(restored_view, before_view)
        original_files = {p.relative_to(self.installation / 'evidence'): p.read_bytes()
                          for p in (self.installation / 'evidence').rglob('*') if p.is_file()}
        restored_files = {p.relative_to(restored / 'evidence'): p.read_bytes()
                          for p in (restored / 'evidence').rglob('*') if p.is_file()}
        self.assertEqual(restored_files, original_files)
        self.assertEqual(list(self.runtime.rglob('*.pyc')), [])

    def test_plain_bridge_closure_without_note_keeps_package_verifiable(self):
        request = self.evidence('host-request.json', {'channel': 'chatgpt', 'author': 'user', 'message_id': 'synthetic-request',
                                                     'content': {'text': 'synthetic request'}}, True)
        reply = self.evidence('host-reply.json', {'channel': 'chatgpt', 'author': 'aeon', 'message_id': 'synthetic-reply',
                                                 'content': {'text': 'synthetic reply'}}, True)
        bridge = self.runtime / 'integrations/chat_feedback/chat_feedback.py'
        packet = self.call(bridge, '--tracer-dir', self.runtime, '--db', self.db, 'chat-begin', '--request', request, '--criterion', 'synthetic host binding')
        receipt = self.call(bridge, '--tracer-dir', self.runtime, '--db', self.db, 'chat-finish', '--turn', packet['turn'],
                            '--request-id', 'synthetic-request', '--reply', reply)
        self.assertEqual(receipt['status'], 'MATCH')
        handoff = self.call(self.runtime / 'operational_handoff.py', 'state', '--db', self.db)
        self.assertIsNone(handoff['next_inference_note'])
        self.assertEqual(handoff['next_inference_note_status'], 'NOT_SUPPLIED')
        self.call(self.installation / 'install.py', 'inspect', '--installation', self.installation)
        self.call(self.installation / 'install.py', 'backup', '--installation', self.installation, '--output', self.root / 'bridge-snapshot.zip')
        self.assertEqual(list(self.runtime.rglob('*.pyc')), [])


    def test_wrapper_checkpoint_visibility_and_snapshot_readback_preservation(self):
        context = self.evidence('wrapper-request.json', [{'id': 'operator_request', 'role': 'user',
                                'content': 'synthetic request'}], True)
        reply = self.evidence('wrapper-reply.txt', 'synthetic reply')
        note = self.evidence('wrapper-note.txt', '')
        for turn in range(1, 10):
            self.core('begin', '--context', context, '--criterion', 'synthetic milestone')
            self.core('finish', '--turn', turn, '--response', reply, '--next-inference-note', note)
        wrapper = self.runtime / 'local_capture.py'
        begin = subprocess.run([sys.executable, '-B', str(wrapper), 'begin', '--context', str(context),
                               '--purpose', 'synthetic request', '--criterion', 'synthetic milestone',
                               '--packet-out', str(self.installation / 'evidence/packet.json')],
                              check=True, capture_output=True, text=True)
        packet = json.loads(begin.stdout)
        self.assertEqual(len(begin.stderr.splitlines()), 2)
        finish = subprocess.run([sys.executable, '-B', str(wrapper), 'finish', '--turn', str(packet['turn']),
                                '--target-ref', str(packet['begin_ref']), '--response', str(reply),
                                '--next-inference-note', str(note)], check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(finish.stderr.splitlines()[-1])['due_milestone'], 10)
        occupied = self.root / 'occupied.readback.zip'
        occupied.write_bytes(b'retain this recovery')
        refused = subprocess.run([sys.executable, '-B', str(wrapper), 'snapshot', '--output',
                                  str(self.root / 'occupied.zip')], capture_output=True, text=True)
        self.assertNotEqual(refused.returncode, 0)
        self.assertEqual(occupied.read_bytes(), b'retain this recovery')
        self.assertFalse((self.root / 'occupied.zip').exists())
        rows = self.rows(self.db)
        restored = self.root / 'wrapper-restored'
        result = self.call(wrapper, 'snapshot', '--output', self.root / 'fresh.zip', '--restore-to', restored)
        self.assertTrue(result['exact_readback'])
        self.assertEqual(self.rows(restored / 'state/operational.sqlite'), rows)
        self.assertEqual(self.rows(self.db), rows)


if __name__ == '__main__':
    unittest.main()
