# Temporal Notepad Tracer

One portable folder for the append-only ledger, evidence projection, correction lookup, and capture checks. Install into a new folder; do not replace a working installation in place.

```sh
python3 -B install.py install --destination /path/to/new-tracer
cd /path/to/new-tracer
./tracer view
./tracer projection-audit
```

## Prepare, inspect, close

1. Start from the current request. Declare the actual decision criterion or continue the exact governing declaration event. Do not manufacture one for routine capture.
2. Add `--projection-source EVENT[:BLOCK_ID]` for prior evidence that could change the next action; use `--correction-catalog FILE --correction-key NAME` for a reviewed exact correction pair. Read the prepared output before the dependent action.
3. Verify the action separately. Closing a turn ties its result to the preparation. A criterion declared at closure applies prospectively; it cannot legitimize an earlier response.

The SQLite ledger remains the richer source. The kernel checks the exact governing declaration, ledger boundary, explicit prior selections, and correction revision. A changed criterion is detectable even when its text is unchanged. An unmatched correction is rejected, not silently substituted. The view is mechanically bound but does not infer semantic relevance or prove the model used it.

## Capture and audit

`./tracer capture report WITNESS_DIRECTORY --ledger PATH` compares an independent witness to committed visible-chat receipts. A valid receipt can come from a turn with no criterion. The included witness generator is a fixture, not a live Dot hook; it stores no off-turn IDs. The passive meter is included alongside it. Pre-reply uses a private catalog and does not run automatically on a provider.

See [prepared evidence](runtime/CRITERION_PROJECTION.md), [audit guide](AUDIT.md), and [stewardship](policy/repository_stewardship.md). The legacy ledger is not in this distribution. A copied historical ledger can be opened with `TRACER_DB=/path/to/copy.sqlite ./tracer view`; never use the package's synthetic seed to replace an existing ledger.
