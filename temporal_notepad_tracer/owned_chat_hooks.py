"""Mandatory capture within a serial, application-owned chat handler."""
from contextlib import closing
from copy import deepcopy
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile

from chat_feedback import Notepad, authority, generation_instruction, same_record
from runtime.integrations.capture_baseline import baseline

ROOT = Path(__file__).resolve().parent
GATE_HOLD_REASON = "Pre-send acknowledgment requires review"


class OutputBlocked(ValueError):
    """No eligible draft. Raised by the generator before any send."""


@dataclass(frozen=True)
class VisibleReply:
    request_id: str
    reply_id: str
    text: str
    sent_at: str | None = None


class ChatHooks:
    """A dedicated ledger and witness per serial handler. No network of its own."""

    def __init__(self, ledger, witness, *, run, enabled):
        self.ledger = Path(ledger).resolve()
        self.witness = Path(witness).resolve()
        if enabled is not True or not isinstance(run, str) or not run:
            raise ValueError("capture required; valid run name required")
        self.run = run

    def initialize_witness(self):
        self.witness.mkdir(mode=0o700, exist_ok=False)
        baseline.initialize(self.witness / "host.db", self.run, baseline.HOST)

    def report(self):
        return baseline.reconcile(self.witness, self.run, self.ledger)

    def _host_write(self, statement, args=()):
        host = self.witness / "host.db"
        identity, _ = baseline.read(host, [])
        if identity != self.run:
            raise ValueError("witness run mismatch")
        baseline.write(host, statement, args)

    def _settle(self, request_id):
        try:
            self._host_write("UPDATE seen SET settled=1 WHERE id=?", (request_id,))
        except (sqlite3.Error, ValueError, OSError):
            return False
        return True

    def settle_if_terminal(self, request_id, *, turn=None, ref=None):
        # A returned command may have written nothing. A lost response may
        # follow a successful commit. Decide from the exact committed turn.
        try:
            with closing(Notepad(self.ledger, readonly=True)) as n:
                events = n.history()
                n._replay(events)
            if turn is None and ref is None:
                # chat-begin did not acknowledge. A confirmed rejection
                # before preparation is terminal, a lost response is not.
                if any(e['kind'] == 'begin' and authority.request(e) == request_id
                       for e in events):
                    return False
            else:
                prep = events[ref - 1]
                if (prep['seq'] != ref or prep['kind'] != 'begin' or prep['turn'] != turn
                        or authority.request(prep) != request_id
                        or len(authority.closures(events, prep)) != 1):
                    return False
        except (sqlite3.Error, OSError, ValueError, TypeError, KeyError, IndexError, AttributeError):
            return False
        return self._settle(request_id)

    def _cli(self, *args):
        if not self.ledger.is_file():
            raise ValueError("dedicated ledger must already be initialized")
        result = subprocess.run(
            [str(ROOT / "tracer"), *map(str, args)], cwd=ROOT,
            env={**os.environ, "TRACER_DB": str(self.ledger)},
            capture_output=True, text=True, timeout=20, check=True)
        return json.loads(result.stdout)

    @staticmethod
    def _message(path, role, message_id, text, sent_at=None):
        # Shape required by the existing chat bridge. Use a dedicated ledger:
        # its legacy event names do not identify the external host.
        path.write_text(json.dumps({"channel": "chatgpt", "author": role,
                                   "message_id": message_id, "content": {"text": text},
                                   "sent_at": sent_at}), encoding="utf-8")

    def handle(self, request_id, text, *, generate, send, read_visible,
               criterion=None, continue_ref=None, catalog=None, key=None,
               require_correction=False, with_projection=False, before_send=None):
        """Call only after host idempotency; send once, then independently read."""
        if not isinstance(request_id, str) or not request_id or not isinstance(text, str):
            raise ValueError("verified host ID and text required")
        if (criterion is not None and continue_ref is not None
                or (catalog is None) != (key is None)
                or (require_correction and catalog is None)):
            raise ValueError("invalid criterion or correction selection")
        def produce(correction, projection, instruction):
            # The two-argument adapter has no separate context channel.
            # Keep the actual request intact in the preparation and readback.
            draft = (generate(text, correction, projection) if with_projection
                     else generate(instruction + "\n\nUser request:\n" + text, correction))
            if not isinstance(draft, str):
                raise TypeError("generate must return text")
            return draft

        def admitted(draft, witnessed, prep=None):
            return before_send is None or before_send(draft, witnessed, prep)

        prep = None
        pre_reply = "NOT_REQUESTED" if catalog is None else "NOT_VERIFIED"
        try:
            # This operation is independent of Tracer preparation/closure.
            self._host_write("INSERT INTO seen(id,epoch) SELECT ?,max(seq) FROM mode",
                             (request_id,))
        except sqlite3.IntegrityError as exc:
            # A repeated turn is owned by the application's idempotency handler.
            raise ValueError("host request already witnessed; do not resend") from exc
        except (sqlite3.Error, ValueError, OSError):
            return {"status": "HELD", "pre_reply": "UNKNOWN_WITNESS"}

        def abort_pending(reason):
            if prep is None:
                return
            try:
                self._cli("abort", "--turn", prep["turn"], "--reason", reason)
            except (subprocess.SubprocessError, OSError, ValueError):
                # Do not close a failed or uncertain action as successful.
                pass

        def settle():
            ref = prep["criterion_projection"]["history_through_event"] + 1
            return self.settle_if_terminal(request_id, turn=prep["turn"], ref=ref)

        with tempfile.TemporaryDirectory(prefix="tracer-hook-") as tmp:
            req, reply = Path(tmp) / "request.json", Path(tmp) / "reply.json"
            self._message(req, "user", request_id, text)
            scope = (["--criterion", criterion] if criterion is not None else
                     ["--continue-criterion", continue_ref] if continue_ref is not None else
                     ["--capture-only"])
            options = [] if catalog is None else ["--correction-catalog", catalog,
                                                   "--correction-key", key]
            if not self.ledger.is_file():
                # No preparation was attempted.
                self._settle(request_id)
            else:
                try:
                    prep = self._cli("chat-begin", "--request", req, *scope, *options)
                except (subprocess.SubprocessError, OSError, ValueError):
                    self.settle_if_terminal(request_id)
            if prep is None:
                return {"status": "HELD", "pre_reply": "PREPARATION_UNVERIFIED"}
            # A projected callback needs a verified mode even on capture-only turns.
            if with_projection or criterion is not None or continue_ref is not None or catalog is not None:
                try:
                    with closing(Notepad(self.ledger, readonly=True)) as n:
                        committed = n.packet()
                    if committed['context'][0] != {'role': 'user', 'id': request_id, 'content': text}:
                        raise ValueError('pending request mismatch')
                except (sqlite3.Error, OSError, ValueError, KeyError, IndexError, TypeError):
                    return {"status": "HELD", "pre_reply": "PREPARATION_UNVERIFIED"}
                if not same_record(prep, committed):
                    # Close only the preparation read back for this request.
                    prep = committed
                    abort_pending("Required generation context did not match the preparation")
                    return {"status": "HELD", "pre_reply": "CRITERION_UNVERIFIED",
                            "witness_settled": settle()}
            try:
                instruction = generation_instruction(prep, criterion, continue_ref)
                projection = prep["criterion_projection"]
                if with_projection:
                    expected = ("DECLARED" if criterion is not None else
                                "EXPLICIT_CONTINUATION" if continue_ref is not None else "CAPTURE_ONLY")
                    selection = prep["criterion_selection"]
                    if selection != {"mode": expected}:
                        raise ValueError("unexpected criterion selection for request")
                    # Only the delivery copy is scoped. Preserve the original
                    # preparation for admission, closure and historical readback.
                    projection = deepcopy(dict(projection, criterion_selection=selection))
                    if selection["mode"] == "CAPTURE_ONLY":
                        projection.update(status="CAPTURE_ONLY", criterion=None,
                                          criterion_identity=None, criterion_provenance=None)
            except (ValueError, KeyError, TypeError, AttributeError):
                abort_pending("Required generation context was unavailable")
                return {"status": "HELD", "pre_reply": "CRITERION_UNVERIFIED",
                        "witness_settled": settle()}
            correction = projection.get("correction")
            if correction is not None:
                pre_reply = "SOURCE_VERIFIED"
            if require_correction and correction is None:
                abort_pending("Required correction was not verified")
                settle()
                return {"status": "HELD", "pre_reply": pre_reply}

            try:
                draft = produce(correction, projection, instruction)
            except OutputBlocked:
                abort_pending("Backend output blocked before publication")
                return {"status": "OUTPUT_BLOCKED", "pre_reply": pre_reply,
                        "witness_settled": settle()}
            except Exception:
                abort_pending("Host generation failed before publication")
                raise

            try:
                if not admitted(draft, True, prep):
                    abort_pending(GATE_HOLD_REASON)
                    settle()
                    return {"status": "HELD", "pre_reply": pre_reply}
                if correction is not None:
                    # Generation or admission may have exposed a competing claim.
                    # Re-read the original pending binding before sending.
                    try:
                        with closing(Notepad(self.ledger, readonly=True)) as n:
                            current = n.packet()
                        if not same_record(current, prep):
                            raise ValueError("pending correction changed")
                    except (sqlite3.Error, OSError, ValueError, KeyError, IndexError, TypeError):
                        abort_pending("Correction no longer verified at publication")
                        return {"status": "HELD", "pre_reply": "CORRECTION_UNVERIFIED",
                                "witness_settled": settle()}
                reply_id = send(draft)
            except Exception:
                abort_pending("Host admission or send did not return a verifiable result")
                # A send may have succeeded before the host raised. Do not retry or settle.
                raise

            try:
                actual = read_visible(reply_id)
            except Exception:
                actual = None
            if (not isinstance(reply_id, str) or not reply_id or
                    not isinstance(actual, VisibleReply) or actual.request_id != request_id
                    or actual.reply_id != reply_id or not isinstance(actual.text, str)):
                abort_pending("No independent matching visible reply")
                return {"status": "READBACK_UNKNOWN", "pre_reply": pre_reply,
                        "reply_id": reply_id}

            result = None
            if prep is not None:
                self._message(reply, "aeon", reply_id, actual.text, actual.sent_at)
                try:
                    saved = self._cli("chat-finish", "--request-id", request_id,
                                      "--turn", prep["turn"], "--reply", reply)
                    checked = self._cli("chat-readback", "--reply", reply)
                    if saved == checked and checked.get("status") == "MATCH":
                        result = checked
                except (subprocess.SubprocessError, OSError, ValueError):
                    abort_pending("Observed reply could not be verified against ledger")
            settled = settle()
            return {"status": "CAPTURED" if result is not None else "CAPTURE_UNVERIFIED",
                    "pre_reply": pre_reply, "reply_id": reply_id, "capture": result,
                    "draft_matches_visible": draft == actual.text, "witness_settled": settled}
