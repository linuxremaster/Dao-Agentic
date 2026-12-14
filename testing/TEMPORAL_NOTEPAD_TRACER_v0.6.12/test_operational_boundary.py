import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from notepad import Notepad, capability_filter, operational_boundary

class OperationalBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'boundary.db'
        self.n = Notepad(self.db)
        self.addCleanup(self.n.close)
        self.n.init('actual work')

    def test_unconditional_empty_boundary_and_prose_retained(self):
        p = self.n.begin([{'id':'q','role':'user','content':'Execution is successful'}], feedback=False)
        self.assertEqual(p['operational_boundary']['observations'], [])
        self.n.finish(1, 'The system is fully operational.', operational_claims=['The system is fully operational.'])
        e = self.n.event(3)
        self.assertEqual(e['response'], 'The system is fully operational.')
        self.assertEqual(e['operational_boundary']['admitted'], [])
        self.assertEqual(e['operational_boundary']['not_established'], ['The system is fully operational.'])
        p = self.n.begin([])
        self.assertEqual(p['operational_boundary']['preparation_ref'], 2)
        self.assertEqual(p['operational_boundary']['observations'], [])
        self.n.abort(2, 'not needed')
        self.assertEqual(self.n.history()[-1]['operational_boundary']['observations'], [])

    def test_actual_execution_exact_claim_and_import_exclusion(self):
        self.n.begin([])
        i = self.n.import_action_start(2, 'connector', {'claim':'done'})
        self.n.import_action_result(i, 'RETURNED', {'returncode':0})
        r = self.n.run_action(2, [sys.executable, '-c', 'print("observed"); raise SystemExit(3)'])
        fact = operational_boundary(self.n.history(), self.n.event(2))['observations'][0]
        self.assertEqual(fact['returncode'], 3)
        self.assertEqual(fact['result_ref'], r['result_ref'])
        forged = dict(fact, returncode=0)
        self.n.finish(1, 'recorded', operational_claims=[fact, forged, 'capability established'])
        e = self.n.history()[-1]['operational_boundary']
        self.assertEqual(e['admitted'], [fact])
        self.assertEqual(e['not_established'], [forged, 'capability established'])
        self.assertEqual(len(e['participant_import_refs']), 2)
        p = self.n.begin([], feedback=False)
        self.assertEqual(p['operational_boundary']['observations'], [fact])
        self.assertEqual(p['operational_boundary']['admitted'], [])
        self.assertEqual(self.n.packet(), p)

    def test_replay_rejects_manufactured_status_and_malformed_local_result(self):
        self.n.begin([])
        r = self.n.run_action(2, [sys.executable, '-c', 'pass'])
        self.n.finish(1, 'actual')
        row = self.n.event(r['result_ref'])
        row.pop('seq')
        row['action']['result'] = {'claim':'success'}
        self.n.db.execute('UPDATE events SET body=? WHERE seq=?', (json.dumps(row), r['result_ref']))
        with self.assertRaises(ValueError):
            self.n.state()

    def test_replay_rejects_forged_boundary(self):
        self.n.begin([])
        self.n.finish(1, 'actual')
        row = self.n.event(3)
        row.pop('seq')
        row['operational_boundary']['admitted'] = ['manufactured']
        self.n.db.execute('UPDATE events SET body=? WHERE seq=3', (json.dumps(row),))
        with self.assertRaises(ValueError):
            self.n.state()

    def test_old_writer_replay_and_no_retroactive_promotion(self):
        old = Path(self.tmp.name) / 'old.db'
        predecessor = Path(__file__).resolve().parent.parent / 'TEMPORAL_NOTEPAD_TRACER_v0.6.11'
        subprocess.run([sys.executable, '-c', "from notepad import Notepad; import sys; n=Notepad(sys.argv[1]); n.init('old'); n.begin([]); n.run_action(2,[sys.executable,'-c','pass']); n.finish(1,'old'); n.close()", str(old)], cwd=predecessor, check=True)
        with_db = Notepad(old)
        try:
            before = [with_db.raw_event(i) for i in range(1,6)]
            p = with_db.begin([])
            self.assertEqual(p['operational_boundary']['observations'], [])
            self.assertEqual(p['operational_boundary']['historical_or_unbound_refs'], [3,4])
            self.assertEqual(before, [with_db.raw_event(i) for i in range(1,6)])
            with_db.finish(2, 'new')
        finally:
            with_db.close()

    def test_exact_json_types(self):
        self.assertFalse(capability_filter({'returncode':True}, [{'returncode':1}]))
        self.assertFalse(capability_filter({'returncode':1.0}, [{'returncode':1}]))

    def test_cli_finish_and_abort_claims(self):
        path = Path(self.tmp.name) / 'claims.json'
        path.write_text('["unsupported prose"]')
        response = Path(self.tmp.name) / 'response.txt'
        response.write_text('actual response')
        script = str(Path(__file__).resolve().parent / 'notepad.py')
        self.n.begin([])
        subprocess.run([sys.executable, script, '--db', str(self.db), 'finish', '--turn', '1', '--response', str(response), '--operational-claims', str(path)], check=True, capture_output=True)
        self.assertEqual(self.n.history()[-1]['operational_boundary']['not_established'], ['unsupported prose'])
        self.n.begin([])
        subprocess.run([sys.executable, script, '--db', str(self.db), 'abort', '--turn', '2', '--reason', 'actual reason', '--operational-claims', str(path)], check=True, capture_output=True)
        self.assertEqual(self.n.history()[-1]['operational_boundary']['not_established'], ['unsupported prose'])
