# Temporal Notepad Tracer

**Repair candidate `c3-repairs-140-c4`** • core/event format 0.6.13
• Python 3.11+ with SQLite • Linux for the owned host. Use this single folder
for installation, operation and private recovery. Existing installations keep
their own matching installers.

This offline candidate builds on accepted c3-repairs-138-r3.
Use disposable copies for independent retest. Mandatory review and promotion remain on hold. See the [repair checks](AUDIT.md)
for receipt qualification, preparation binding, manual review and revision
adoption. Use a fresh destination. The owned host acknowledgment protocol is unchanged.

## Before committing a reply or action

Use the [current review](runtime/ACTIVE_GATE.txt) in the prepared projection.
A criterion can be satisfied while the objective is missed. Recover relevant
evidence and apply warranted corrections before acting. Hold a dependent action
if the evidence or authority it requires is missing. The model's reasoning
is unobserved. A response flag selects further review, and a recorded result
describes only the observed outcome.

The installed [Environment](policy/environment.md) and [Notepad](policy/temporal_notepad.md)
retain their own scopes. The [combined kernel](runtime/DAO_ENVIRONMENT_PLUS_NOTEPAD.md)
matches the pinned combined owner source. New default installations use the clean
kernel-bound initialization from r11. New local and Codex hosts bind that kernel.
An existing ledger retains its own init bytes and any absence of a binding.
History, research notes and old gate text are evidence, never automatic instructions.

**New here? [Start with the operations user manual](USER_MANUAL.md).**

One portable folder for the append-only ledger, evidence projection, correction lookup, and capture checks. Install into a new folder; do not replace a working installation in place.

```sh
python3 -B install.py install --destination /path/to/new-tracer
cd /path/to/new-tracer
./tracer view
./tracer projection-audit
```

## Checkpoint on entry and after closure

