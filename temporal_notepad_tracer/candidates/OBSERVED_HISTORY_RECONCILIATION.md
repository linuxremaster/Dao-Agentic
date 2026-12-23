# Observed-history reconciliation: optional caller adapter

The separately versioned executable adapter preserves actual visible occurrences and timing
in the existing Tracer ledger, not another state store. It is a parameterized, public-safe
form of the private operational adapter. The exact r3 standalone archive does not contain
this optional repository-level adapter, nor an automatic native provider hook.

Use an existing criterion-bound installation and authorized, single-room ledger. Select
an existing preparation event as the explicit action-record target. Establish the initial
observed boundary from actual host history rather than guessing a message ID. Supply the
same room and anchor on subsequent calls. Read the current boundary before fetching
each page; verify its host identity and room independently. This adapter does not access a
provider or supply a native hook.

```sh
python -B candidates/observed_history_reconciliation.py --installation /path/to/install \
  --ledger /path/to/ledger.sqlite --room ROOM --anchor VERIFIED_INITIAL_ID \
  --target-preparation PREPARATION_EVENT
# Then pass --page PAGE.json to the same command.
```

PAGE.json holds exact authorized visible host messages (ChatGPT-style channel, author,
message_id, content.text, timestamps and reply_to_id where observed), plus room_id,
boundary, partial (boolean) and records (maximum 50). Optional stage_timing contains
workspace_attach_ms and history_read_ms, nonnegative integers or null. Measure caller
elapsed time at the respective call boundaries; label the supplied wall-clock deltas as
such. Unknown is null, not zero. Attach timing belongs to the first page only; later
pages use null. Do not supply provider inference duration in place of observed stages.

The recorder measures replay/index and counting/preparation with a monotonic clock,
persists them with the existing action result before append, and verifies replay.
No write for empty history; the timing scope excludes append/commit and provider
inference. Native history partial remains source-reported, not verified completeness.
The local owned host separately already reports backend duration, handler-to-ack
duration and UTC publication timestamps. The adapter does not imply causal model
uptake or pre-action review.

```sh
(cd candidates && python -B -m unittest -v test_observed_history_reconciliation)
```

Three targeted tests against exact r3 passed: stage persistence and replay, null/invalid
duration and no-write handling, occurrence identity and room/boundary checks.
Private configuration, messages, ledger, timings tied to private IDs, and automation
state are withheld; their publication is unnecessary for source reconstruction.
