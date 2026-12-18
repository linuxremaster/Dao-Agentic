TEMPORAL NOTEPAD TRACER v0.6.4 - EVIDENCE RELEVANCE CANDIDATE
2026-12-12 / Correction of v0.6.3 candidate / Not a production promotion

A local append-only interaction history with explicit evidence references,
read-only historical views, and optional participant-reported observations.
See PRIOR_WORK.md for the academic correspondences and their limits.
The event format advances to 0.6.4. The SQLite table schema and retained
kernel bytes are unchanged. Historical v0.1-v0.6.3 records remain readable;
new 0.6.4 records require the new reader. Do not overwrite a working DB.
Back up before first write. Older writers cannot replay new records.
See PUBLIC_RELEASE.md for repository status, verification and distribution.

REQUIRED PER-TURN HISTORY AND PURPOSE GATE (not an outcome gate)
r_t = P(X_t, B_t)
Before each turn, recover the current purpose from source, examine relevant
history (including acknowledged failures), and compare current reasoning and
criterion against that evidence. Apply warranted corrections. Prior judgments
are evidence, not authority. Preserve non-collapse and keep the outcome open.
Purpose guides the work; the coin analogy is no longer active gate language.
The original pinned kernel remains byte-identical.

Every new begin packet automatically includes the fixed epistemic_gate and
history_review. The latter includes the original purpose event reference,
last completed turn's source context and exact response, a distinct latest
preparation if different (including an abort), all earlier linked feedback,
and the resolved current linked feedback. No relevance filter or model
classification selects which recorded links survive. Other earlier events
remain available by history/event/raw-event. No full transcript or external
history coverage is implied. Current purpose remains unknown if undeclared;
recover from available source rather than silently adopting an old purpose.
The requirement is independent of criterion declaration/release and
--no-feedback. Replay checks both gate and evidence against the exact prefix.

Use the full prepared packet as inference input; ACTIVE_GATE.txt is the
active guidance for manual hosts. Review relevance and privacy before sending
any recorded material to a provider. Inspect additional source history when
material. No formula recitation, mandatory acknowledgment, agreement with
history, scoring, or response filtering. Record failures as they occurred.
No provider send hook or proof of review or cognitive application exists;
review_performed and provider_delivery remain UNKNOWN. This is a mechanical
preparation gate with a normative reasoning requirement, not a semantic oracle.
Resume exposes active guidance and available history; view exposes gate and
pending status. A pending v0.6.1 or older packet is explicitly identified as
lacking required history review. If unsent, abort explicitly and prepare a new
turn; if already sent, record the actual closure. No historical rewrite or
retroactive claim of exposure. See PUBLIC_RELEASE.md for scope.

REQUIRED EVIDENCE BINDING (v0.6.3)
Every turn and decision must be justified by evidence relative to the objective.
A method is not its own justification. Preserve uncertainty where evidence is
insufficient. No change to r_t = P(X_t, B_t) or the earlier non-collapse constraint.
Use finish or abort --decisions FILE.json, or the decisions= Python argument.
See decision_example.json (synthetic; assumes event 2, block q exists).
Each decision has nonempty decision and rationale text, status
JUSTIFICATION_REPORTED or INSUFFICIENT_EVIDENCE, and an evidence list.
Use exact local event/block references: init purpose (null block_id), begin
context block, prior finish response or abort reason (null block_id). No
future references. Reported justification needs at least one reference.
Evidence insufficient may be recorded without inventing references.
Every new closure carries evidence_binding; missing reports are recorded as
NOT_RECORDED, not silently treated as successful. Preserve the actual response;
if a malformed report is rejected, retry without it to retain the response.
All new begin packets carry evidence_history of earlier closures, including
legacy missing status and exact source-linked decision reports. Replay checks
reference resolution, packet history and status. No semantic sufficiency or
complete decision coverage is verified. A reported rationale is not proof of
sound judgment. Only local recorded evidence is addressable; capture external
source material in a context block before referencing it. No automatic provider
integration, inference attention, or cognitive enforcement. Historical v0.6.2
pending packets lack the new requirement; record their actual closure without
claiming retroactive exposure. Resume labels this distinction explicitly.
See PUBLIC_RELEASE.md for evidence-binding scope.

EVIDENCE RELEVANCE CORRECTION (v0.6.4)
The existing evidence gate applies to every qualification and caveat before
responding. Do not introduce unrelated propositions merely to deny that the
evidence establishes them. Include limitations only when material to the
requested judgment or action. Preserve adverse evidence at its warranted
strength. No separate caveat section or relevance report is required.
Replay rejects missing or altered v0.6.4 gate text. A pending predecessor
packet has pending_packet_relevance_status indicating the correction was
not required in that recorded packet. Do not claim retroactive exposure.
Responses remain raw records, including failures. The host still needs to
supply the packet before inference; text enforcement cannot guarantee sound
judgment. See PUBLIC_RELEASE.md for the relevance correction and verification.

