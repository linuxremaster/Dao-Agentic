# Temporal Notepad Tracer - offline installation / recovery

r_t = P(X_t, B_t) = W_t

Pinned release: v0.6.13-r10, capture wrapper revision 3, integrated chat feedback v0.3.1.
Historical core source pins: public cd514da2c8ee0d5c454da36b85c4ec9b1b03b771; private f8a444c82972bcd1133fbad3e045630c6cda817a. Immediate shared capture baseline: r6; see runtime/PRE_SEND_CAPTURE_RECONSTRUCTION.patch.

## Install in a new sandbox

Requires Python 3.11+ with its sqlite3 module and standard library; no pip dependencies. Actual recovery performed on Python 3.13.5 / SQLite 3.46.1. External web/connector access is a host capability, not an installable Python dependency. The current package's HTTPS scholarly retrieval needs network access; the offline installation does not.

Extract ZIP into a new directory. From that directory:

    python -B install.py install --destination /path/to/new/tracer
    cd /path/to/new/tracer
    python -B install.py inspect --installation .

`seed/initial.sqlite` contains only the initialization event and exact pinned kernel. Each install copies it into `state/operational.sqlite`. Preserve existing live runs; never use seed as a substitute for missing live history. See `runtime/README.txt` and `runtime/research/OPERATIONAL_MEMORY.md`.

## Work and recovery

    python -B runtime/notepad.py --db state/operational.sqlite resume
    python -B runtime/notepad.py --db state/operational.sqlite begin --context REQUEST.json --criterion CRITERION
    python -B runtime/notepad.py --db state/operational.sqlite finish --turn TURN --response REPLY.txt --next-inference-note NOTE.txt

Supply the emitted packet before dependent work. Retain only material deltas in NOTE.txt; empty is valid. Use the bridge for actual host-read message objects, see runtime/integrations/chat_feedback/README.md. For a pending turn, recover the existing packet; do not manufacture a reply. Store raw captures under `evidence/` with recoverable references; record any external reference that cannot be relocated. Host invocation remains explicit.

## Snapshot the whole installation

Pause concurrent writes and capture-file edits. Use a new output path outside the live installation:

    python -B install.py backup --installation . --output /separate/storage/tracer-private-snapshot.zip

The snapshot contains the exact runtime, clean seed, current SQLite snapshot and local evidence directory, with a byte inventory. Save it outside the disposable sandbox (private durable storage). Keep old snapshots until a newer snapshot is recovered. The ZIP is not encrypted; store it privately or encrypt it using a separate key and trusted storage. Do not publish live database snapshots to the public repository.

## Restore a private snapshot

Extract the snapshot ZIP into a fresh directory and run:

    python -B install.py install --destination /path/to/recovered/tracer --resume-snapshot
    python -B /path/to/recovered/tracer/install.py inspect --installation /path/to/recovered/tracer

This copies the recorded database and evidence to a new installation. No source rewriting, no missing-event backfill. The default install without --resume-snapshot deliberately uses the clean seed instead.

The historical predecessor README is in history/; full predecessors are retained in Git. New installer is a separate packaging layer, not a change to the pinned Tracer executable or kernel.

## Ten-turn recovery

LLM entry point: `runtime/integrations/recovery_checkpoint/AGENTS.md`. Human commands: `runtime/integrations/recovery_checkpoint/README.md`. The counter derives from recorded finish/abort events. Each multiple of ten requires a recovery review, private backup and handoff. Use the checkpoint wrapper for subsequent recorded turns. Preserve the external archive receipt separately. No native host interception.

Manual pre-send review: see runtime/LOCAL_CAPTURE_PROCEDURE.md. Use runtime/local_capture.py review-read through the existing action wrapper; no native send hook.

Bounded source repairs: runtime/BOUNDED_REPAIR_NOTES.md. Handoff: python -B runtime/operational_handoff.py state --db state/operational.sqlite.

## r9 recovery wrapper repair

Immediate predecessor: r8, retained unchanged in Git. Successful checkpoint status is visible on stderr. Snapshot readback uses exclusive private-file creation and rejects occupied paths before backup. Local readback still establishes only local byte correspondence. Portable source reconstruction: history/R8_TO_R9_SOURCE.patch. Core event format, kernel/gate and clean seed are unchanged. Existing live ledgers are not upgraded or replaced by this clean installer.

## r10 snapshot database binding

Use the normal snapshot command from the installation whose ledger you intend to back up. If the capture database resolves elsewhere, the wrapper refuses before writing either archive. This does not add custom database support or change the ledger, seed, core, kernel, or gate. r9 remains preserved unchanged.
