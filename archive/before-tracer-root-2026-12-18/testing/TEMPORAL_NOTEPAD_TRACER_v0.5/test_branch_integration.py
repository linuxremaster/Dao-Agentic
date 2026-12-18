"""Mechanical integration tests; fixture data is synthetic."""
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from notepad import BASE_FORM, Notepad
from trace_graph import project

ROOT = Path(__file__).resolve().parent


class BranchIntegration(unittest.TestCase):
    def get_store(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        n = Notepad(Path(tmp.name) / 'trace.db')
        self.addCleanup(n.close)
        return n

    def test_legacy_warrant_and_typed_output_reference(self):
        fixture = (ROOT / 'legacy_v01_fixture.jsonl').read_bytes().splitlines()
        for field, value, message in (
            ('purpose', 'other', 'purpose'), ('kernel', 'other', 'kernel'),
            ('last_output_ref', 999, 'output reference'),
            ('last_output_ref', 3.0, 'output reference'),
        ):
            with self.subTest(field=field, value=value):
                n = self.get_store()
                n.db.executemany('INSERT INTO events(body) VALUES (?)',
                                 [(x.decode('utf-8'),) for x in fixture])
                e = json.loads(fixture[3])
                e['packet'][field] = value
                n.db.execute('UPDATE events SET body=? WHERE seq=4', (json.dumps(e),))
                self.assertEqual(n.packet(1)['purpose'], 'synthetic legacy v0.1')
                with self.assertRaisesRegex(ValueError, 'legacy packet '+message):
                    n.packet(2)
                with self.assertRaisesRegex(ValueError, 'legacy packet '+message):
                    n.resume()
                self.assertEqual(n.raw_event(2), fixture[1])

    def test_real_writer_legacy_fixture_reopens_and_appends_without_rewrite(self):
        fixture = (ROOT / 'legacy_v01_fixture.jsonl').read_bytes().splitlines()
        n = self.get_store()
        n.db.executemany('INSERT INTO events(body) VALUES (?)',
                         [(x.decode('utf-8'),) for x in fixture])
        self.assertEqual(n.packet(2), json.loads(fixture[3])['packet'])
        p = n.begin([])
        self.assertEqual(p['comparisons']['latest_preparation']['event_ref'], 4)
        self.assertEqual(p['comparisons']['last_completed_preparation']['event_ref'], 2)
        self.assertEqual(p['last_output_ref'], 3)
        self.assertEqual(p['prior_criterion']['status'], 'LEGACY_DECLARATION_UNKNOWN')
        self.assertEqual([n.raw_event(i) for i in range(1, 6)], fixture)

    def test_optional_cycle_and_feedback_survive_prefix_recovery(self):
        n = self.get_store()
        db = Path(n.db.execute('PRAGMA database_list').fetchone()[2])
        n.init('fixture')
        blocks = [{'id': 'source', 'role': 'user', 'content': 'fixture source'}]
        n.begin(blocks, 'A', purpose='first task', purpose_source='source')
        steps = [{'form': BASE_FORM, 'observation': None, 'judgment_effect': 'UNKNOWN',
                  'evidence': []},
                 {'form': 'expanded', 'observation': 'considered', 'judgment_effect': 'UNKNOWN',
                  'evidence': [{'event_ref': 2, 'block_id': 'source'}]}]
        before_cycle = n.state()
        n.record_cycle(2, steps)
        self.assertEqual(n.state(), before_cycle)
        n.finish(1, 'visible output')
        n.begin(blocks, observations=[{'target_ref': 4, 'source_block_id': 'source'}])
        n.abort(2, 'not submitted')
        selected = n.begin([], recover=[{'event_ref': 5, 'index': 1}], cycles=[3])
        self.assertEqual(selected['recovered_feedback'][0]['target_visible_response'], 'visible output')
        self.assertEqual(selected['recovered_cycles'][0]['cycle']['representation_status'], 'NO_RETURN_RECORDED')
        self.assertIsNone(selected['recovered_cycles'][0]['target_closure_ref_at_recording'])
        self.assertIsNone(selected['current_purpose'])
        self.assertEqual(selected['provider_delivery'], 'UNKNOWN')
        self.assertEqual(selected['comparisons']['latest_preparation']['event_ref'], 5)
        self.assertEqual(selected['comparisons']['last_completed_preparation']['event_ref'], 2)
        n.finish(3, 'finished')
        n.db.execute("INSERT INTO events(body) VALUES ('malformed fixture')")
        before = db.read_bytes()
        with closing(Notepad(db, readonly=True)) as reader:
            self.assertEqual(reader.packet(3), selected)
            self.assertEqual(reader.cycle(3), selected['recovered_cycles'][0])
            self.assertEqual(reader.feedback(5, 1), selected['recovered_feedback'][0])
            with self.assertRaises(json.JSONDecodeError):
                reader.resume()
        cli = [sys.executable, str(ROOT / 'notepad.py'), '--db', str(db)]
        run = subprocess.run(cli + ['packet', '--turn', '3'], capture_output=True, check=True)
        self.assertEqual(json.loads(run.stdout), selected)
        self.assertEqual(project(db, 7)['coverage']['selection_event_boundary'], 7)
        self.assertEqual(db.read_bytes(), before)