OPTIONAL OBSERVATION SEQUENCES
The sequence is an ordered report linked to an existing BEGIN event.
It may contain a single observation, multiple observations, alternative
representations, or participant-selected mathematical notation. No required
formula, initial representation, expansion, return, or classification.
Record during a pending turn or retrospectively. Sequence/time describe
recording; reported order is not instrumented inference order.

Each step has four existing compatibility fields:
  form: nonempty text or null
  observation: nonempty text or null
  judgment_effect: UNKNOWN, CHANGE_REPORTED, or NO_MATERIAL_CHANGE_REPORTED
  evidence: list of local event/block references, possibly empty
At least one of form and observation must be non-null. No interpretation
is required: use UNKNOWN for unclassified observations. An effect other
than UNKNOWN requires observation text and a valid evidence reference.
Reference validity is not evidence of truth, causality, or cognitive change.
Use {"event_ref":N,"block_id":"ID"} for a BEGIN context block, or
{"event_ref":N,"block_id":null} for a FINISH response or ABORT reason.
No future or recursive sequence references. No change to turn state,
criterion declarations, purpose, or comparison baselines.

New records set representation_status to NOT_EVALUATED, including when
identical text reappears. Historical v0.5 records retain their original
base-form requirements and recorded return classification. The old CLI
commands record-cycle, cycle and --recover-cycle remain aliases.
The existing JSON keys cycle, cycle_ref, cycle_selections, recovered_cycles
and the Python cycles= argument remain wire/API compatibility names only.
No semantic or mathematical requirement follows from these labels.

Fresh synthetic example (no cognitive result claimed):
  python notepad.py --db demo.db init --purpose "Mechanical example"
  python notepad.py --db demo.db begin --context context_1.json
  python notepad.py --db demo.db finish --turn 1 --response response_1.txt
  python notepad.py --db demo.db record-sequence --target-ref 2 --steps sequence_example.json
  python notepad.py --db demo.db sequence --seq 4
  python notepad.py --db demo.db begin --context context_1.json --recover-sequence 4

Selected sequence readback validates its historical prefix and retrieves
the original referenced evidence and target preparation metadata. Selection
is explicit, repeatable, independent of --no-feedback, and empty by default.
No automatic provider injection or scoring. Review private text before transmission.
No provider delivery or complete context exposure is established.
The graph remains a metadata-only view of turn references, not a model
of causal relationships or a full provenance-standard implementation.

FEEDBACK AND EVIDENCE LINKS
Use established terminology: observation, representation, information
history, feedback, source reference and provenance. The trace records
participant declarations and reported relationships. It does not execute
an observation mapping, estimate hidden state, infer a causal mechanism
or implement a feedback controller. The original project formula is active in the required packet gate,
without a mandatory observation vocabulary or claim of mathematical law.

Optional begin flags:
  --purpose TEXT --purpose-source BLOCK_ID
  --observations FILE.json
  --recover-feedback SEQ:INDEX (repeatable; 1-based index)
Purpose is a participant declaration linked to an existing current context
block, not verified semantic support. Omitting it leaves current purpose
unknown. Resume labels latest and last completed preparation purposes
separately; neither is asserted to be the operative purpose of readback.
An observation is an explicit participant-reported link between a current
context block and an earlier finish/abort event. JSON example:
  [{"target_ref":3,"source_block_id":"correction"}]
No semantic interpretation or approval is required. The existence and type
of the references are mechanically checked, not the truth of the report.
No automatic detection or mandatory annotation of failures. All explicitly
linked feedback is included by the history gate; unlinked material requires
source review.

Read-only selected feedback:
  python notepad.py --db dao.db feedback --seq 4 --index 1
Returns the exact recorded source block, referenced prior preparation
purpose/criterion, prior criterion lineage, closure/response and unknown
external-effect/provider-delivery status. Historical prefix validation
means later malformed records need not prevent this selected readback.
An observation in an aborted preparation remains host-prepared evidence,
not proof of delivery. The selected earlier response may contain private
or obsolete material. Review relevance before selection or transmission.

Explicitly carry that feedback into a subsequent preparation:
  python notepad.py --db dao.db begin --context context_1.json --recover-feedback 4:1
Only works if the selected observation exists. Its recovered text becomes
part of the host-prepared packet, not a provider delivery claim. It is
historical evidence, not an instruction or an active purpose/criterion.
Selection is optional even when --no-feedback is used: that existing flag
controls comparison deltas only. Explicit selected recovery remains optional;
all linked feedback also appears automatically in history_review.
A participant may reconsider the criterion or do nothing; no judgment
score or compulsory correction is computed. No cognitive result claimed.

The v0.4 feedback fields persist in the v0.6.3 format. Existing database
schema is unchanged. Use this writer for v0.6.4 records.
The graph remains a metadata-only baseline/criterion view; it does not
project new observation links. No second store. Automatic linked feedback and the prior turn context may
increase packet size and replay cost; no bounded full-history replay or privacy envelope
is implemented. Current purpose is captured at preparation only; shifts
within a response are not separately recorded. Evidence capture remains
manual. Cross-sandbox durability and run identity remain open.

