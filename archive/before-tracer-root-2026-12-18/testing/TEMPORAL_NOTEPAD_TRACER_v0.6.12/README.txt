TEMPORAL NOTEPAD TRACER v0.6.12 - OPERATIONAL OBSERVATION BOUNDARY CANDIDATE
2026-12-14 / candidate branch / event format 0.6.12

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

ACTIVE EXPOSURE
See ACTIVE_GATE.txt for the consolidated gate. The mathematical foothold
is retained in the packet formula field. Use view for ordinary structural readback;
resume remains explicit rich recovery. Source and evidence references do not
establish semantic warrant. The gate is not a semantic owner or action selector.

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

See SOURCE_REFERENCES.md for the current lean path. Historical host-retrieval and
promotion evidence is indexed in HISTORY.md; retained exact history archives are under the sibling
TEMPORAL_NOTEPAD_TRACER_v0.6.7/history/.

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


RELEASE LINEAGE
The immediate v0.6.10 predecessor remains at ../TEMPORAL_NOTEPAD_TRACER_v0.6.10/.
See HISTORY.md and ACTION_RECORDING_CANDIDATE.md for the exact baseline and change.
See TEST_RESULTS.txt for mechanical verification status. This is the current experimental distribution;
behavioral equivalence remains unresolved. Preserve backups
and use a disposable copy for experimental continuation. The v0.6.10 reader cannot read
new v0.6.11 events. No silent rewrite or retroactive gate application.


ACTION RECORDING (additive; no gate or owner change)
A pending preparation can be associated with actual local process invocation
and result records in the same append-only event stream. Supply argv as a
JSON array of strings, e.g. ["python","-c","print(123)"].
  python notepad.py --db demo.db run-action --target-ref 2 --argv argv.json
  python notepad.py --db demo.db actions --target-ref 2
The start record is committed before execution; a separate result records
return code and exact stdout/stderr bytes as base64, or the launch exception.
An interrupted run may retain an unmatched start; no success is inferred.
The caller explicitly selects the command; this does not authorize actions.
For external connector operations not intercepted by this writer, use:
  python notepad.py --db demo.db import-action-start --target-ref 2 --name TOOL --arguments arguments.json
  python notepad.py --db demo.db import-action-result --start-ref N --status RETURNED --result result.json
Imports are PARTICIPANT_IMPORTED, not locally observed execution. Importing
after the original event does not establish its original timing. Action
records can be referenced in decision and sequence evidence with event_ref
and null block_id; use actions/history/event/raw-event for readback.
No action record proves criterion retention, external effect or exhaustive
coverage. Keep actual arguments/results private; avoid secrets. Existing
evidence, feedback, context and responses remain intact. Native ChatGPT
tool interception is not supplied. Exact predecessor v0.6.10 retained.

OPERATIONAL OBSERVATION BOUNDARY (v0.6.12 candidate)
The existing begin/finish/abort transaction executes the deterministic boundary
unconditionally, including no-action turns and --no-feedback. The begin packet
contains the preceding preparation's scoped recorded local execution observations.
Each closure stores the same projection for its own preparation and separates
optional exact structured claims (--operational-claims JSON list) into admitted
and not_established. Arbitrary prose, participant imports and old-format records
cannot populate the new observation list. No response text is censored or changed.
A process return (including nonzero return code) or wrapper exception is an
observation, not proof of success, general capability or external effects.
Facts bind exact start and result records through event refs and SHA-256; use
actions/event/raw-event for full recovery. The writer and local DB must be trusted;
this is not cryptographic attestation against a hostile writer or DB modification.
The existing gate and kernel are unchanged. No native ChatGPT interception,
provider receipt, cognitive effect or general capability is established.
v0.6.11 remains the immediate frozen predecessor; use a disposable DB copy.
The v0.6.11 release prose above is retained lineage, not a promotion of v0.6.12.
