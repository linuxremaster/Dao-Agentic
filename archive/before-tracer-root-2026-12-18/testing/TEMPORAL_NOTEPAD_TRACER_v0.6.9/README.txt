TEMPORAL NOTEPAD TRACER v0.6.9 - ORDINARY-WORK TRACER
2026-12-13 / ordinary-work testing / event format 0.6.9

Purpose: evidence-grounded judgment and reasoning continuity.
Research object: r_t = P(X_t, B_t).
The active requirement is ACTIVE_GATE.txt. Apply it to load-bearing judgment; recover relevant source history when it can change that judgment. Routine mechanics and ordinary conversation do not create a justification duty. No compulsory notation, universal history replay, predetermined outcome or semantic scoring.

START
Python 3.8+ standard library and local SQLite. Keep real context, responses
and databases private. Use a new DB or verify a separate pre-upgrade backup
and work on a copy; keep the old writer and backup for rollback.

  python -m unittest discover -v
  sha256sum -c SHA256SUMS.txt
  python notepad.py --db demo.db init --purpose "Investigate reasoning continuity" --kernel DAO_ENVIRONMENT_PLUS_NOTEPAD.md
  python notepad.py --db demo.db begin --context context_1.json --criterion "Verify mechanical operation"
  python notepad.py --db demo.db finish --turn 1 --response response_1.txt
  python notepad.py --db demo.db resume

The prepared packet must actually be supplied before inference by the host.
The CLI records host-prepared context and visible responses, not provider
receipt or cognitive application. Do not claim either from packet inclusion.

ACTIVE USE
Context is an ordered JSON list of blocks with id, role and content. Use
stable source-backed IDs. begin --purpose TEXT --purpose-source BLOCK_ID
records a current purpose declaration; absent declaration means unknown.
The original run purpose is not automatically the current purpose.
--criterion declares; --release releases; omission is NO_NEW_DECLARATION.
Prior criterion is historical, not a current instruction. A new begin
includes the active gate and compact references/counts for history, prior
closure evidence and linked feedback. --no-feedback hides comparison deltas only, not the active gate.
Comparisons cover context blocks, not all prepared-packet changes.

On finish or abort, --decisions FILE.json records decisions, rationale,
evidence references and status JUSTIFICATION_REPORTED or INSUFFICIENT_EVIDENCE.
See decision_example.json (synthetic, assumes event 2 and block question exist).
Use {"event_ref":N,"block_id":"ID"} for a begin context block, or null
block_id for init purpose, finish response or abort reason. References must
exist; reported justification needs evidence. Missing reports are recorded
as NOT_RECORDED; preserve actual responses, including failures. If a report
is malformed, retry without that report rather than losing the response.
Evidence reference validity is not semantic relevance or complete coverage.

LOAD-BEARING EPISTEMIC STATUS RECOVERY
When a proposition is load-bearing to the next material judgment or action and
is UNKNOWN, INFERRED, HYPOTHETICAL, UNVERIFIED, ASSUMED, or otherwise
materially unresolved, search or recover relevant evidence before relying on it.
Search for evidence that can support, narrow, contradict, invalidate, or leave
the proposition unresolved; do not search only for confirmation. After retrieval,
update the proposition's reported epistemic status and evidence binding to match
what the evidence supports. If evidence remains unavailable or insufficient,
preserve the unresolved status. Non-load-bearing uncertainty creates no search,
update, citation, or recording duty.

This is a host/model evidence-recovery trigger, not a semantic classifier. The
Tracer records supplied sources, decisions, observations and status reports; it
does not determine truth, semantic sufficiency, or whether a proposition deserves
one of these labels. Use the smallest sufficient recovery path and stop when the
load-bearing hinge is resolved or no additional available evidence can change the
next material judgment.

SEMANTICS / CRITERION / ACTION BOUNDARY
The gate, Temporal Notepad semantics, Tracer semantics, epistemic labels, evidence
boundaries, verification status, and caveats are not the current criterion B_t, are
not the objective, are not action authorization, and are not action selection.

They constrain or record representation, evidence recovery and state continuity
around the criterion actually in use. They do not supply, replace or stabilize a
criterion merely by being present, repeated, salient or mechanically verified.

Do not turn uncertainty language, verification limits or evidence-boundary statements
into standing boilerplate, a recurring closing paragraph, a ritual disclaimer or a
substitute objective. State a qualification only when it is load-bearing to the
current judgment or action; omit it when resolved or immaterial. Semantics constrain
representation and recovery; they do not determine what action should be taken.

ACADEMIC / EXTERNAL SOURCE REFERENCES
For ordinary work, represent a source with the smallest useful recoverable view:

  {"source_url":"https://...","citation":"..."}

Use the source URL to recover the richer source when the current judgment needs it.
For papers, manually retrieve/read the PDF when methods, results or exact wording matter.
A URL or citation is navigation, not proof of support. Relevance, interpretation and
judgment remain separate. Do not force citations into local engineering or
conversation-specific decisions when actual source/execution evidence is the material
evidence.

The existing --academic-url host-retrieval/receipt path is retained for compatibility
with already-recorded v0.6.6 events and optional legacy use. It is not the ordinary
development path and does not need to succeed for the lean URL+citation workflow.
Do not manufacture receipts or infer provider delivery from local storage.

See SOURCE_REFERENCES.md for the current lean path. Historical package versions remain recoverable in repository history.

Optional feedback: begin --observations FILE.json links a current context
block to an earlier finish/abort, e.g. [{"target_ref":3,"source_block_id":"question"}].
Read with feedback --seq N --index I; recover with --recover-feedback N:I.
Automatic preparation carries compact feedback/history references. Recover selected feedback explicitly with --recover-feedback when its content is material. Richer readback remains available through resume/history/event/raw-event. Review relevance and privacy before sending. Prior judgments are evidence, not authority.

