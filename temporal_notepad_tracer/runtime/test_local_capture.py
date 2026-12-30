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
                  "--packet-out", str(packet)], '{"turn":1,"criterion_projection":{"history_through_event":1}}\n'),
                (["finish", "--turn", "1", "--target-ref", "2", "--response", "reply",
                  "--next-inference-note", "note"], '{"pending":false}\n'),
            ]
            for args, stdout in cases:
                err, out = io.StringIO(), io.StringIO()
                result = SimpleNamespace(returncode=0, stdout=stdout, stderr='{"due_milestone":10}\n')
                with mock.patch.object(capture, "run", return_value=result), mock.patch.object(capture, "claims", return_value=[]), mock.patch("sys.argv", ["local_capture.py"] + args), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    capture.main()
                result_data = json.loads(out.getvalue())
                if args[0] == "begin":
                    self.assertEqual(result_data["begin_ref"], 2)
                self.assertEqual(err.getvalue(), result.stderr)
            self.assertEqual(packet.read_text(), cases[0][1])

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


class BoundClosure(unittest.TestCase):
    def setUp(self):
        import sys
        from notepad import Notepad
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.db = self.root / "ledger.sqlite"
        self.env = {**os.environ, "TRACER_DB": str(self.db),
                    "TRACER_RECEIPTS": str(self.root / "receipts")}
        self.command = [sys.executable, "-B", str(Path(capture.__file__).resolve())]
        self.n = Notepad(self.db)
        self.addCleanup(self.n.close)
        self.n.init("Check the release")
        self.n.begin([{"role": "user", "id": "old", "content": "Earlier task"}], "Old")
        self.n.run_action(2, ["printf", "old"])
        self.n.finish(1, "Prior")
        (self.root / "reply").write_text("Current")
        (self.root / "note").write_text("")

    def execute(self, *args):
        import subprocess
        return subprocess.run([*self.command, *map(str, args)], cwd=self.root,
                              env=self.env, text=True, capture_output=True)

    def begin(self, purpose):
        self.n.begin([{"role": "user", "id": "q", "content": "Check capture and publication."}],
                     "Verify the receipt", purpose=purpose, purpose_source="q" if purpose else None)
        self.n.run_action(6, ["printf", "Current"])

    def test_stale_target_cannot_close_or_displace_current_claim(self):
        self.begin("Check publication")
        def close(ref):
            return self.execute("finish", "--turn", 2, "--target-ref", ref,
                                "--response", self.root / "reply", "--next-inference-note", self.root / "note")
        before = self.db.read_bytes()
        wrong = close(2)
        self.assertNotEqual(wrong.returncode, 0)
        self.assertEqual(before, self.db.read_bytes())
        self.assertTrue(self.n.state()["pending"])
        self.assertEqual(self.n.packet()["turn"], 2)
        ok = close(6)
        self.assertEqual(ok.returncode, 0, ok.stderr)
        event = self.n.event(9)
        self.assertEqual(event["criterion_projection_ref"], 6)
        self.assertEqual([x["start_ref"] for x in event["operational_boundary"]["admitted"]], [7])
        self.assertEqual(event["operational_boundary"]["not_established"], [])

    def check_purpose(self, purpose):
        self.begin(purpose)
        before = self.db.read_bytes()
        read = self.execute("review-read", "--target-ref", 6, "--draft-ref", 8)
        self.assertEqual(read.returncode, 0, read.stderr)
        view = json.loads(read.stdout)
        self.assertEqual(view["current_purpose"], purpose)
        self.assertEqual(view["purpose_declaration"], self.n.event(6)["purpose"])
        self.assertEqual(view["criterion_projection"]["criterion"]["value"], "Verify the receipt")
        self.assertEqual(view["criterion_projection"]["active_gate"]["review"], "UNOBSERVED")
        self.assertEqual(before, self.db.read_bytes())

    def test_declared_purpose_reaches_review_with_source(self):
        self.check_purpose("Check publication against the requested restriction")

    def test_absent_purpose_stays_absent(self):
        self.check_purpose(None)

    def test_pending_reference_requires_exact_event_and_current_read(self):
        self.begin("Check publication")
        before = self.db.read_bytes()
        for wrong in (2, 7, 6.0, True):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                self.n.packet(expected_pending_ref=wrong)
        with self.assertRaises(ValueError):
            self.n.packet(1, expected_pending_ref=2)
        self.assertEqual(self.n.packet(expected_pending_ref=6), self.n.packet())
        self.assertEqual(self.db.read_bytes(), before)

    def test_modern_review_requires_exact_projection_boundary(self):
        from notepad import Notepad
        self.begin("Check publication")
        before = self.db.read_bytes()
        for through in (None, 4, 5.0):
            packet = self.n.packet()
            projection = packet["criterion_projection"]
            if through is None:
                del projection["history_through_event"]
            else:
                projection["history_through_event"] = through
            with self.subTest(through=through), mock.patch.object(capture, "DB", self.db), \
                    mock.patch.object(Notepad, "packet", return_value=packet) as read:
                with self.assertRaisesRegex(ValueError, "projection differs"):
                    capture.review_read(6, 8, [])
                read.assert_called_once_with(expected_pending_ref=6)
        self.assertEqual(self.db.read_bytes(), before)

    def test_relative_files_resolve_once_and_export_failure_keeps_preparation(self):
        other = self.root / "installation"
        other.mkdir()
        self.env.update(TRACER_ROOT=str(other), TRACER_DB="ledger.sqlite")
        (other / "ledger.sqlite").write_bytes(self.db.read_bytes())
        other_before = (other / "ledger.sqlite").read_bytes()
        context = [{"role": "user", "id": "operator_request", "content": "Caller"}]
        (self.root / "input.json").write_text(json.dumps(context))
        (other / "input.json").write_text(json.dumps([{**context[0], "content": "Other"}]))
        args = ["begin", "--context", "input.json", "--purpose", "Review caller",
                "--criterion", "Check caller", "--packet-out"]
        started = self.execute(*args, "view.json")
        self.assertEqual(started.returncode, 0, started.stderr)
        self.assertEqual(json.loads(started.stdout)["begin_ref"], 6)
        self.assertEqual(json.loads((self.root / "view.json").read_text())["context"], context)
        self.assertEqual(self.n.packet()["context"], context)
        closed = self.execute("finish", "--turn", 2, "--target-ref", 6, "--response", "reply",
                              "--next-inference-note", "note")
        self.assertEqual(closed.returncode, 0, closed.stderr)
        self.assertEqual(self.n.event(7)["response"], "Current")
        failure = self.execute(*args, "missing/view.json")
        self.assertNotEqual(failure.returncode, 0)
        self.assertIn("prepared at event 8", failure.stderr)
        self.assertEqual(self.n.packet()["turn"], 3)
        self.assertEqual((other / "ledger.sqlite").read_bytes(), other_before)

    def test_wrong_reference_fails_even_without_claims(self):
        self.n.begin([{"id": "next", "role": "user", "content": "Next"}])
        before = self.db.read_bytes()
        for target in (2, 6.0, True, 999):
            with self.subTest(target=target), self.assertRaises(ValueError):
                self.n.finish(2, "Current", target_ref=target)
        self.assertEqual(self.db.read_bytes(), before)
        self.n.finish(2, "Current", target_ref=6)
        self.assertFalse(self.n.state()["pending"])