Read the [active checkpoint instructions](runtime/integrations/recovery_checkpoint/AGENTS.md)
and [command guide](runtime/integrations/recovery_checkpoint/README.md).
From the installation root, check status before dependent work on entry,
after a restore or historical continuation, and after direct finish or abort.
The example below counts the core ledger. For local chat or a session, use
the [matching database and receipt directory](runtime/integrations/recovery_checkpoint/README.md#workspace-ledgers)
for both status and acknowledgment. Each ledger has its own milestones.

```sh
python3 -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts status
```

Every 10 recorded closures, review the current purpose, criterion, evidence
and context. A pending turn contributes nothing to the count. Never close a
turn to reach a checkpoint. A non-null `due_milestone` stays due until a
matching receipt covers it. Follow the guide to save a dated handoff,
back up, independently read back the archive and acknowledge it. Preserve
the receipt separately and restore it with its run.

## Ordinary work

Follow [prepare, compare, close](runtime/CRITERION_PROJECTION.md). Use the [chat bridge](runtime/integrations/chat_feedback/README.md) or [local capture wrapper](runtime/LOCAL_CAPTURE_PROCEDURE.md). Keep the raw ledger separate from the decision view.

## Capture and audit

`./tracer capture report WITNESS_DIRECTORY --ledger PATH` compares an independent witness to committed visible-chat receipts. A valid receipt can come from a turn with no criterion. The included witness generator is a fixture, not a live Dot hook; it stores no off-turn IDs. The passive meter is included alongside it. Pre-reply uses a private catalog and does not run automatically on a provider.

See [prepared evidence](runtime/CRITERION_PROJECTION.md), [audit guide](AUDIT.md), and [stewardship](policy/repository_stewardship.md). The legacy ledger is not in this distribution. A copied historical ledger can be opened with `TRACER_DB=/path/to/copy.sqlite ./tracer view`; never use the package's initialization seed to replace an existing ledger.

[Owned-handler hook candidate](OWNED_CHAT_HOOKS.md): automatic witness, pre-reply retrieval and readback in an application you control.

[Runnable local host](LOCAL_CHAT_HOST.md): use the hooks through real SQLite-backed publishing and readback, with your own backend command.

[Manual Dot capture entry](MANUAL_CHAT_HOOK.md).

[Consolidated turn evidence index](TURN_COLLECTOR.md).

## Continuing a historical installation

Pause writers. Preserve the original installation, external stores, trusted
snapshot and its independently recorded digest. A release ZIP contains no
operator history. For an unsnapshotted r11 installation, use its verified
`install.py backup --installation OLD --output PRIVATE.zip` first.
Confirm the snapshot digest, extract privately and verify the complete snapshot
inventory before executing its trusted matching installer. Never substitute
the new installer or a seed. Use separate, nonexistent destination paths outside
the source and restore directories.

```sh
# Run from this successor folder. Set SNAPSHOT to the trusted extracted r11 snapshot.
umask 077
(cd "$SNAPSHOT" && sha256sum -c BUNDLE_SHA256SUMS.txt)
python3 -B "$SNAPSHOT/install.py" install --resume-snapshot --destination "$RESTORED"
python3 -B "$RESTORED/install.py" inspect --installation "$RESTORED"
python3 -B install.py install --continue-r11 "$RESTORED" --destination "$NEXT"
(cd "$NEXT" && ./tracer resume)
(cd "$NEXT" && python3 -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts status)
# If pending, read the prepared view before deciding how to proceed.
(cd "$NEXT" && ./tracer packet)
```

Compare snapshot, restored and successor event rows in order (sequence and
raw body bytes), pending reference, init kernel and all evidence paths and
bytes. The continuation option checks the release-pinned r11 installation and
runtime inventories, SQLite integrity, replay, events and evidence across the
last copy. It cannot detect loss before the supplied restore. Keep the original
snapshot and restore untouched. A pending turn stays pending. Only finish from
an actual outcome or explicitly abort a genuinely interrupted turn with its real
reason. Never close a turn to migrate or silently rebind a historical kernel.
Use the successor's own backup and inspect commands after continuation.

The option covers r11 core and evidence only. For C2 and other historical
workspaces restore with the corresponding snapshot installer, retain all stores
and use the original host for that workspace. To inspect a separate ledger copy
with this runtime, set `TRACER_DB` explicitly for `./tracer view`. That variable
does not redirect workspace backup. Stop on an inventory, binding or source
mismatch. A previously settled witness with a pending turn requires separate
reconciliation. Never retry an uncertain send.

## Private workspace backup

Pause all writers first. Save any private tickets and host evidence you want to retain in the installation's `evidence/` folder. Fresh installs create a baseline for the new core ledger and empty evidence directory automatically. No Codex session or owned host is assumed. For a known-good older installation without a plan, run `python3 -B install.py workspace-plan --installation . --owned /path/to/owned-host` once (omit `--owned` if unused). To declare an owned host required before the first backup of a fresh install, create a separate plan with `workspace-plan --installation . --owned /path/to/owned-host --output /private/plan.json` and use `backup --expected /private/plan.json`. Then `python3 -B install.py backup --installation . --workspace --owned /path/to/owned-host --output /private/workspace.zip` (omit `--owned` in both if unused). Add `--require-evidence park-ticket.json` during planning to explicitly require that file under `evidence/`. The workspace backup refuses a missing plan or missing expected stores; it never searches outside this scope. The restored installation carries its observed inventory forward. To intentionally change scope, create a new plan with `workspace-plan --output PLAN` and pass `backup --expected PLAN`. A workspace archive includes the core ledger, evidence, Codex session ledgers, and the explicitly selected local host's ledger, visible replies and witness state. Restore from a trusted extracted archive using `python3 -B install.py install --resume-snapshot --destination /new/install`; an included host is restored under `owned/`. The archive contains private records. It does not include any provider's own history or unselected external workspaces; a local archive is not off-machine durability. The regular backup command remains core-only.

Workspace backup takes the selected local host's writer lock and withholds the output if it detects a changed database, evidence file, or store list during the copy. This is not a cross-store transaction: still pause independent writers that do not honor the host lock, and keep the original private archive until a restore is verified.

A selected owned host is bound by the SHA-256 of its original ledger initialization event (logical lineage, not a filesystem path or physical-host authentication). Moving or restoring the same lineage preserves the binding. A v1 presence-only plan that already selected a host cannot verify that identity; explicitly create a v2 plan using a new `--output` after selecting the intended host. A legacy bound-host snapshot may restore as `RESTORED_LEGACY_HOST_UNBOUND`; the old plan is retained, not silently re-enrolled. A distinct host identity requires an explicit new plan. A deliberate clone of the same lineage is not distinguishable by this identity.

A verified workspace backup enrolls newly archived entries into the selected live plan; it does not remove existing requirements. The receipt reports `ADVANCED`, `UNCHANGED`, or `UNVERIFIED` separately from archive creation. If enrollment is unverified, retain the archive and inspect its inventory before retrying. Failed backup attempts never expand the plan.

Restoring a workspace archive reuses its verified plan. A legacy/core-only restore without a plan leaves workspace planning unverified instead of treating the files that happened to restore as a complete new baseline. Core-only backup remains available without a plan.

Optional token accounting: [setup, scope and totals](TOKEN_ACCOUNTING.md).

## Reviewing older evidence in this offline candidate

A pending correction can still appear in its historical packet even when
its current receipt lacks a verified identity. Inspect `packet --turn N`
and `raw-event --seq N` alongside the original host input. An installed
revision can remain in place with unresolved support. An independently
supported source can still qualify. The passive meter may report
`unknown` where a settled witness says `gap`. Neither establishes
that a reply was absent.

After a disposable backup, check the package revision in
`snapshot/metadata.json` and compare the archived files with the source
inventory. Verify the restored pending state before any continuation.
Follow [the audit procedure](AUDIT.md) using synthetic data only.
