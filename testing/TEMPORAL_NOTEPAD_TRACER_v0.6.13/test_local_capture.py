"""Regression checks for capture status and readback preservation."""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock
from types import SimpleNamespace
import local_capture as capture


class CaptureTests(unittest.TestCase):
    def test_checked_preserves_stdout_and_forwards_stderr_once(self):
        for code in (0, 7):
            result = SimpleNamespace(returncode=code, stdout='{"packet":true}\n', stderr='{"due_milestone":10}\n')
            err = io.StringIO()
            with mock.patch.object(capture, "run", return_value=result), contextlib.redirect_stderr(err):
                if code:
                    with self.assertRaises(SystemExit) as raised:
                        capture.checked(["fixture"])
                    self.assertEqual(raised.exception.code, code)
                else:
                    self.assertIs(capture.checked(["fixture"]), result)
            self.assertEqual(err.getvalue(), result.stderr)

    def test_begin_and_finish_expose_checkpoint_status(self):
        with tempfile.TemporaryDirectory() as td:
            packet = Path(td) / "packet.json"
            cases = [
                (["begin", "--context", "request", "--purpose", "purpose", "--criterion", "criterion",
                  "--packet-out", str(packet)], '{"turn":1}\n'),
                (["finish", "--turn", "1", "--target-ref", "2", "--response", "reply",
                  "--next-inference-note", "note"], '{"pending":false}\n'),
            ]
            for args, stdout in cases:
                err, out = io.StringIO(), io.StringIO()
                result = SimpleNamespace(returncode=0, stdout=stdout, stderr='{"due_milestone":10}\n')
                with mock.patch.object(capture, "run", return_value=result), mock.patch.object(capture, "claims", return_value=[]), mock.patch.object(capture, "last_event", return_value=2), mock.patch("sys.argv", ["local_capture.py"] + args), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    capture.main()
                json.loads(out.getvalue())
                self.assertEqual(err.getvalue(), result.stderr)
            self.assertEqual(json.loads(packet.read_text()), {"turn": 1})

    def test_readback_copy_is_exact_private_and_exclusive(self):
        with tempfile.TemporaryDirectory() as td:
            source, dest = Path(td) / "source", Path(td) / "readback"
            source.write_bytes(bytes(range(256)) * 20)
            capture.copy_readback(source, dest)
            self.assertEqual(dest.read_bytes(), source.read_bytes())
            self.assertEqual(dest.stat().st_mode & 0o777, 0o600)
            source.write_bytes(b"changed")
            with self.assertRaises(FileExistsError):
                capture.copy_readback(source, dest)
            self.assertEqual(dest.read_bytes(), bytes(range(256)) * 20)

    def test_snapshot_refuses_occupied_readback_before_backup(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "snapshot.zip"
            readback = Path(td) / "snapshot.readback.zip"
            readback.write_bytes(b"retained recovery")
            with mock.patch.object(capture, "checked") as checked, mock.patch("sys.argv", ["local_capture.py", "snapshot", "--output", str(output)]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as raised:
                    capture.main()
            self.assertEqual(raised.exception.code, 2)
            checked.assert_not_called()
            self.assertEqual(readback.read_bytes(), b"retained recovery")
            self.assertFalse(output.exists())

    def test_snapshot_refuses_dangling_readback_symlink(self):
        with tempfile.TemporaryDirectory() as td:
            output = Path(td) / "snapshot.zip"
            readback = Path(td) / "snapshot.readback.zip"
            readback.symlink_to(Path(td) / "missing")
            with mock.patch.object(capture, "checked") as checked, mock.patch("sys.argv", ["local_capture.py", "snapshot", "--output", str(output)]), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit):
                    capture.main()
            checked.assert_not_called()
            self.assertTrue(readback.is_symlink())


if __name__ == "__main__":
    unittest.main()
