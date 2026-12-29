# Token accounting (optional, observational)

`./tracer tokens` reads the selected ledger without altering it. It covers
ordinary chat, manual Dot capture, Codex hook ledgers, and owned-host ledgers.
Use `TRACER_DB=/path/to/ledger.sqlite ./tracer tokens` for a different ledger.

## Reference tokenizer

For an installed workspace, select the optional managed tokenizer once:

```sh
./tracer tokenizer-setup --download
./tracer tokens --compact
```

The setup is explicit. It retains verified artifacts for a later offline
restore. See the setup section below for an offline installation.

The meter uses a hash-verified local vocabulary (o200k_base or cl100k_base).
It never fetches vocabulary on the request path, and ordinary capture continues
without this dependency. If missing, tokens are null (not 0); byte and character
counts are retained. Counts use ordinary-text tokenization without special
message framing. Reference encoding counts are not provider billing counts.

## Sources and totals

Ledger source totals and per-turn rows are classified separately:
- `request`: first user block (observed input); other context blocks grouped
  by role, including materialized external source content and recovered messages.
- `reply`: finish response (recorded output, not automatically delivery proof).
- `projected_view_json`: reconstructed criterion-conditioned view, including
  selected history and correction context. Not proof of prompt delivery.
- `action_arguments_json` and `action_result_json`: canonical serialized
  recorded tool/operation input and output, including imported receipts.
- `recorded_event_storage`: all stored event JSON, a distinct overlapping
  storage total including metadata, not inference consumption.

Never add projected views, action receipts or stored-event totals to
visible conversation totals; these are overlapping accounting surfaces.
Counts are sums of independently tokenized blocks, not a retokenized concatenation.
Repeated observations are counted as recorded exposures, not unique facts.

For comparison, save an explicit JSON map of exact request IDs to observed
model and reasoning setting, e.g. `{"request-1":"Instant","request-2":"Max"}`.
Pass `--mode-labels labels.json`; unresolved labels remain UNLABELED.
Per-mode completion counts and request/reply totals are separate. Each total
includes counted-record coverage; an unavailable tokenizer or absent records
cannot be reported as zero actual tokens. Compare the same encoding, task
distribution, capture coverage and independent criterion outcomes.

