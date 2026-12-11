DAO TEMPORAL NOTEPAD + TRACER v0.5
2026-12-11 / Public experimental distribution

This distribution contains the reconciled Tracer source, synthetic fixtures,
and local mechanical tests. The event format is 0.5. The bundled kernel
matches the existing public owner-source artifact byte for byte; it does not
create a new governing policy. See PUBLIC_RELEASE.md for scope and checks.

Do not overwrite a working DB for testing. Start with a synthetic DB
or a verified private copy. Historical packet and raw-event are read-only:
  python notepad.py --db cycle_demo.db packet --turn 1
  python notepad.py --db cycle_demo.db raw-event --seq 2
A readable historical packet does not vouch for the rest of the database.
Raw-event exposes the exact recorded body, which may contain private text.

READING THE TRACE

- Context-block comparisons cover context blocks only. "No change" there
  does not mean the whole prepared packet is unchanged: purpose, criterion,
  or recovered evidence may differ. Read the two packets if that matters.
  A prepared packet is not proof of what the model received.
- RETURN_RECORDED means the notation returned to its base form. If the
  question matters, recover its original wording and source from the cycle
  references, where recorded. The same question can have a different
  answer after new evidence arrives.
- An execution claim is not an execution record. Distinguish observed
  success, observed failure, confirmed non-execution, and a claimed run
  without a recoverable record. A missing receipt alone proves none of them.

Use these distinctions when they matter. No extra logging or reporting
is required.

OPTIONAL VARIABLE-RESOLUTION CYCLE LOGGING
Base: r_t = P(X_t, B_t)
Example expansion: r_t = P(X_t, C(X_t, G_t))
Other expressions may describe feedback, purpose, or projection changes.
Return to base when useful. No executable algebra, fixed variant inventory,
mandatory cycle, automatic expansion, judgment controller or inferred
correction. Form text is recorded literally; equivalence is not verified.

A cycle is an append-only event in the same SQLite history, linked to an
existing BEGIN event. Record it during a pending turn or retrospectively.
Its sequence/time describe recording, not the time of internal reasoning.
Steps record participant-reported order, not instrumented inference steps.
The first form is the exact base string above; intermediate expansions
may use any nonempty text. A final base form records return; otherwise
NO_RETURN_RECORDED describes an incomplete record, not a failed judgment.
Separate cycles are separate records. No turn advance, purpose update,
criterion declaration, or change to the comparison baselines occurs.

Each step contains form, observation (text or null), judgment_effect
(UNKNOWN, CHANGE_REPORTED, or NO_MATERIAL_CHANGE_REPORTED), and evidence
(a list of references, possibly empty). A reported effect other than
UNKNOWN requires observation text and at least one existing source ref;
this verifies record binding only, not whether the source warrants the
reported effect. References use {"event_ref":N,"block_id":"ID"} for a
BEGIN context block, or {"event_ref":N,"block_id":null} for a FINISH
response or reported ABORT reason. No future or recursive cycle references.
No distinction between correction and deterioration is inferred.

Fresh synthetic example (no cognitive result claimed):
  python notepad.py --db cycle_demo.db init --purpose "Mechanical example"
  python notepad.py --db cycle_demo.db begin --context context_1.json
  python notepad.py --db cycle_demo.db finish --turn 1 --response response_1.txt
  python notepad.py --db cycle_demo.db record-cycle --target-ref 2 --steps cycle_example.json
  python notepad.py --db cycle_demo.db cycle --seq 4
  python notepad.py --db cycle_demo.db begin --context context_1.json --recover-cycle 4

Selected cycle readback validates only its historical prefix and recovers
exact referenced evidence, target criterion/purpose and closure known at
recording. It never updates historical observations using later events.
--recover-cycle is repeatable and explicitly selects historical material
for a new packet; omission gives an empty list. It is independent of
--no-feedback, as is the v0.4 feedback selection. Review private material
before transmission. No provider delivery is established. No cycle log
is automatically selected or scored. The existing graph stays a narrow
metadata-only turn projection; cycles are accessible via history/event/
cycle commands, not added to the graph.

The new format is v0.5; v0.4 packets retain their original shape. A new
writer can append to older histories; older writers cannot read v0.5
records. Back up before upgrading. Full replay and local references remain
limitations. There is no cross-sandbox migration or hidden-state access.
The cycle feature captures reported evidence only; no autonomous cognitive
self-correction or benefit is established. TEST_RESULTS.txt preserves
the fresh run against this public distribution.

FEEDBACK EXTENSION
Conceptual decomposition (not executed mathematical functions):
  B_t = C(X_t, G_t)
  r_t = P(X_t, B_t)
  X_(t+1) = U(X_t, E_t)
G_t is operative purpose; E_t is observable consequence evidence. Neither
C, P nor U is implemented as a judgment controller. The trace records
participant declarations and explicitly reported relationships; no
inference of internal state, criterion correctness or purpose alignment.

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
No automatic detection, mandatory annotation, or selection of feedback.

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
controls comparison deltas only. No automatic carry-forward of feedback.
A participant may reconsider the criterion or do nothing; no judgment
score or compulsory correction is computed. No cognitive result claimed.

The v0.4 feedback fields persist in the v0.5 format. Existing database
schema is unchanged. Use this current writer for v0.5 databases.
The graph remains a metadata-only baseline/criterion view; it does not
project new observation links. No second store. Selected feedback may
increase packet size; no bounded full-history replay or privacy envelope
is implemented. Current purpose is captured at preparation only; shifts
within a response are not separately recorded. Evidence capture remains
manual. Cross-sandbox durability and run identity remain open.

Public design reference:
../../research/design/horizontal_longitudinal_evidence_scaffolding/HORIZONTAL_LONGITUDINAL_EVIDENCE_SCAFFOLDING_REQUIREMENTS_v0.5_PUBLIC.md
Kernel Git blob: 881ef1d3fc7bbd098b6763d88aa7c501b683f4dd (unchanged)
No semantic-owner or provider integration change.

WHY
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
Back up an existing DB before first v0.5 write; do not use a predecessor writer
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
Or select a v0.2/v0.3/v0.4/v0.5 BEGIN event with --seq N. Historical selection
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
No live DB migrated. See TEST_RESULTS.txt for this build’s mechanical checks.
The large kernel storage check uses a synthetic fixture and test pin;
production-kernel initialization is exercised in test_recovery.py.
No naturalistic cognitive benefit has been established for this extension.
No assay, rubric, score or attractor-regulation claim.