class RestoredReview(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("TRACER_ARCHIVE_DIR"), "pinned r11 installation archive required")
    def test_r11_restored_pending_draft(self):
        import hashlib
        import sqlite3
        import subprocess
        import sys
        import zipfile
        archive = Path(os.environ["TRACER_ARCHIVE_DIR"]) / "Dao-Temporal-Notepad-Tracer-v0.6.13-r11-installation.zip"
        self.assertEqual(hashlib.sha256(archive.read_bytes()).hexdigest(),
                         "7e0b8907e4c82052b6dcab711fb095c3085d8b651c3e34712e3872934d454b89")
        candidate = Path(__file__).resolve().parents[1]
        env = {k: v for k, v in os.environ.items() if not k.startswith("TRACER_")}

        def call(root, *args, reject=False):
            proc = subprocess.run([sys.executable, "-B", *map(str, args)], cwd=root,
                                  env=env, capture_output=True)
            if reject:
                self.assertNotEqual(proc.returncode, 0)
                return
            self.assertEqual(proc.returncode, 0, proc.stderr)
            return proc.stdout

        def rows(root):
            path = root / "state/operational.sqlite"
            with contextlib.closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                return db.execute("SELECT seq,CAST(body AS BLOB) FROM events ORDER BY seq").fetchall()

        with tempfile.TemporaryDirectory() as td:
            d = Path(td).resolve()
            old, restored, new = d / "old", d / "restored", d / "new"
            with zipfile.ZipFile(archive) as z:
                z.extractall(d / "r11")
            call(d / "r11", "install.py", "install", "--destination", old)
            context = [{"role": "user", "id": "q", "content": "Who should see the note?"},
                       {"role": "user", "id": "scope", "content": "Inspect the audience restriction."}]
            request = d / "request.json"
            request.write_text(json.dumps(context))
            purpose = "Check the wording against the customer\u2019s request"
            draft = b"Draft: reviewers only.\r\n"
            wrapper = "runtime/local_capture.py"
            call(old, wrapper, "begin", "--context", request, "--purpose", purpose,
                 "--purpose-source", "scope", "--criterion", "Verify recipient", "--packet-out", d / "packet")
            call(old, wrapper, "action", "--target-ref", 2, "--", sys.executable, "-c",
                 "import sys; sys.stdout.buffer.write(" + repr(draft) + ")")
            original = rows(old)
            self.assertEqual([i for i, _ in original], [1, 2, 3, 4])
            self.assertNotIn("criterion_projection", json.loads(original[1][1]))
            call(old, "install.py", "backup", "--installation", old, "--output", d / "snapshot.zip")
            with zipfile.ZipFile(d / "snapshot.zip") as z:
                z.extractall(d / "snapshot")
            call(d / "snapshot", "install.py", "install", "--resume-snapshot", "--destination", restored)
            result = json.loads(call(candidate, "install.py", "install", "--continue-r11",
                                     restored, "--destination", new))
            self.assertEqual(result["continuation"], "R11_CORE_COPY_VERIFIED")
            self.assertTrue(result["pending"])
            self.assertEqual(rows(new), original)
            view = json.loads(call(new, wrapper, "review-read", "--target-ref", 2, "--draft-ref", 4))
            self.assertEqual(view["preparation"]["event_ref"], 2)
            self.assertEqual(view["draft_text"].encode(), draft)
            self.assertEqual(view["draft_sha256"], hashlib.sha256(draft).hexdigest())
            self.assertEqual(view["current_purpose"], purpose)
            self.assertEqual(view["purpose_declaration"], json.loads(original[1][1])["purpose"])
            self.assertEqual(view["purpose_declaration"]["source_block_id"], "scope")
            self.assertEqual(view["context"], context)
            projection = view["criterion_projection"]
            self.assertEqual(projection["status"], "PREPARATION_NOT_BOUND")
            for field in ("criterion_identity", "criterion", "history_through_event"):
                self.assertNotIn(field, projection)
            self.assertEqual(projection["active_gate"]["review"], "UNOBSERVED")
            call(new, wrapper, "review-read", "--target-ref", 3, "--draft-ref", 4, reject=True)
            for root in (new, restored, old):
                self.assertEqual(rows(root), original)


if __name__ == "__main__":
    unittest.main()
