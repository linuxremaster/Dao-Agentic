# Run Tracer hooks in a local chat host

Linux, Python 3.11+, no service credentials. The host commits published replies to one SQLite store, keeps the witness in another and uses the Tracer ledger for criterion-linked history. Only run backend commands you trust: they receive request text and any verified correction. Nothing is installed into Dot or sent to a model by default.

From the extracted or newly installed folder:

```sh
python3 -B local_chat_host.py --workspace ./new-workspace init
python3 -B local_chat_host.py --workspace ./new-workspace send \
  --id first --text "Summarize the next step." \
  --criterion "State only the next verified step" \
  --backend python3 -c 'import json,sys; print(json.load(sys.stdin)["text"], end="")'
python3 -B local_chat_host.py --workspace ./new-workspace read --id first
python3 -B local_chat_host.py --workspace ./new-workspace report
```

Replace the echo command with a model adapter. The backend reads one JSON object on stdin with `text` and `correction` (verified card or null) and writes only the reply on stdout. Put `--backend` last. For an authorized handoff, pass `--continue-ref REF --catalog FILE --key KEY`; add `--require-correction` if the turn depends on that correction. See the audit guide for card format. A catalog is not generated silently. No private catalog or transcripts are packaged.

The workspace serializes local writers. Reusing a published ID returns the committed reply without invoking the backend again; use unique IDs per accepted host request. After interruption, inspect `read`, then `report`; a visible reply is not a guarantee of a Tracer receipt. A witnessed but uncommitted ID may need operator reconciliation; this host does not resend automatically. With `--off`, the application still stores its visible reply but makes no new Tracer or witness record. Witness `gap` means no matching capture after settlement, not necessarily that the application published a reply.

## Toggle capture automation without toggling enforcement

- Default: `python3 -B local_chat_host.py --workspace ./new-workspace automation status`.
  Use `automation off` or `automation on` to change the workspace default.
- One turn: add `--automation on` or `--automation off` to `send`, before `--backend`.
  The workspace default applies again after that turn. The old `--off` spelling still works.
- Off skips witness capture, correction lookup and Tracer readback for that turn.
  The witness tracks on/off transitions without storing off-turn IDs, counts or text.
  The hosting application's own visible reply store still operates.
- A turn marked `--require-correction` cannot publish with automation off or unavailable.
  With automation on and no configured requirement, ordinary turns do not block on a correction.
  If the witness is unavailable, ordinary chat may continue with capture marked unknown.
- Status distinguishes the configured default from the last recorded effective mode.
  If interrupted during an override, the next send reapplies the default before handling a new turn.
  These are controls for the dedicated local host, not global Dot settings.

## Reproduce the handoff

```sh
python3 -B -m unittest -v test_local_chat_host
```

The test uses separate handler processes and two deterministic backend programs. The second gets an exact source-linked correction before generation despite receiving only a fresh request. It commits the corrected answer to the actual host database; an independent CLI read confirms the visible reply and the Tracer receipt matches. The test also checks an invalid correction is held, duplicate submission does not call the backend again, and capture-off creates no witness ID. This verifies the local path, not reasoning quality across real models or performance at swarm scale. This is one local, authorized workspace, not a shared service or a design for thousands of direct SQLite writers.

## Per-turn ACTIVE GATE acknowledgment

Every local backend invocation receives a short pre-reply `gate_check` reminder.
It asks whether the proposed reply or action still answers the current request
under the governing criterion. New requests do not inherit old gate criteria
by default. Use the existing explicit criterion or continuation options to
supply a specific one. A continuation that cannot be verified does not publish.

Use `--backend-output ack-v1` before `--backend` for a JSON-capable adapter.
The adapter returns one JSON object such as
`{"text":"The proposed substantive reply","gate_ack":"NOT_NEEDED"}`.
It should evaluate the **final draft** within the same call. Only the
`text` field is published. Plain-text adapters still work; the host reports
`MISSING` rather than assuming they made the check. An omitted or invalid
acknowledgment in an otherwise valid JSON reply also counts as `MISSING`.

- `NOT_NEEDED`: publish normally. This is the backend's report, not proof of judgment.
- `NEEDED`: withhold that draft for the caller to review through ACTIVE GATE.
  This wrapper **never runs ACTIVE GATE**. It does not execute backend actions
  or independently certify a review. See the same-request resume below.
- `MISSING`: allow ordinary replies and show that the check was missing. Add
  `--consequential` for an explicitly sensitive turn to hold on missing ack.
  This flag does not authorize an action or guarantee semantic correctness.

With capture on and a valid witness, the host records the reported ack before
publication, tied to the request ID and exact draft digest. Only a resumable
hold retains the private draft in the witness store. Use
`gate-status --id REQUEST` to distinguish the initial draft match from a
separately reviewed replacement match. The receipt lives in the existing
workspace witness store, included when you back up the owned workspace.
With capture off, the check can still run but no receipt is saved. Historical
turns without a receipt stay `NOT_RECORDED`. A readback match proves which
draft was checked, not that the check was correct.

This hook operates in the **local chat host** only. It does not intercept native
Dot/ChatGPT replies or external actions a backend takes before returning.

### Resume the same request after review

