import base64
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from notepad import Notepad

ROOT = Path(__file__).resolve().parent

class ActionRecordingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'actions.db'
        self.n = Notepad(self.db)
        self.addCleanup(self.n.close)
        self.n.init('Action recording test')
        self.n.begin([{'id': 'q', 'role': 'user', 'content': 'Run the command'}], 'execute')

    def test_real_execution_and_evidence(self):
        r = self.n.run_action(2, [sys.executable, '-c', 'import sys; print("actual"); sys.stderr.write("err"); sys.exit(3)'])
        self.assertEqual(r['returncode'], 3)
        self.assertEqual(base64.b64decode(r['stdout_base64']), b'actual\n')
        self.assertEqual(base64.b64decode(r['stderr_base64']), b'err')
        self.assertEqual([e['kind'] for e in self.n.history()], ['init','begin','action_start','action_result'])
        self.n.finish(1, 'exit 3', decisions=[{'decision':'report exit','rationale':'process result','status':'JUSTIFICATION_REPORTED','evidence':[{'event_ref':r['result_ref'],'block_id':None}]}])
        other = Notepad(self.db, readonly=True)
        try:
            self.assertEqual(other.actions(2)['actions'][1]['action']['result']['returncode'], 3)
            self.assertEqual(other.state()['latest_closure_evidence_binding']['decisions'][0]['resolved_sources'][0]['origin'], 'LOCAL_EXECUTION')
        finally:
            other.close()

    def test_import_and_unfinished_are_not_execution(self):
        start = self.n.import_action_start(2, 'connector.search', {'q':'x'})
        self.assertEqual(self.n.actions(2)['actions'][0]['action']['origin'], 'PARTICIPANT_IMPORTED')
        self.assertEqual(len(self.n.actions(2)['actions']), 1)
        with self.assertRaises(ValueError):
            self.n._action_result(start, 'RETURNED', {}, 'LOCAL_EXECUTION')
        end = self.n.import_action_result(start, 'RETURNED', {'text':'supplied'})
        with self.assertRaises(ValueError):
            self.n.import_action_result(start, 'RETURNED', {})
        self.n.abort(1, 'test')
        self.assertEqual(self.n.actions(2)['actions'][1]['seq'], end)
        with self.assertRaises(ValueError):
            self.n.run_action(2, [sys.executable, '-c', 'pass'])

    def test_launch_failure_retained(self):
        with self.assertRaises(FileNotFoundError):
            self.n.run_action(2, [str(Path(self.tmp.name) / 'nonexistent')])
        self.assertEqual(self.n.actions(2)['actions'][-1]['action']['status'], 'RAISED')

    def test_old_writer_and_raw_bytes(self):
        old = Path(self.tmp.name) / 'old.db'
        predecessor = ROOT.parent / 'TEMPORAL_NOTEPAD_TRACER_v0.6.10'
        subprocess.run([sys.executable, '-c', "from notepad import Notepad; import sys; n=Notepad(sys.argv[1]); n.init('old'); n.begin([{'id':'q','role':'user','content':'x'}]); n.close()", str(old)], cwd=predecessor, check=True)
        n = Notepad(old)
        try:
            before = [n.raw_event(i) for i in (1,2)]
            n.run_action(2, [sys.executable, '-c', 'pass'])
            n.finish(1, 'done')
            self.assertEqual(before, [n.raw_event(i) for i in (1,2)])
            self.assertFalse(n.state()['pending'])
        finally:
            n.close()

    def test_replay_rejects_wrong_target(self):
        start = self.n.import_action_start(2,'host',{})
        result = self.n.import_action_result(start,'RETURNED',{})
        record = self.n.event(result)
        record.pop('seq')
        record['action']['target_preparation_ref'] = 1
        self.n.db.execute('UPDATE events SET body=? WHERE seq=?', (json.dumps(record), result))
        with self.assertRaises(ValueError):
            self.n.state()
