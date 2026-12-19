# Temporal Notepad Tracer: operations and recovery

**Package v0.6.13-r11.** Core/event format 0.6.13, capture wrapper revision 3, chat feedback v0.3.1. This packaging revision changes navigation and file placement, not the core, kernel, gate, seed, or capture behavior. All commands below run from the extracted package or installation root.

## Install or resume

Requires Python 3.11+ with standard-library SQLite. Offline installation needs no network or third-party packages; optional external evidence retrieval needs network access.

```sh
python -B install.py install --destination /new/tracer
cd /new/tracer
python -B install.py inspect --installation .
python -B runtime/notepad.py --db state/operational.sqlite resume
```

The seed is for a new run, not a replacement for lost history. For an existing run, use its matching snapshot and installer to restore into a new directory. Recover a pending packet or explicitly abort it; never manufacture closure to migrate.

## Record ordinary work

`r_t = P(X_t, B_t)`: select a working view under the actual criterion; it may equal the source. Prune the view, not the source. Put the exact request, current state, and material source blocks in REQUEST.json. Supply the preparation packet before dependent work.

```sh
python -B runtime/notepad.py --db state/operational.sqlite begin --context REQUEST.json --criterion CRITERION
python -B runtime/notepad.py --db state/operational.sqlite finish --turn TURN --response REPLY.txt --next-inference-note NOTE.txt
python -B runtime/notepad.py --db state/operational.sqlite abort --turn TURN --reason REASON --next-inference-note NOTE.txt
```

Finish or abort once, using the actual reply or reason. A note records only a change in criterion, evidence, decision, action, or blocker that matters next. Omit the flag for null; an empty file records explicit no-change. The next packet carries the immediately preceding closure note even with `--no-feedback`; it remains participant-reported context, not a new criterion. The template at [runtime/OPERATIONAL_RECORD_TEMPLATE.json](runtime/OPERATIONAL_RECORD_TEMPLATE.json) is optional, not a runtime schema.

Use `runtime/local_capture.py` for status, begin, action, claims, finish and snapshot. `TRACER_ROOT` and `TRACER_DB` select an installation and ledger when needed. The action wrapper commits the start before execution and records return code plus exact stdout/stderr or launch error. Use the core's `import-action-start` before an external operation when possible and `import-action-result` afterward; those records are participant imports, not local execution or proof of original timing. Bind material decisions to actual source/action records and external effects to actual receipts. Preserve exact emitted replies even if evidence binding is missing.

```sh
python -B runtime/operational_handoff.py state --db state/operational.sqlite
python -B runtime/operational_handoff.py csv --db state/operational.sqlite
python -B runtime/operational_handoff.py emergency --db state/operational.sqlite
```

Handoff separates latest closure from last successful finish and preserves null, empty, and nonempty notes. Optional `--constraints FILE` supplies a JSON array of objects with nonempty `text` and `source_ref`; these are participant reports. Omission means NOT_SUPPLIED, not the absence of restrictions. Core source recovery, sequences, academic retrieval and read-only graph remain available through their CLI help.

## Capture a host-message pair

Use actual host-read JSON with `channel`, `author` (user or aeon), `message_id`, and `content.text`. Files or stdin (`-`) are accepted. Before-dependent-work capture and retrospective capture are not equivalent.

```sh
python -B runtime/integrations/chat_feedback/chat_feedback.py --tracer-dir runtime --db state/operational.sqlite chat-begin --request REQUEST.json --criterion CRITERION
python -B runtime/integrations/chat_feedback/chat_feedback.py --tracer-dir runtime --db state/operational.sqlite chat-finish --turn TURN --request-id ID --reply REPLY.json --next-inference-note NOTE.txt
python -B runtime/integrations/chat_feedback/chat_feedback.py --tracer-dir runtime --db state/operational.sqlite chat-readback --reply REPLY.json
python -B runtime/integrations/chat_feedback/chat_feedback.py --tracer-dir runtime --db state/operational.sqlite backup --output NEW_DB_PATH
```