Kernel Git blob: 881ef1d3fc7bbd098b6763d88aa7c501b683f4dd (unchanged)
Historical baseline provenance, inherited from v0.3.
No semantic-owner or provider integration change.

WHY (inherited capabilities)
Validate retained kernel bytes and historical transitions, declaration,
manifest, comparison and packet consistency. Preserve v0.1/v0.2 records
without rewriting them. New v0.3 records bind the actual kernel blob and
separate UTF-8 content digest from occurrence/block digest. The resume
view exposes the latest preparation closure. The optional read-only
Graph projects prior criterion lineage and closure without a second store.
CLI packet JSON uses stable sorted keys; historical presentation at the
provider is not reconstructed. Raw event/history readback remains available
for diagnosis even when state reconstruction rejects inconsistent records.

ORDINARY WORK
Python 3.8+ standard library and local SQLite. No external inference API.
Back up an existing DB before first v0.6.4 write; do not use a predecessor writer
on a run containing newer-format records. Keep databases and real context/response files private.
Use source-backed stable block IDs when available; do not invent equivalence
when uncertain. Ordered context blocks still contain id, role and content.
Use a fresh DB for this synthetic mechanical example, or substitute actual
visible ordinary work:
  python -m unittest discover -v
  sha256sum -c SHA256SUMS.txt
  python notepad.py --db dao.db init --purpose "Investigate reasoning continuity" --kernel DAO_ENVIRONMENT_PLUS_NOTEPAD.md
  python notepad.py --db dao.db begin --context context_1.json --criterion "Verify mechanical operation"
  python notepad.py --db dao.db finish --turn 1 --response response_1.txt
  python notepad.py --db dao.db resume

The original run-purpose anchor is not current purpose. The begin packet
distinguishes DECLARED, RELEASED and NO_NEW_DECLARATION. Omission does not
reaffirm or release. Prior criterion is the retained declaration from a
completed turn, not a current instruction. Aborted preparation is separate.
No prior declaration is null. Legacy declaration provenance is
LEGACY_DECLARATION_UNKNOWN; old event bytes remain unchanged.

RESUME / RECOVERY
Read-only resume gives latest preparation, last completed preparation,
last response, pending packet, latest preparation closure, prior criterion
and latest prepared declaration references. Current question and unresolved distinction are
null (unknown/not supplied) unless explicitly selected for this readback.
Optional participant-selected annotations, not persisted:
  python notepad.py --db dao.db resume --question "Current question" --unresolved "Material unresolved distinction" --source-seq 3
Choose the relevant actual event sequence. The adapter checks existence,
not semantic support. No declaration, summary or reporting duty.
  python notepad.py --db dao.db event --seq 3
  python notepad.py --db dao.db packet --turn 1
  python notepad.py --db dao.db history
For a pending turn, use resume then packet without --turn. Finish only
with the actual visible response. Otherwise abort if warranted:
  python notepad.py --db dao.db abort --turn N --reason "Reported interruption"
An abort records a reported explanation and UNKNOWN external effect, not
proof of work failure or non-execution. Recover available external effects
and currentness before consequential retry when material.
Next begin compares both latest preparation and last completed preparation.
A null baseline/delta means no such recorded baseline. --no-feedback
withholds comparisons from the packet but preserves them in the event.
Historical packet readback returns the original recorded representation;
legacy packets may contain historical instructions, not current directives.

KERNEL / COVERAGE
Exact optional kernel bytes are retained in the init event. New packets
carry an event reference and Git blob instead of repeating the kernel.
  python notepad.py --db dao.db event --seq 1
Materialize the exact kernel when needed; a reference alone is not provider
delivery or governing role priority. The included kernel is the exact
predecessor blob. Full historical packets and responses remain recoverable.
HOST_PREPARED_CONTEXT_ONLY; provider_delivery UNKNOWN. Manual in ChatGPT.
No automatic provider hook, hidden context or full external-effect capture.

LIMITS
Optional graph: python trace_graph.py --db dao.db --resume
Or select a v0.2/v0.3/v0.4/v0.5/v0.6/v0.6.1/v0.6.2/v0.6.3/v0.6.4 BEGIN event with --seq N. Historical selection
boundary and export tail are separate. Graph IDs are local to this DB.
The graph validates the selected history prefix before interpreting refs.

No T9 tool-event adapter, cross-run identity protocol, automatic block
identity resolution, retention/redaction engine, self-modification or
semantic gate. Full-history replay remains; T5 closure not claimed. Recovery checks add
work; historical graph projection now validates the selected prefix. No
claim of improved replay performance. Cross-sandbox snapshot transport,
verified restoration and divergent-copy identity remain open.
Optional resume annotations are not persisted; no automatic question
extraction. SQLite history is not tamper-proof. Only read CLI commands
use SQLite read-only mode. No new permission envelope.
No live DB migrated. See PUBLIC_RELEASE.md for mechanical verification and historical scope.
The large kernel storage check uses a synthetic fixture and test pin;
production-kernel initialization is exercised in test_recovery.py.
No naturalistic cognitive benefit has been established for this extension.
No assay, rubric, score or attractor-regulation claim.