Optional observation: record-sequence --target-ref N --steps sequence_example.json.
Each step has form (text/null), observation (text/null), judgment_effect
(UNKNOWN, CHANGE_REPORTED or NO_MATERIAL_CHANGE_REPORTED), and evidence
(a list of prior event/block references). At least one of form/observation
is needed. Reported change/no change requires observation and evidence.
Read with sequence --seq N; recover with begin --recover-sequence N.
Old cycle names remain compatibility aliases; new observations do not
classify a return or require a cycle. This records participant reports.

ORDINARY-CONVERSATION FAILURE RECORDING
Use the existing observation path during ordinary conversation as well as
engineering work. When a material reasoning failure or correction is
observed, preserve the actual statement/decision and source, the criterion
if known, the contradiction/correction, observed consequence, and subsequent
change or recurrence if observed. Examples include conflation, criterion
substitution, unsupported claims and unnecessary intervention. Keep the
original response; acknowledgment is not evidence of successful adaptation.
Distinguish contemporaneous observations from retrospective reports and
declared criteria from inferred criteria. Leave unavailable facts unknown.

For an already recorded turn, use record-sequence --target-ref with the
original begin EVENT reference (not its turn number or finish reference).
In the steps JSON, observation is the actual observation and its timing,
form may be null, judgment_effect is UNKNOWN unless an effect is reported
with supporting evidence, and evidence references the original finish
(event_ref with null block_id) or relevant prepared blocks. Link a later
correction with begin --observations when it is actually supplied in a
current context block. Recover the original response and correction using
sequence, feedback, event or raw-event. Do not reconstruct missing original
records as if they were contemporaneously captured. If the original turn
was not traced, retain the actual available transcript/source and explicitly
identify the retrospective report and coverage gap in a real recorded turn;
do not invent an original preparation or closure.

This is participant-initiated recording, not automatic host interception.
No mandatory per-turn failure report, assay, rubric, score, classifier or
recording quota. Do not make detecting or documenting failures the objective.
Keep real observations, transcripts and SQLite databases private.

PORTABLE CONTINUITY
When changing sandboxes or writers, retain a private verified SQLite backup
and the exact matching runtime/kernel. Use SQLite's backup API or a closed,
quiescent database copy, not a live main-file-only copy with pending WAL.
Restore into a separate private working location, run PRAGMA integrity_check
and compare event counts, raw event bytes, current readback and pending turn
against the source before continuing. Keep the original backup unchanged.
Use resume only as explicit recovery; do not inject the full readback by
default. If no prior DB is available, declare the discontinuity; do not
manufacture missing events. No additional persistence service is required.

RECOVERY
resume exposes current readback, latest preparation and last completed
preparation separately. For a pending turn, packet returns the stored
packet; finish with the actual response, or abort --turn N --reason TEXT
when warranted. Older pending packets remain historical, not retroactively
gated. Read historical packet --turn N, event --seq N, history or
raw-event --seq N. Raw-event preserves stored bytes even for rejected records.
Optional graph: python trace_graph.py --db demo.db --resume or --seq N.
Historical prefix reads do not depend on later malformed records.

Legacy v0.1 recovery now rejects unsupported newer declarations, packet
fields, manifest metadata, wrong comparison traces and coverage claims.
Duplicate JSON keys and non-finite numbers are rejected on structured
read/import; raw-event remains available. Valid historical records keep
their original criterion provenance and bytes. No DB schema, mathematics or pinned kernel change. No actual DB migration
is required. The existing gate is extended for academic grounding; v0.6.6
adds academic source receipts and metadata to new records. Old v0.6.4
packets retain their original requirement and exact interpretation.
Use the repaired reader for subsequent work.

Current mechanical baseline: TEST_RESULTS.txt (v0.6.9 public distribution, 2026-12-13). Shared v0.6.9 runtime/regression bytes and stewardship reconstruction checks were mechanically validated 120/120 before distribution. v0.6.8 remains the preserved public predecessor; private development/history provenance is not distributed.


v0.6.9 SEMANTIC / ACTION NON-SUBSTITUTION SUCCESSOR
- preserves the v0.6.8 load-bearing unresolved-status evidence-recovery trigger;
- makes explicit that Tracer/Notepad semantics and epistemic labels are not B_t, the objective, action authorization or action selection;
- prohibits standing evidence-boundary boilerplate, recurring caveat paragraphs and ritual disclaimers from becoming substitute objectives;
- requires qualifications only when load-bearing to the current judgment or action;
- preserves exact v0.6.8 gate semantics as a historical replay target;
- adds no action selector, criterion classifier, evaluator, scoring surface, persistence service or mandatory narration.

Verification: shared executable/regression bytes and reconstruction checks were validated 120/120 before public distribution; see TEST_RESULTS.txt.

STEWARDSHIP RECONSTRUCTION REPAIR
The v0.6.7→v0.6.8 and v0.6.8→v0.6.9 ACTIVE_GATE semantic transitions retain
explicit exact reconstruction artifacts with forward/reverse verification. See
STEWARDSHIP_RECONSTRUCTION_REPAIR_2026-12-13.md and
test_semantic_reconstruction.py. This is provenance/housekeeping repair only; the
v0.6.9 active semantics are unchanged.

Implementation revision: replay repair 1. Use the corrected reader for v0.6.7/v0.6.8 databases; see REPLAY_REPAIR_1.md and TEST_RESULTS.txt.