Repeat `--recover FINISH_EVENT` or `--recover-sequence EVENT` when that earlier record matters. Conflicting repeated closure notes are rejected. Readback matches the supplied object against the stored binding.

## Manual pre-send review

When requested or warranted, save an exact UTF-8 draft before checking it. Use optional repeatable `--source-ref` for applicable recorded source events.

```sh
python -B runtime/local_capture.py action --target-ref BEGIN -- cat DRAFT.txt
python -B runtime/local_capture.py action --target-ref BEGIN -- python -B runtime/local_capture.py review-read --target-ref BEGIN --draft-ref DRAFT_RESULT --source-ref SOURCE_EVENT
```

Use the returned request, source and draft in a subsequent manual review before sending. Record any concrete conflict, disposition and changed text through the existing action mechanism. Preserve draft, selected text and actual emitted result. A hold means do not perform the held action. Missing records stay missing; do not invent revisions or backdate receipts. The read returns exact local records and hashes; it neither interprets the draft, intercepts send, nor proves provider delivery or use in the decision. [ACTIVE_GATE.txt](runtime/ACTIVE_GATE.txt) is the readable copy generated from the versioned Python requirement, not runtime configuration.

## Ten recorded closures and recovery

The [recovery agent entry point](runtime/integrations/recovery_checkpoint/AGENTS.md) remains separate. Every finish or abort counts once, not pending or unrecorded host turns. Use the existing checkpoint wrapper around begin, finish or abort (or `run --bridge chat-begin` / `run --bridge chat-finish`); direct core and bridge calls remain supported. The wrapper keeps checkpoint status on stderr and JSON results on stdout.

```sh
python -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts status
python -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts run begin --context REQUEST.json --criterion CRITERION
python -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts run finish --turn TURN --response REPLY.txt --next-inference-note NOTE.txt
```

At each due milestone, review material purpose, criterion, evidence and context; save findings and recovery steps in `evidence/HANDOFF-*.md`. Do not close a pending turn to hit a quota. Pause writes and edits during backup. Use a new archive path outside the installation. Save the archive in approved private durable storage, retrieve it separately, and record the locator only with matched bytes:

```sh
python -B install.py backup --installation . --output /separate/storage/tracer-private-snapshot.zip
python -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts ack --archive /path/snapshot.zip --readback /other/readback.zip --external-ref PRIVATE_FILE_LOCATOR --handoff HANDOFF-DATE.md
```

Ack checks inventory, readback bytes, archived ledger prefix, and included handoff; it does not upload or verify the supplied locator externally. Keep the receipt alongside the archive and restore it into `evidence/checkpoint-receipts/`. A checkpoint stays due without a valid receipt. An off-cycle backup does not reset the milestone count.

For `local_capture.py snapshot`, the capture database must resolve to the installation database; a mismatch writes neither backup nor readback. Use a new output/readback pair. Optional `--restore-to` compares the restored ledger and evidence. A local copy is not independently retrieved remote storage.

Extract a **matching** private snapshot into a new directory; run its installer:

```sh
python -B install.py install --destination /new/recovered --resume-snapshot
python -B /new/recovered/install.py inspect --installation /new/recovered
```

Snapshots include the runtime, current ledger and evidence; they are not encrypted by this package. Keep them private, and keep older snapshots until the new one is independently recovered. Do not publish private ledgers, evidence or captures.

## Where older material went

- [History and exact recovery paths](history/README.md), including the public-safe first-use receipt and precise reconstruction records.
- [Source references](runtime/research/SOURCE_REFERENCES.md), [operational definitions](runtime/research/OPERATIONAL_MEMORY.md), and [memory research](runtime/research/MEMORY_PRUNING_AND_ABLATION_2026-12-14.md). These are sources, not operating requirements.
- The immutable r10 ZIP in the project distribution retains all original guides and paths. This r11 guide does not assert host delivery, automatic capture, judgment improvement or migration of any live installation.
