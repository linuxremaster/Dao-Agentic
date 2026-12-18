# Muse local Tracer capture procedure — 2026-12-15

Objective: bracket recorded work without replacing the objective with a measurable proxy.

For each recorded turn:
1. Write context containing the exact operator request, current state, and material source blocks.
2. Run checkpoint wrapper `run begin` before dependent work. Retain packet and begin event ref.
3. For every local process operation that changes state or produces load-bearing output, use existing Tracer `run-action --target-ref BEGIN_REF --argv argv.json`. Start is committed before execution; result records return code and exact stdout/stderr bytes or launch exception.
4. For external connector/tool operations not locally executed, use `import-action-start` before the operation when possible and `import-action-result` after. Imports are PARTICIPANT_IMPORTED, not locally observed execution; importing afterward does not establish original timing.
5. Finish with exact visible response, evidence-bound decisions referencing begin blocks and action event refs, operational claims only as exact local-execution observation objects, and a material-delta next-inference note or explicit empty note.
6. SQLite transaction persists preparation, closure, and next-inference note locally. Do not create a complete installation snapshot after every closure. Use incremental DB/evidence persistence for ordinary closures; create complete recoverable snapshot/readback/restore at checkpoint milestones, material runtime/evidence changes, or when recovery is claimed.
7. Record external consequences only from an actual source receipt. No receipt means external effect/acknowledgment NOT ESTABLISHED.

Not closed by this procedure: native host interception, provider delivery, proof packet was used, operative internal reasons, unrecorded host turns, semantic support from retrieval/record validity. Captured, delivered before inference, and used in decision remain separate claims.


Optimization adopted 2026-12-15: use `local_capture.py (installed: evidence/local_capture.py; set TRACER_ROOT/TRACER_DB when outside installation)` for status/begin/action/claims/finish/snapshot. It sets PYTHONDONTWRITEBYTECODE=1, derives operational claims from the actions CLI without importing runtime modules, decodes run-action stdout/stderr, auto-generates claims at finish, and combines snapshot + separate readback hash comparison (+ optional restore). Restored copies are disposable after exact event/evidence comparison; retain snapshot, readback, and result separately. Do not prune source evidence or the live ledger.


Operational semantics rule adopted 2026-12-15: record semantics only as operational definitions tied to extensional semantics/operationalism—observable actions, measurable steps, verifiable outputs. `OPERATIONAL_RECORD_TEMPLATE.json` is an optional local format aid, not a mandatory recording schema or additional semantic layer. Exact operator request and exact visible response are retained as source records, not semantic claims. Purpose/criterion/decisions/next note use objective/source refs/action refs/observable output/verification/status/not_established fields. Do not replace objective with measurable proxy or semantic compliance declaration.


Three-surface correction 2026-12-15:
- Source history: preserve exact requests, responses, execution records, scientific evidence, contradictions, and corrections.
- Working context: ablate redundant prose semantics; carry actual actions, applicable conditions, source bindings, verifiable outputs, and consequential uncertainties.
- Inference handoff: carry only material changes; do not repeatedly summarize unchanged objectives, policies, historical reasoning, or resolved distinctions.
- Unobservable objective is retained; inability to measure effects does not discard it.
- Prune redundant representation, not historical evidence. Reduce operational overhead, not evidentiary fidelity.

Operational handoff finish 2026-12-15:
- `operational_handoff.py csv` generates working handoff from ledger: state, constraints, unknowns, next delta only.
- `operational_handoff.py emergency` generates minimal LVEP/pending-begin checkpoint for resource exhaustion or abrupt handoff.
- Anthropomorphic/non-operational prose is ablated from working handoff, not source history.
- Local substrate finish does not establish native capture, provider delivery, packet use, swarm coordination, or external durability.

Integration note: operational_handoff.py is a selective recovery view, not a narrative handoff architecture; continuity remains DAO_ENVIRONMENT_PLUS_NOTEPAD context paste plus Tracer.

## Manual pre-send review (capture revision 1)

Use only in a recorded turn when the operator requests the review or an applicable directive warrants it. Keep the draft as exact UTF-8, and capture the draft with the existing action mechanism before comparing it. Example (substitute actual begin/result refs and paths):

    python -B local_capture.py action --target-ref BEGIN -- cat DRAFT.txt
    python -B local_capture.py action --target-ref BEGIN -- python -B local_capture.py review-read --target-ref BEGIN --draft-ref DRAFT_RESULT --source-ref APPLICABLE_SOURCE_EVENT

In an installed bundle use runtime/local_capture.py in both positions. Optional --source-ref may be repeated for applicable recorded source/directive event refs; omit it when none are needed. Use TRACER_ROOT/TRACER_DB overrides when working outside the installation.

Review the returned exact request, selected directives and draft in a subsequent manual inference pass before sending. Record the review outcome, any concrete conflicting directive and draft excerpt, and whether the reply changed using the existing action mechanism. Hash/store the exact draft and selected final. A hold means do not perform the held action. Without a conflict, do not invent a revision. Record the actual emitted reply or tool action, and use the existing closure and evidence binding.

The review-read action returns exact selected records and local UTC capture time, draft/result event hashes and framed ledger prefix hashes. It does not intercept sending or interpret the draft. Participant reports, provider delivery, host message IDs, host readback and the independent inference boundary remain separate. Mark missing captures missing; do not backdate or manufacture an original receipt. Private chat text and live ledgers are not public package contents.

## Handoff source repair r8

`python -B operational_handoff.py state --db PATH` uses the core lifecycle view. CSV and emergency modes distinguish the latest finish/abort closure from the last successful finish. Null, empty and nonempty notes remain distinct; note text is not stripped. Installed paths use `runtime/operational_handoff.py`.

No bus restriction is inferred. Optional `--constraints FILE` accepts a JSON list of objects with nonempty `text` and `source_ref` strings, supplied for this invocation. These are participant reports, not verified authorization. Without the flag, constraint status is NOT_SUPPLIED; this does not cancel any applicable restriction. TRACER_ROOT/TRACER_DB overrides are supported.

## Capture wrapper revision 2 / installation r9

Successful wrapper calls forward checkpoint/status stderr while keeping JSON stdout separate. Snapshot refuses an existing derived readback (including a symlink) before creating the backup; the copy itself uses exclusive private-file creation. Choose a fresh output/readback pair. A local readback copy establishes byte correspondence, not independently retrieved remote durability. Core object/string calls remain available when temporary CLI transport is unnecessary; retain source captures and recovery evidence.

## Capture wrapper revision 3 / installation r10

Snapshot compares the resolved capture database with the resolved installation database before checking the output or invoking backup. On mismatch it refuses with no backup or readback. Use the matching installation root; custom backup database selection is not supported. A matching path alone does not establish recovery: restore and compare the captured ledger as needed.