1. Run `held-draft --id REQUEST` on the private owned host to read the exact draft and its digest.
2. Review the draft against the applicable criterion using your authorized ACTIVE GATE process.
3. To publish the reviewed original draft, run:

```sh
python3 -B local_chat_host.py --workspace ./new-workspace resume \
  --id REQUEST --draft-sha256 HELD_DIGEST --review-source REVIEW_RECORD_ID
```

If the review approves a **replacement**, also pass `--reviewed-draft FILE
--reviewed-sha256 APPROVED_DIGEST` with the digest agreed during review.
The original held digest is required either way. A changed file, conflicting
review, unverified original hold, or a revised/released governing criterion
cannot publish. Use `resume` only after an allowed decision. The reference
is a caller attestation, not proof that ACTIVE GATE ran. Missing-ack and
criterion-unverified holds cannot use this release path.

The host publishes once under the original request ID, without invoking the
backend again. The original abort remains in the ledger; a distinct
retrospective action binds the verified visible reply. If the host published
but the retrospective action could not be verified, rerunning with the
**same review inputs** can recover that link rather than publish again. Older
holds without a stored draft and capture-off holds cannot be resumed. Keep
the witness and visible databases together in private workspace backups.

### What the clocks measure

- `acknowledged_at`, `review_received_at`, and the host’s `sent_at` are UTC
  wall-clock landmarks for reconstruction. They can move if the clock is
  corrected. They are not precise elapsed-time measurements or delivery
  acknowledgments from another service.
- `backend_ns` measures the subprocess round trip, including startup and I/O.
  `handler_to_ack_ns` starts once the host lock is acquired and stops before
  the acknowledgment write. Neither is pure model inference or end-to-end
  user latency. The instrument itself adds a small amount of work.
- `resume_to_publish_attempt_ns` is measured within the resume command, up to
  the publication transaction’s final receipt insert. It excludes commit
  completion, independent readback, and time waiting for review between commands.
  Don't subtract monotonic timestamps from separate processes to estimate that
  wait. Old observations stay null; a hold has no `sent_at` until publication.


## Independent request range for coverage

The host now assigns a sequence number before invoking the backend. Its own
`visible.sqlite` holds request ID, arrival time, and capture mode even if
the request gets no reply. It does not store request text in the admission
journal. Capture-off still writes nothing in the Tracer ledger or Tracer
witness; it does not disable normal host recordkeeping. Old host workspaces
are enrolled on the first new admission; no historical rows are fabricated.
See [bounded capture coverage](TURN_COLLECTOR.md#bounded-capture-coverage-read-only)
for the read-only audit. Backups of the owned host also contain its admission
metadata and must remain private.

### Count confirmed misses, not just unmatched requests

Capture is on by default for a newly initialized local workspace. No backend
tool call is needed to trigger it. After sending test or ordinary requests,
run the host's bounded, read-only reconciliation (up to 100 admissions):

```sh
python3 -B local_chat_host.py --workspace ./new-workspace coverage \
  --first first --last last
```

Both anchors are accepted request IDs, inclusive. The host waits for an
active send or resume to finish before reading the two stores. In
`owned_capture_outcomes`, `CONFIRMED_MISS` counts an on-mode, published
reply whose ledger entry is absent or whose preparation ended in an abort
with no verified recovery. The audit independently compares the committed
reply body with the receipt; the report does not expose the body. Capture
off, missing publication, unknown setup, unresolved preparation, mismatched
reply, and retrospective recovery are separate outcomes. If either source
cannot be verified, the confirmed count is unavailable, not zero.

The older `turn_window_coverage` field counts verified timely captures among
all non-opted-out admissions; subtracting its numerator from its denominator
does **not** give confirmed misses. This check applies only to requests
accepted by this host. It does not instrument existing Dot conversations.

### Automatic reconciliation after interruption

The host automatically includes the latest existing admission's read-only
`startup_reconciliation` when handling `send`, `resume`, or `report`.
A completed send/resume also includes `capture_reconciliation` for that exact
request. Both derive from the original publication and ledger stores; there is
no extra database or model invocation. A failed call may have no final report;
the next invocation can reconstruct its result. This is a local CLI lifecycle,
not a continuously running daemon or a native Dot hook.

If a process exits after committing a reply but before finishing Tracer,
the next startup reports an unresolved preparation. A repeat of the same
published ID only returns the existing reply. Before a different capture-on
request, the host may park the exact interrupted, witnessed, on-mode
preparation if it can independently verify its pending ledger reference and
publication status. This appends an abort, not a success. If the reply was
published, the audit records a confirmed miss; if no reply was published, it
records NOT_PUBLISHED and leaves the external effects unknown. No automatic
retry occurs in either case, and the next request can capture normally.
An intervening capture-off request makes no Tracer write and does not prevent
later reconciliation. Ambiguous origin, unknown mode, or unrelated
preparations are not automatically parked.

If a crash occurs after a verified ACTIVE GATE hold receipt but before its
abort, the host preserves the original held draft, digest, and hold reason.
The next capture-on request parks that hold, or an explicitly authorized
same-request reviewed resume parks it before validating the review. Neither
path silently releases or reruns a held draft. Existing hold requirements
still apply, including revision and digest checks. Full bounded coverage
remains available on demand through the same `coverage` command.
