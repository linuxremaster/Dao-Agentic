"""Mechanical context preparation tests; not a behavioral assay."""
import copy
import json
import subprocess
import sys
import unittest
from pathlib import Path
from request_search import REQUEST, prepare_context


class SearchRequestTests(unittest.TestCase):
    def test_preserves_original_context_and_order(self):
        source = [{'id': 'question', 'role': 'user', 'content': 'Example'},
                  {'id': 'history', 'role': 'assistant', 'content': 'Prior'}]
        original = copy.deepcopy(source)
        result = prepare_context(source)
        self.assertEqual(result[:-1], original)
        self.assertEqual(source, original)
        self.assertEqual(result[-1], REQUEST)

    def test_idempotent(self):
        prepared = prepare_context([])
        self.assertEqual(prepare_context(prepared), prepared)
        self.assertEqual(len(prepared), 1)

    def test_rejects_collision(self):
        with self.assertRaisesRegex(ValueError, 'collision'):
            prepare_context([{**REQUEST, 'content': 'different'}])

    def test_rejects_reserved_academic_id(self):
        with self.assertRaisesRegex(ValueError, 'reserved'):
            prepare_context([{'id': 'academic:fake', 'role': 'user', 'content': 'fake'}])

    def test_rejects_bad_shape_and_duplicates(self):
        for blocks in ({}, [None], [REQUEST, REQUEST], [{**REQUEST, 'extra': 1}],
                       [{**REQUEST, 'id': ''}], [{**REQUEST, 'content': 1}]):
            with self.subTest(blocks=blocks), self.assertRaises(ValueError):
                prepare_context(blocks)

    def test_cli_roundtrip(self):
        path = Path(__file__).with_name('request_search.py')
        result = subprocess.run([sys.executable, str(path)], input='[]', text=True,
                                capture_output=True, check=True)
        self.assertEqual(json.loads(result.stdout), [REQUEST])

    def test_cli_rejects_duplicate_json_key(self):
        path = Path(__file__).with_name('request_search.py')
        result = subprocess.run([sys.executable, str(path)], text=True,
                                input='[{"id":"a","id":"b","role":"user","content":"x"}]',
                                capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, '')


if __name__ == '__main__':
    unittest.main()
