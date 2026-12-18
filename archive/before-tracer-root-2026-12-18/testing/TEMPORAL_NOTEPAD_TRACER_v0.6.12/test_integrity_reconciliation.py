"""Reproduce the missing v0.6 integrity repair and legacy provenance defect."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from notepad import Notepad, decode_json, historical, RELEASE_VERSION, VERSION
from trace_graph import project

ROOT = Path(__file__).resolve().parent

class IntegrityReconciliation(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'trace.db'
        self.n = Notepad(self.path)
        self.addCleanup(self.n.close)

    def legacy(self):
        rows = (ROOT / 'legacy_v01_fixture.jsonl').read_bytes().splitlines()
        self.n.db.executemany('INSERT INTO events(body) VALUES (?)', [(r.decode(),) for r in rows])
        return rows

    def alter(self, seq, change):
        row = json.loads(self.n.raw_event(seq))
        change(row)
        raw = json.dumps(row).encode()
        self.n.db.execute('UPDATE events SET body=? WHERE seq=?', (raw.decode(), seq))
        return raw

    def test_authentic_legacy_and_mixed_history(self):
        rows = self.legacy()
        self.assertEqual(self.n.packet(1)['trace']['added'], ['x'])
        self.assertIsNone(self.n.packet(2)['trace'])
        self.assertEqual(self.n.event(4)['trace']['changed'], ['x'])
        p = self.n.begin([])
        self.assertEqual(p['prior_criterion']['value'], 'A')
        self.assertEqual(p['prior_criterion']['status'], 'LEGACY_DECLARATION_UNKNOWN')
        self.assertEqual([self.n.raw_event(i) for i in range(1,6)], rows)
        self.assertEqual(RELEASE_VERSION, '0.6.12')
        self.assertEqual(p['format_version'], VERSION)

    def test_false_matching_event_and_packet_deltas(self):
        self.legacy()
        def change(e):
            e['trace']['added'] = ['fake']
            e['packet']['trace'] = e['trace']
        raw = self.alter(2, change)
        with self.assertRaisesRegex(ValueError, 'legacy event trace mismatch'):
            self.n.resume()
        self.assertEqual(self.n.raw_event(2), raw)

    def test_wrong_packet_delta_and_prefix_survival(self):
        rows = self.legacy()
        raw = self.alter(4, lambda e:e['packet'].update(trace={'source_ref':999}))
        self.assertEqual(self.n.packet(1), json.loads(rows[1])['packet'])
        with self.assertRaisesRegex(ValueError, 'legacy packet trace mismatch'):
            self.n.packet(2)
        self.assertEqual(self.n.raw_event(4), raw)

    def test_overstated_or_missing_coverage(self):
        self.legacy()
        raw = self.alter(2, lambda e:e['packet'].update(coverage='FULL_PROVIDER_CONTEXT'))
        with self.assertRaisesRegex(ValueError, 'unsupported legacy packet coverage'):
            self.n.resume()
        self.assertEqual(self.n.raw_event(2), raw)
        self.alter(2, lambda e:e['packet'].pop('coverage'))
        with self.assertRaisesRegex(ValueError, 'unsupported legacy packet fields'):
            self.n.resume()

    def test_injected_declaration_cannot_become_prior_criterion(self):
        self.legacy()
        for d in ({'status':'DECLARED','value':'C'}, {'status':'NO_NEW_DECLARATION','value':None}):
            raw = self.alter(3, lambda e:e.update(declaration=d))
            with self.assertRaisesRegex(ValueError, 'unsupported legacy event fields'):
                self.n.resume()
            with self.assertRaisesRegex(ValueError, 'unsupported legacy event fields'):
                self.n.begin([])
            self.assertEqual(self.n.raw_event(3), raw)
            self.assertEqual(historical(dict(seq=3,**json.loads(raw)))['value'], 'A')
            self.assertEqual(historical(dict(seq=3,**json.loads(raw)))['status'], 'LEGACY_DECLARATION_UNKNOWN')

    def test_unsupported_legacy_packet_and_manifest_fields(self):
        rows = self.legacy()
        for f, msg in ((lambda e:e['packet'].update(provider_delivery='CONFIRMED'), 'unsupported legacy packet fields'),
                       (lambda e:e['packet'].update(current_declaration={'status':'DECLARED','value':'C'}), 'unsupported legacy packet fields'),
                       (lambda e:e['manifest'][0].update(payload_hash='invented'), 'legacy manifest mismatch')):
            self.n.db.execute('UPDATE events SET body=? WHERE seq=2',(rows[1].decode(),))
            raw = self.alter(2, f)
            with self.assertRaisesRegex(ValueError, msg): self.n.packet(1)
            self.assertEqual(self.n.raw_event(2), raw)

    def test_duplicate_keys_raw_preserved_and_graph_rejects(self):
        self.n.init('synthetic'); self.n.begin([]); self.n.finish(1,'done'); self.n.begin([])
        original = self.n.raw_event(4)
        for raw in (b'{"kind":"conflicting",'+original[1:], original.replace(b'"current_declaration":{"status"',b'"current_declaration":{"status":"NO_NEW_DECLARATION","status"',1)):
            self.assertNotEqual(raw, original)
            self.n.db.execute('UPDATE events SET body=? WHERE seq=4',(raw.decode(),))
            for call in (self.n.resume, self.n.history, lambda:self.n.event(4), lambda:self.n.packet(2), lambda:project(self.path,4)):
                with self.assertRaisesRegex(ValueError, 'duplicate JSON key'): call()
            self.assertEqual(self.n.packet(1)['turn'],1)
            self.assertEqual(self.n.raw_event(4), raw)
            cli = [sys.executable, str(ROOT/'notepad.py'),'--db',str(self.path),'raw-event','--seq','4']
            self.assertEqual(subprocess.run(cli, capture_output=True,check=True).stdout,raw)

    def test_cli_duplicate_input_does_not_append(self):
        self.n.init('synthetic'); ctx=self.path.with_suffix('.json'); ctx.write_text('[{"id":"a","id":"b","role":"user","content":"x"}]')
        r=subprocess.run([sys.executable,str(ROOT/'notepad.py'),'--db',str(self.path),'begin','--context',str(ctx)],capture_output=True)
        self.assertEqual(r.returncode,2); self.assertIn(b'duplicate JSON key',r.stderr); self.assertEqual(len(self.n.history()),1)

    def test_nonfinite_json_rejected(self):
        for value in ('NaN','Infinity','-Infinity','1e400'):
            with self.assertRaisesRegex(ValueError,'non-finite JSON number'): decode_json('{"x":'+value+'}')
        self.assertEqual(decode_json('{"x":1.25}'),{'x':1.25})

if __name__ == '__main__': unittest.main()
