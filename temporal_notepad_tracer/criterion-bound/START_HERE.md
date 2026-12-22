# Temporal Notepad Tracer

**New here? [Start with the operations user manual](USER_MANUAL.md).**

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

[Optional manual Dot capture wrapper](MANUAL_CHAT_HOOK.md).

[Consolidated turn evidence index](TURN_COLLECTOR.md).

## Private workspace backup

Pause all writers first. Save any private tickets and host evidence you want to retain in the installation's `evidence/` folder. Fresh installs create a baseline for the new core ledger and empty evidence directory automatically. No Codex session or owned host is assumed. For a known-good older installation without a plan, run `python3 -B install.py workspace-plan --installation . --owned /path/to/owned-host` once (omit `--owned` if unused). To declare an owned host required before the first backup of a fresh install, create a separate plan with `workspace-plan --installation . --owned /path/to/owned-host --output /private/plan.json` and use `backup --expected /private/plan.json`. Then `python3 -B install.py backup --installation . --workspace --owned /path/to/owned-host --output /private/workspace.zip` (omit `--owned` in both if unused). Add `--require-evidence park-ticket.json` during planning to explicitly require that file under `evidence/`. The workspace backup refuses a missing plan or missing expected stores; it never searches outside this scope. The restored installation carries its observed inventory forward. To intentionally change scope, create a new plan with `workspace-plan --output PLAN` and pass `backup --expected PLAN`. A workspace archive includes the core ledger, evidence, Codex session ledgers, and the explicitly selected local host's ledger, visible replies and witness state. Restore from a trusted extracted archive using `python3 -B install.py install --resume-snapshot --destination /new/install`; an included host is restored under `owned/`. The archive contains private records. It does not include any provider's own history or unselected external workspaces; a local archive is not off-machine durability. The regular backup command remains core-only.

Workspace backup takes the selected local host's writer lock and withholds the output if it detects a changed database, evidence file, or store list during the copy. This is not a cross-store transaction: still pause independent writers that do not honor the host lock, and keep the original private archive until a restore is verified.

A selected owned host is bound by the SHA-256 of its original ledger initialization event (logical lineage, not a filesystem path or physical-host authentication). Moving or restoring the same lineage preserves the binding. A v1 presence-only plan that already selected a host cannot verify that identity; explicitly create a v2 plan using a new `--output` after selecting the intended host. A legacy bound-host snapshot may restore as `RESTORED_LEGACY_HOST_UNBOUND`; the old plan is retained, not silently re-enrolled. A distinct host identity requires an explicit new plan. A deliberate clone of the same lineage is not distinguishable by this identity.

A verified workspace backup enrolls newly archived entries into the selected live plan; it does not remove existing requirements. The receipt reports `ADVANCED`, `UNCHANGED`, or `UNVERIFIED` separately from archive creation. If enrollment is unverified, retain the archive and inspect its inventory before retrying. Failed backup attempts never expand the plan.

Restoring a workspace archive reuses its verified plan. A legacy/core-only restore without a plan leaves workspace planning unverified instead of treating the files that happened to restore as a complete new baseline. Core-only backup remains available without a plan.

Optional token accounting: [setup, scope and totals](TOKEN_ACCOUNTING.md).