Owned host additionally records one receipt per actual backend invocation
while capture is on, even when a draft is withheld. It measures serialized JSON
stdin and decoded stdout, not hidden provider prompts or hidden reasoning.
The token receipt in `visible.sqlite` retains counts, digests, request and
invocation IDs, preparation reference, operator-supplied `--model-mode`,
tokenizer identity, backend state and protocol outcome. Original bytes live
separately in the [private witness](LOCAL_CHAT_HOST.md#protocol-failures-and-private-recovery-evidence)
even when token receipts are unavailable. `--token-encoding` selects the reference tokenizer.
The ack-v1 backend may include an optional standardized `usage` object with
nonnegative integer `input_tokens`, `output_tokens`, `total_tokens`,
`reasoning_tokens`, `cached_input_tokens`.
This is labeled ADAPTER_REPORTED, with known totals and reporting denominators;
reasoning and cached tokens are subsets, not extra tokens to add. Invalid
or absent reports remain visible. An interrupted attempt can retain input
without output. Opted-out invocations do not create token receipts.

For an unambiguous envelope, an inconsistent or malformed supplied usage
report (including explicit null) records `INVALID_REPORT` and contributes
nothing to provider totals. Omitted usage records `NOT_REPORTED`. Neither
changes the gate decision. Duplicate members anywhere, including in usage,
still invalidate the envelope for ordinary publication.

`backend_state` records subprocess outcome. The v1 measurement fields
`state` and `complete` retain their historical treatment of undecodable bytes
as failed text measurement. A returned stream may fail protocol validation.
Byte and character counts cover observed stdout, including withheld drafts.
If a counter raises, known sizes and digests survive with null tokens and
`COUNTER_FAILED`. A receipt or token count establishes no publication,
review, or transcript match. Check the host and ledger separately.

Ambiguous output earns no provider credit. The reader excludes duplicate-key
or misbound receipt rows and counts them in `rejected_observations`. Older
adapter reports lack evidence of unique source keys. The detail view retains
their original values in `recorded_provider_usage`, classifies otherwise
plausible reports as `LEGACY_UNVERIFIED` and excludes them from provider
totals. No historical SQLite row is rewritten by this reader.

```sh
TRACER_DB=/path/to/host/ledger.sqlite ./tracer tokens --owned /path/to/host
```

The owned summary joins to that host's dedicated ledger and reports admission
coverage, missing receipts and opted-out requests. It does not estimate
unseen turns, access hidden model state, label unlabeled historical turns, or
assert the actual ratio of hidden to visible tokens. Provider model-side
delivery and all-in inference usage stay unknown without provider telemetry.
No change to the Tracer's criterion or enforcement policy.

For a source not captured by Tracer, use `--external evidence.json` with an
explicit array of records containing `id`, `direction` (input/output),
`source` (e.g. MCP result or file), `mode_label` (string or null), exact
UTF-8 `text`, and its `sha256`. Duplicate IDs and mismatched source digests
are rejected. Source/direction/mode totals are separate from the ledger and
host to avoid silently double-counting overlapping evidence. This is import
for analysis, not an automatic hook into inaccessible sources. The report
does not contain the supplied text.

## Consistent installed activation and restore

The supported opt-in setup is now `./tracer tokenizer-setup --download` in
an installed workspace, or `./tracer tokenizer-setup --wheelhouse DIR
--vocabulary FILE` for an offline source. The explicit download fetches public
binary wheels and a pinned vocabulary; regular capture never fetches anything.
The setup retains exact wheel filenames and SHA-256 hashes plus the vocabulary
in the existing evidence directory. Installed dependency files are rebuildable
state, not another ledger. Both `python3 local_chat_host.py` and
`./tracer tokens` use this same installation-local tokenizer automatically.
Legacy environment-configured tokenizer use remains supported if no managed
setup has been selected.

After backing up, restore with `install.py install --resume-snapshot
--restore-tokenizer --destination NEW_DIR` to explicitly rebuild offline from
the retained wheels. Without this explicit flag, or on an incompatible
platform where rebuild fails, ledger restore remains usable and tokenizer
counts remain unavailable. Alternatively run `./tracer tokenizer-setup
--restore` after restoring. Use a fresh installation for incompatible
dependencies; never overwrite retained tokenizer evidence. Wheel hashes bind
reconstruction, not independent trust in the original package publisher.

Use `./tracer tokens --compact` for the same source and mode totals without
per-turn/per-invocation detail, or omit the flag to audit the exact source
bindings. Failed backend attempts retain available raw stdout bytes (digest
and byte count); truncated/non-UTF-8 output has unknown character/token count.
Valid partial stdout is counted as partial, never as a completed reply.
Partial provider usage is accepted only when every reported component and
subset can fit the reported total. Unknown components are not imputed.

An operation report or setup summary is not a chat reply. Count it as a
separately labeled operational/external payload if needed; record a visible
reply only from exact host message readback. Native Dot/MCP automatic capture
is still not configured.

## Task-declared scope and comparison integrity

Raw inventory remains available without a declared criterion, labeled
`RAW_UNBOUND_INVENTORY`. A validated scoped report uses the same tokenizer and
external source inventory, but requires a prior task-declared contract and a
separate source witness. Do not derive the required groups or their expected
counts from the subset being measured.

1. Declare the task's governing criterion during preparation. Then record a
   scope contract before examining the captured subset:
   `./tracer tokens --preparation-ref 12 --declare-scope scope.json`.
   Contract example (use the actual boundary and source names, not these
   placeholders):

   ```json
   {"basis":"all visible I/O for the specified request","boundary":"request-1",
    "encoding":"o200k_base","cohort_policy":"MATCH_COUNTS","required":[
      {"direction":"input","source":"user","expected_count":1},
      {"direction":"output","source":"final","expected_count":1},
      {"direction":"output","source":"tool","expected_count":null}
    ]}
   ```

   The declaration binds the existing criterion ID, revision and declaration
   event. A changed contract requires a separate explicit preparation; a repeat
   of the identical declaration is safe. The resolver rejects every scoped
   report on a preparation containing multiple declaration starts, including
   those introduced by generic imports. Raw records remain accessible.

2. Independently enumerate the required source groups from the observation
   surface. Record a separate witness, even when one required source is
   unavailable:
   `./tracer tokens --scope-ref S --record-witness witness.json`.
   Shape: `{"source_ref":"host readback locator","groups":[{"direction":"input",
   "source":"user","status":"COMPLETE_REPORTED","records":[{"id":"message-id",
   "sha256":"64 lowercase hex characters"}]}]}`. Supply every required group;
   use `PARTIAL` or `UNAVAILABLE` when warranted. A group with unknown count
   remains dependent on the reported enumeration. Witnesses are participant
   imports, not a claim that the host's enumeration is independently complete.

   A scoped report requires the declaration start and result before the
   preparation's finish or abort, and the witness start strictly after the
   declaration result. A witness may be recorded after closure. Generic
   retrospective imports remain readable as evidence; out-of-order scope
   or witness records cannot produce validated totals or be reused by the
   declaration/witness helpers.

3. Run the actual report with
   `./tracer tokens --scope-ref S --witness-ref W --external evidence.json`.
   The existing external inventory validator checks exact UTF-8 digests and
   measures text. Required groups, declared counts, occurrence IDs, digests,
   witness status, tokenizer and unexpected sources are checked. Only
   `MATCH_DECLARED_WITNESS` has `validated_tokens`; otherwise the observed
   subtotal remains available and validated total is null. Report scope
   matching is relative to the declared contract and supplied witness.

4. Declare `cohort_policy` before the witness: `MATCH_COUNTS` compares the
   independently witnessed occurrence count per required group;
   `MATCH_OCCURRENCES` additionally requires exact occurrence IDs and digests;
   `DECLARED_SCOPE_ONLY` deliberately makes no cohort claim. Older declarations
   without a policy remain readable but cannot support an equivalent-coverage
   claim. For equivalent coverage supply
   `--compare equivalent --other-scope-ref S2 --other-witness-ref W2
   --other-external other.json` along with the first report arguments.
   Both source inventories are recomputed; different criterion bindings, basis,
   boundary, required groups, tokenizer, unmatched witness, or mismatched
   task-required cohort reject (exit 2). Results distinguish
   `EQUIVALENT_MATCHED_COUNTS` from `EQUIVALENT_MATCHED_OCCURRENCES`.
   For only matching declarations use `--compare declared_scope`; it labels
   `DECLARED_SCOPE_COMPARISON` and exposes observed count/occurrence differences.
   For intentionally different windows or source scopes use
   `--compare cross_scope`; status is `EXPLICIT_CROSS_SCOPE`, retaining both
   scopes and observed subtotals. A count match is not an identity match.
   Token counts remain diagnostic observations.

All records live in the existing append-only ledger; no new state owner.

Scoped exports identify ledger_lineage and through_event from the report's read snapshot. This binds the report to the evaluated history boundary, not a later declaration. Backend stdout is measured as observed bytes, decoded strictly for text/token counts; undecodable stdout retains byte count and digest with unknown character/token counts. Valid stdout is not invalidated by malformed diagnostic stderr.
