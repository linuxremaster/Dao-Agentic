# Run Tracer hooks in a local chat host

Linux, Python 3.11+, no service credentials. The host commits published replies to one SQLite store, keeps the witness in another and uses the Tracer ledger for criterion-linked history. Only run backend commands you trust: they receive request text and any verified correction. Nothing is installed into Dot or sent to a model by default.

From the extracted or newly installed folder:

```sh
python3 -B local_chat_host.py --workspace ./new-workspace init
python3 -B local_chat_host.py --workspace ./new-workspace send \
  --id first --text "Summarize the next step." \
  --criterion "State only the next verified step" \
  --backend python3 -c 'import json,sys; print(json.dumps({"text":json.load(sys.stdin)["text"],"gate_ack":"NOT_NEEDED"}))'
python3 -B local_chat_host.py --workspace ./new-workspace read --id first
python3 -B local_chat_host.py --workspace ./new-workspace report
```

Replace the echo command with a model adapter. The backend reads one JSON object on stdin with `text` and `correction` (verified card or null) and writes one JSON object with the reply and acknowledgment on stdout (see below). Put `--backend` last. For an authorized handoff, pass `--continue-ref REF --catalog FILE --key KEY`; add `--require-correction` if the turn depends on that correction. See the audit guide for card format. A catalog is not generated silently. No private catalog or transcripts are packaged.

The workspace serializes local writers. Reusing a published ID returns the committed reply without invoking the backend again; use unique IDs per accepted host request. After interruption, inspect `read`, then `report`; a visible reply is not a guarantee of a Tracer receipt. A witnessed but uncommitted ID may need operator reconciliation; this host does not resend automatically. The off toggle has been removed. Legacy workspaces already configured off suspend before calling the backend or publishing until explicitly enabled; their admission journal still records the suspended request. Witness `gap` means no matching capture after settlement, not necessarily that the application published a reply.

## Mandatory pre-reply loop (no off toggle)

The acknowledgment and verified preparation/receipt are mandatory for every new
publication through this owned host. It initializes enabled. Inspect with
`automation status`. There is no `automation off`, `--off`, or
`--automation off` option; those requests are rejected before generation.
The enable-only `automation on` command allows a deliberately paused legacy
workspace to resume. A legacy off or unknown state cannot publish and is not
silently opted in. The old `--automation on` argument is accepted for command
compatibility but cannot override a paused default; first use the explicit
enable command. Stop using the host to stop capture; there is no bypass.

The old `--consequential` flag remains accepted but is not needed; all new
publications require the same check. Already published request IDs remain
readable/idempotent. This sequence governs the owned host, not native Dot
settings or mandatory use of the host itself.

## Reproduce the handoff

```sh
python3 -B -m unittest -v test_local_chat_host
```

The test uses separate handler processes and two deterministic backend programs. The second gets an exact source-linked correction before generation despite receiving only a fresh request. It commits the corrected answer to the actual host database; an independent CLI read confirms the visible reply and the Tracer receipt matches. The test also checks an invalid correction is held, duplicate submission does not call the backend again, and a legacy paused host does not generate or publish. This verifies the local path, not reasoning quality across real models or performance at swarm scale. This is one local, authorized workspace, not a shared service or a design for thousands of direct SQLite writers.

## Per-turn ACTIVE GATE acknowledgment

Every local backend invocation receives the existing short `gate_check`
before it proposes a response. The owned host now requires a verified preparation,
a valid reported acknowledgment, and an acknowledgment receipt before publishing
the draft. No separate model call, new policy owner, or case-specific context is
introduced. New requests do not inherit old gate criteria by default; only explicit
criterion/continuation options select them.

The default backend protocol is now `ack-v1`. The adapter returns one JSON object,
e.g. `{"text":"The proposed substantive reply","gate_ack":"NOT_NEEDED"}`.
Evaluate the final draft within the same call. Invoke for every admitted turn. NEEDED/NOT_NEEDED determine review, never whether the invocation happens. Only the text field is published.
An otherwise valid JSON reply with an omitted/invalid acknowledgment is MISSING.
Legacy text adapters can use `--backend-output text`; their drafts are held as MISSING (the raw output is still accounted for).

- NOT_NEEDED + prepared view + committed acknowledgment receipt: publish normally.
- NEEDED: hold the exact draft for caller review through ACTIVE GATE.
- MISSING: hold the exact draft for review, including ordinary requests. A missing
  or malformed acknowledgment never becomes NOT_NEEDED by default.
- Unverified mode, preparation or criterion, or failure to record the receipt:
  withhold publication. No invented receipt or automatic retry.
- Off controls are not exposed. Legacy off or unknown mode suspends before
  generation; nothing is published and no private capture is forced.


The existing receipt records request ID, exact draft digest and timing and is
read back from the committed witness before publication. NEEDED and MISSING holds retain the private draft when captured;
the same existing review/resume path applies to either, including restart.
The host requires the caller-attested review and exact digest before releasing
a held draft; it does not run ACTIVE GATE itself or independently prove that
a substantive review occurred. Publication and readback remain distinct.
Use `gate-status --id REQUEST` for the reported acknowledgment and exact
visible match. Historical turns without receipts stay NOT_RECORDED.

This is a deterministic admission/publication sequence in the **owned local host**,
not a semantic oracle. It cannot intercept native Dot/ChatGPT replies or actions
taken inside the backend before return. The host exposes no off toggle; a legacy suspended workspace cannot publish. This is not a provider-wide controller.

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
