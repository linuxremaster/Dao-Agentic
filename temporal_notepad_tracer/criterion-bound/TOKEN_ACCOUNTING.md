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
The existing host SQLite store retains counts, digests, request and invocation
IDs, operator-supplied `--model-mode`, tokenizer identity and invocation state,
not copies of backend text. `--token-encoding` selects the reference tokenizer.
The ack-v1 backend may include an optional standardized `usage` object with
nonnegative integer `input_tokens`, `output_tokens`, `total_tokens`,
`reasoning_tokens`, `cached_input_tokens`.
This is labeled ADAPTER_REPORTED, with known totals and reporting denominators;
reasoning and cached tokens are subsets, not extra tokens to add. Invalid
or absent reports remain visible. An interrupted attempt can retain input
without output. Opted-out invocations do not create token receipts.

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
