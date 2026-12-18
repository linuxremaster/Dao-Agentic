"""Actual predecessor-writer compatibility, not synthetic version relabeling."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from notepad import Notepad, VERSION

ROOT = Path(__file__).resolve().parent
WRITER = """
import sys
from pathlib import Path
from notepad import Notepad, VERSION
assert VERSION == sys.argv[2]
n = Notepad(sys.argv[1])
try:
    n.init('Synthetic compatibility test', Path('DAO_ENVIRONMENT_PLUS_NOTEPAD.md'))
    n.begin([{'id':'source','role':'user','content':'Evidence'}], 'First criterion')
    n.finish(1, 'Historical response', decisions=[{
        'decision':'Historical decision','rationale':'Synthetic evidence',
        'evidence':[{'event_ref':2,'block_id':'source'}],
        'status':'JUSTIFICATION_REPORTED'}])
    n.begin([{'id':'next','role':'user','content':'Next turn'}], 'Second criterion')
    if sys.argv[3] == 'completed':
        n.finish(2, 'Second historical response')
finally:
    n.close()
"""

class CrossVersionReplayTests(unittest.TestCase):
    def create_predecessor(self, version, state, path):
        subprocess.run([sys.executable, '-c', WRITER, str(path), version, state],
                       cwd=ROOT.parent / ('TEMPORAL_NOTEPAD_TRACER_v' + version),
                       check=True, capture_output=True, text=True)

    def test_predecessor_databases_continue_without_rewriting(self):
        for version in ('0.6.7', '0.6.8', '0.6.9'):
            for state in ('completed', 'pending'):
                with self.subTest(version=version, state=state), tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / 'old.db'
                    self.create_predecessor(version, state, path)
                    n = Notepad(path)
                    try:
                        events = n.history()
                        raw = [n.raw_event(e['seq']) for e in events]
                        packet = next(e['packet'] for e in events if e['kind']=='begin' and e['turn']==2)
                        self.assertEqual(packet['format_version'], version)
                        self.assertEqual(packet['evidence_history']['closure_count'], 1)
                        self.assertEqual(n.packet(2), packet)
                        self.assertEqual(n.state()['pending'], state == 'pending')
                        self.assertEqual(n.resume()['evidence_history'][0]['binding']['decisions'][0]['decision'], 'Historical decision')
                        if state == 'pending':
                            self.assertEqual(n.packet(), packet)
                            n.finish(2, 'Successor closure')
                        fresh = n.begin([], 'New criterion')
                        self.assertEqual(fresh['format_version'], VERSION)
                        n.finish(3, 'Successor response')
                        self.assertFalse(n.state()['pending'])
                        self.assertEqual([n.raw_event(e['seq']) for e in events], raw)
                    finally:
                        n.close()

    def test_predecessor_compact_fields_still_validated(self):
        for version in ('0.6.7', '0.6.8', '0.6.9'):
            for field in ('history_review', 'evidence_history'):
                with self.subTest(version=version, field=field), tempfile.TemporaryDirectory() as tmp:
                    path = Path(tmp) / 'old.db'
                    self.create_predecessor(version, 'pending', path)
                    n = Notepad(path)
                    try:
                        record = json.loads(n.raw_event(4))
                        record['packet'][field] = {}
                        n.db.execute('UPDATE events SET body=? WHERE seq=4', (json.dumps(record),))
                        with self.assertRaisesRegex(ValueError, 'required compact'):
                            n.state()
                    finally:
                        n.close()

if __name__ == '__main__':
    unittest.main()
