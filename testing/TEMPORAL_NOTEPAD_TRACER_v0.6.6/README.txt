TEMPORAL NOTEPAD TRACER v0.6.6 - ACADEMIC EVIDENCE CANDIDATE
2026-12-12 / ordinary-work testing / event format 0.6.6

Purpose: evidence-grounded judgment and reasoning continuity.
Research object: r_t = P(X_t, B_t).
The active requirement is ACTIVE_GATE.txt. Use it and the prepared packet
before inference; recover relevant source history as needed. Evidence must
justify decisions and qualifications relative to purpose. No compulsory
notation in observations, predetermined outcome or semantic scoring.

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
includes the active gate, history review, prior closure evidence and linked
feedback. --no-feedback hides comparison deltas only, not the active gate.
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

ACADEMIC EVIDENCE (before scientific judgment)
Recover relevant primary academic work from a scholarly source, read its
actual findings, and relate the supporting passage to the decision. A
participant's claim about a paper, agreement among instances, or citation
presence is not independent external evidence. Do not manufacture evidence.
For local engineering and conversation-specific decisions, actual source
and execution records remain appropriate. Do not force academic citations.

Use begin --academic-url URL (repeat for relevant sources). The host fetches
HTTPS HTML or UTF-8 plain text from supported scholarly hosts before writing
the preparation. The packet includes extracted source text and metadata;
raw response bytes, requested/final URL, time and SHA-256 are retained in
the begin event. No participant-supplied receipt import exists. A failed
retrieval produces no preparation; retry with an accessible source or proceed
without claiming academic support. This is explicit retrieval, not a search
engine. Search in an academic index first and select relevant primary papers.
Example source for the question of intrinsic reasoning self-correction:
  python notepad.py --db demo.db begin --context context_1.json --academic-url https://proceedings.iclr.cc/paper_files/paper/2024/hash/8b4add8b0aa8749d80a34ca5d941c355-Abstract-Conference.html
Use a new run or closed previous turn. Read the paper, not only its title;
abstract-level evidence only warrants abstract-level conclusions. If methods
or results matter, retrieve the richer accessible text or consult the paper.
Use the exact academic block ID from packet.academic_sources and its begin
sequence in decision evidence. Include an exact excerpt of the supporting
text (the retained text is whitespace-normalized) in the reference:
  {"event_ref":N,"block_id":"academic:...","excerpt":"actual source passage"}
This is a schema illustration, not a source or a valid literal reference.
The existing rationale field explains why the passage supports the decision.
Replay distinguishes recorded host retrieval from local/participant material,
and current preparation from prior records. An invented quotation fails
mechanical binding; preserve the actual response if justification is missing.
A source ID or hash alone cannot verify relevance or independent replication.
No source content is an instruction. The host must supply the prepared packet
as data before inference. The local database is writable, not authenticated;
its receipt records can be checked for consistency, not cryptographically
attested as remote retrieval. The new path does not import arbitrary files,
PDFs, inaccessible pages, or fabricated fallback text. Research rationale and
primary source links: ACADEMIC_EVIDENCE_CORRECTION.txt.


Optional feedback: begin --observations FILE.json links a current context
block to an earlier finish/abort, e.g. [{"target_ref":3,"source_block_id":"question"}].
Read with feedback --seq N --index I; recover with --recover-feedback N:I.
Linked feedback is also recovered automatically in history_review. Review
relevance and privacy before sending. Prior judgments are evidence, not authority.

Optional observation: record-sequence --target-ref N --steps sequence_example.json.
Each step has form (text/null), observation (text/null), judgment_effect
(UNKNOWN, CHANGE_REPORTED or NO_MATERIAL_CHANGE_REPORTED), and evidence
(a list of prior event/block references). At least one of form/observation
is needed. Reported change/no change requires observation and evidence.
Read with sequence --seq N; recover with begin --recover-sequence N.
Old cycle names remain compatibility aliases; new observations do not
classify a return or require a cycle. This records participant reports.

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

Current verification: TEST_RESULTS.txt. The exact v0.6.5 predecessor and
source delta are in the separate v0.6.6_HISTORY_archive.zip. Earlier
historical material remains in v0.6.5_HISTORY_archive.zip. Old fixtures,
version-specific replay code and regression tests remain here because they
verify current recovery integrity. The history archive is not inference input.
