# Temporal Notepad Tracer

One portable folder for the append-only ledger, evidence projection, correction lookup, and capture checks. Install into a new folder; do not replace a working installation in place.

```sh
python3 -B install.py install --destination /path/to/new-tracer
cd /path/to/new-tracer
./tracer view
./tracer projection-audit
```

## Ordinary work

Follow [prepare, compare, close](runtime/CRITERION_PROJECTION.md). Use the [chat bridge](runtime/integrations/chat_feedback/README.md) or [local capture wrapper](runtime/LOCAL_CAPTURE_PROCEDURE.md). Keep the raw ledger separate from the decision view.

## Capture and audit

`./tracer capture report WITNESS_DIRECTORY --ledger PATH` compares an independent witness to committed visible-chat receipts. A valid receipt can come from a turn with no criterion. The included witness generator is a fixture, not a live Dot hook; it stores no off-turn IDs. The passive meter is included alongside it. Pre-reply uses a private catalog and does not run automatically on a provider.

See [prepared evidence](runtime/CRITERION_PROJECTION.md), [audit guide](AUDIT.md), and [stewardship](policy/repository_stewardship.md). The legacy ledger is not in this distribution. A copied historical ledger can be opened with `TRACER_DB=/path/to/copy.sqlite ./tracer view`; never use the package's synthetic seed to replace an existing ledger.

[Owned-handler hook candidate](OWNED_CHAT_HOOKS.md): automatic witness, pre-reply retrieval and readback in an application you control.

[Runnable local host](LOCAL_CHAT_HOST.md): use the hooks through real SQLite-backed publishing and readback, with your own backend command.
