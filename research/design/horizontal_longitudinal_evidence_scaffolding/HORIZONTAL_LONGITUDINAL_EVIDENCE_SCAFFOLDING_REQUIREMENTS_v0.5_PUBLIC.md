# HORIZONTAL / LONGITUDINAL EVIDENCE SCAFFOLDING
# Consolidated requirements v0.5 - public distribution

Date: 2026-12-08
Status: RECONCILED DESIGN REQUIREMENTS / REFERENCE CANDIDATE
Scope: reusable information scaffolding, with a separate Dao/Tracer
application profile in section 4.
Authority: design reference only; not a semantic owner. Adoption of a
relevant requirement does not authorize unrelated implementation, repository
mutation, semantic-state mutation or new governance.

## 1. Reusable purpose and scope

Preserve recoverable evidence, observations and source relationships across
accessible sources, participants, projects, conditions and time. Reduce
unnecessary transfer, reconstruction and reconciliation work.

Horizontal: recover relevant material across accessible streams and sources.
Longitudinal: recover observations, versions, interpretations, corrections,
actions and consequences through time without silently rewriting history.

The core requirements describe information functions, not a physical schema,
a policy owner, an evaluation regime or a prescribed technology stack.
Section 4 retains the Dao-specific purpose and constraints without exporting
them as mandatory constraints on unrelated projects.

## 2. Core reusable requirements retained from the joint audit

R01. Source preservation and recoverability
Preserve exact retained source bytes, or a resolvable version-specific
reference to them, independently of extracted records and views. A hash
without an accessible source is not recovery. Record source locators and
spans when available. Do not overwrite source history when an interpretation
changes. Authorized privacy deletion remains possible; do not claim
recovery of deleted or inaccessible payloads. Apply the deletion/redaction
scope and reference handling in R06 and R13 to retained copies and views.

R02. Distinct identities
Distinguish occurrence/event ID, exact content ID, logical referent ID,
version identity and independence/derivation relationships where applicable. Use SHA-256 for byte fixity
where applicable; content identity is not event identity, semantic
identity, actor authentication or independence. Preserve separate genuine
occurrences even when their bytes match. Reingesting the same occurrence
must not manufacture another event. Prefer source-native occurrence
identity or an unambiguous source-derived identity. When occurrence
equivalence is unresolved, retain that uncertainty; do not invent a
new independent event or silently merge distinct events. Retain uncertainty
about logical identity and independence where applicable.

R03. Version and provenance binding
Bind observations and relationships to the particular source versions
and relevant context actually available. Keep locators separate from
identity: paths, names and mutable branch heads may change. Reuse native immutable version references and existing record references
where available. A declared routing identifier is provenance, not
authenticated identity or authorization.
A local sequence is namespaced by its originating run or stream.
Bind each persistent record family to its format/schema version or equivalent
recoverable interpretation binding. Preserve the original interpretation
and permitted recovery path across migrations; distinguish migrated records
from original representations. A version label alone is not a decoder or
proof of compatible interpretation.

R04. Observable events and coverage
Represent actual available expressions/declarations, actions, immediate
results, verified consequences and artifact/provenance transitions as
distinguishable event families where relevant. An expression does not
establish its truth or a privileged internal state. Record observed time
and recording time separately when known; retain ordering within a stream.
Do not manufacture a total causal ordering across streams. Distinguish
unknown, absent, unavailable, not applicable and not captured when material.
Capture only accessible, permitted material; no universal recording duty.

R05. Typed, scoped relationships
Permit multiple relationships between the same objects, including opposing
support or constraints. Retain endpoints, type, source/span or observation
reference, scope and epistemic disposition where material. Distinguish
mechanically established references/order from source-reported or inferred
semantic relations. Temporal succession does not establish causation.
CONSEQUENCE_OF, CONTRADICTS and REFINES require appropriate support;
otherwise preserve them as attributed or provisional interpretations.
Make retained interpretation-bearing relationship occurrences individually
addressable, directly or through an enclosing event; bind their observation/
recording time or stream ordering where available. Corrections can then
reference the exact prior relationship occurrence under R06.
No mandatory semantic extraction or exhaustive graph maintenance.

R06. Append-oriented correction and lineage
Preserve retained historical records and corrections as separate events.
Identify the exact predecessor and affected scope for a correction or
supersession. Do not treat a later timestamp, parallel view, disagreement
or different criterion as implicit supersession. Preserve unresolved
concurrent alternatives rather than applying silent last-writer-wins.
Operational append-only semantics do not imply cryptographic tamper proofing.
Authorized deletion/redaction under R01/R13 is an exception to retention,
not a silent correction. Where permitted, retain only non-sensitive removal
or unavailability provenance and mark affected references/views accordingly.
A tombstone is optional and must not expose deleted material or imply recovery.

R07. Horizontal readback
Support selective readback across accessible streams, source versions,
conditions and time windows. Reappearance of an existing source or judgment
is distinct from a new independent observation. Preserve missing coverage
and relevant differences of circumstance. Horizontal readback does not
itself establish comparative merit or rank.

R08. Longitudinal readback
Support following a referent, occurrence, version, predecessor, correction,
criterion declaration and relevant result through retained history. Recover
original records rather than requiring a participant to reconstruct them
from memory. Preserve distinctions between preparation, attempted action,
completed response and verified consequence.

R09. Snapshot/delta semantics
Allow a named baseline and bounded deltas to represent additions, changes,
removals from a view, releases and explicit supersessions. State what the
baseline covers, including the available version/cursor/sequence boundary
of each included source or stream. Mark an unknown boundary UNKNOWN; do not
claim exact reconstruction or a complete snapshot when required basis or
payload is unavailable. No global clock or atomic cross-stream snapshot is
required. Unchanged material need not be copied. A delta belongs to
its declared baseline and scope. A view removal or criterion release is
not source deletion. Missing or mismatched baselines must not silently
produce an apparently complete view. Independent or parallel projections
need not be globally reconciled.

R10. Compact, recoverable views
Separate durable source/event history from disposable indexes and views.
Support compact readback, exact source recovery, and incremental index/view
maintenance or equivalent bounded access where justified. A stored view
must identify its coverage/basis; stale or incomplete views must remain
recognizable. Distinguish historical view-selection conditions from current
ones. Do not require full replay or historical injection on every readback.
A retrieval score or token limit does not establish semantic sufficiency.

R11. Low-friction capture and recovery
Automate available source identity, byte comparison, indexing and recovery
mechanics. Avoid recurring manual ID assignment, classification, summary
and relay work when the environment already exposes the required material.
Use source-derived occurrence/record IDs when a stable occurrence locator exists;
retain identity uncertainty where it does not. Hash changes alone do not
establish substantive drift. Missing capture must not block unrelated work.
The design direction is lower burden, not a numeric performance target.

R12. Callable operations and interoperability
Provide callable mechanical operations with inspectable results and errors.
Operations should be deterministic where their semantics permit. Where
source selection, search or ranking is nondeterministic, disclose that
limitation and retain the available source version, query/cursor basis and
actual returned result references as needed for recovery. Do not claim
repeatable selection from an inspectable interface alone. Reuse existing source owners and storage/retrieval facilities where
they suffice. Mechanically determined readback may be automatic, including
resolving a known source pointer, retrieving a specified predecessor or
pending record, and reconstructing a requested version. Search execution
and index maintenance may be automated. Mechanical readback does not
establish semantic relevance, materiality, sufficiency or action authority.
The information layer does not assume ownership of those judgments.

R13. Privacy and integrity
A shared index does not grant source access or permission to disclose it.
Preserve recoverability only within authorized retention and access
conditions. Protect private payloads and derived records, including metadata,
relations, hashes and snippets when sensitive. Prior access does not establish
current disclosure authorization: enforce applicable access at readback,
including derived views and indexes. Expose unavailable/coverage states or
references only when their disclosure is authorized and non-sensitive.
Propagate authorized deletion/redaction to affected payload-bearing derived
records, indexes, caches, snapshots, deltas and other retained copies within
the applicable deletion scope; invalidate or rebuild affected views. Account
for unavailable or externally controlled copies and retention constraints;
do not claim complete removal where it is unverified. Retain only permitted
non-sensitive lineage; do not reconstruct deleted payload from a derivative.
Preserve
mechanically verified source/version bindings and bounded deltas for
published successors under applicable stewardship; do not silently mutate
an original release. No particular paid or local technology is intrinsic
to this information geometry.

## 3. Logical data geometry (not a mandated physical schema)

Persistent record families retain their interpretation binding under R03.

    SOURCE_OBJECT
      exact content ID, version-specific locator, recoverable bytes/ref
      optional logical referent and version-family relationship

    OCCURRENCE / EVENT
      stable namespaced ID, event family, origin/stream and time if known
      source/payload refs, context/environment refs, coverage
      optional criterion declaration, predecessor and correction refs

    RELATION
      addressable occurrence or enclosing event, endpoints, type, provenance
      available time/order, optional scope/disposition

    DERIVED VIEW / SNAPSHOT / DELTA
      selection criterion (where declared), per-source basis/cursor, coverage
      selected pointers and changes; recovery pointers

These are logical distinctions, not a requirement for four tables, a graph
database, an always-current graph, a new event store or a mandatory field
inventory. Use an existing record plus references when sufficient. Native
source IDs and provenance may carry several of these functions.

Illustrative relationships: REFERENCES, FOLLOWS (within known ordering),
VERSION_OF, OCCURRENCE_OF, OBSERVED_UNDER, SUPERSEDES (explicit and scoped).
SUPPORTS, CONTRADICTS, REFINES and CONSEQUENCE_OF are interpretation-bearing
when not mechanically established; preserve their evidence and attribution.
Do not import the old scientific edge labels as generic event types.

## 4. Dao application profile and Tracer-specific requirements

### 4.1. Dao purpose and application constraints

Support human and LLM self-determination, better judgment and reasoning
continuity through recoverable environmental evidence. Self-determination
here means participant-directed judgment, reasoning and tool use within
actual available capabilities and permissions; it does not assert human-
equivalent cognition, phenomenology, or unrestricted autonomy. Reduce the
human burden of transferring, reconstructing and reconciling context.

    r_t = P(X_t, B_t)

X_t is the accessible source state under consideration; B_t is the current
criterion; r_t is the criterion-conditioned working view. r_t need not equal
X_t. Projection/readback does not itself mutate X_t. If r_t is insufficient
or misbound, refine toward the intended richer source under the same B_t
where warranted and available; this is not an automatic retrieval duty.
A stored record
of a previous criterion or projection is not an instruction to reuse it.
The same boundary applies to retained suggestions, failure interpretations,
prior responses, generated utilities, instructions and cached views.
Persistence, retrieval and repeated exposure do not establish truth,
currentness, relevance, semantic priority, authorization or permission
to execute. Treat retained artifacts as provenance-bearing inputs; apply
current source, access and operation requirements where relevant.
Label the retained criterion as prior; release need not establish a
successor. The scaffolding does not implement P as a judgment oracle.
Sufficiency remains judgment-side, not a fixed token limit or score.

No participant has inherent epistemic primacy by virtue of a role or stored
label. Ordinary work is the observation surface. Judgment and semantic
selection of purpose, criterion, search need, materiality and action remain
participant-directed. Mechanically determined readback, capture of accessible
permitted records, indexing and execution of a participant-selected search
or authorized deterministic operation may be automated. This does not
require a fresh manual instruction for every mechanically implied step.
Participant-directed tooling may remain outside the native interaction
surface; the scaffold need not invoke or orchestrate the participant.
Participant-selected mechanical operations may be composed into bounded
programs, preserving applicable operation-level authorization and
inspectable material results/errors. A callable interface does not
make an underlying provider operation deterministic.

No reasoning controller, scheduler directing judgment, mandatory retrieval
loop, global evidence authority, duplicate semantic-state owner, comparative
participant score, behavioral assay or rubric. Preserve the Environment and
Temporal Notepad ownership boundaries. This application profile is grounded
in the inspected owners below, not a replacement for them. Resolve applicable
current owner sources when their semantics are material; a historical binding
does not establish currentness or silently import superseded semantics.
Reuse Git commit/path/blob references,
Drive file/version references, SQLite/FTS5, Tracer and passive telemetry where
sufficient. No external inference API, paid embeddings, subscription or new
service required; prefer local standard-library operations and existing
authorized tools. Keep private context and live databases out of shared
repositories. Apply existing repository stewardship to any publication.

### 4.2. Tracer-specific application and remaining work

Historical inspected semantic owners: Environment v0.1.34 and Temporal
Notepad v0.1.16 (TESTING). Exact private implementation and audit
bindings are retained separately. These versions do not establish currentness.
The inspected Tracer already preserves recorded begin/finish/abort events,
compares supplied stable block IDs, records host-prepared context, and uses
atomic SQLite transactions. It does not capture the full provider context.

T1. Separate run-local sequence from a recoverable cross-run event reference.
T2. Preserve the exact kernel binding while avoiding unnecessary repeated
    storage/exposure of the same kernel and unchanged context blocks.
    Binding, durable retention and active exposure are distinct. Materialize
    exact bytes when the host requires them; otherwise use recoverable
    version-specific references. Do not omit requisite context.
T3. Retain ordered block occurrence identity separately from content hashes;
    distinguish relabeling, changed content, movement and unknown mapping.
T4. Provide cheap continuation: explicitly prior criterion, participant-
    selected or mechanically implicated retained context and directly
    recoverable last response/pending packet, subject to R13.
    Distinguish the original run-purpose anchor, prior criterion, explicit
    current declaration, no new declaration and explicit release. No new
    declaration is not a reaffirmation or release. Make those distinctions
    explicit in machine-readable readback without requiring specific field
    names. The original run-purpose anchor is not necessarily the current
    purpose and is not the current criterion. Expose changed context
    or operation references and coverage where material to continuation,
    without requiring a fixed packet field inventory.
T5. Avoid loading all payload history for every view/state reconstruction;
    maintain a rebuildable bounded index or equivalent selective access.
    Current Tracer state/index/continuation views are derived from retained
    Tracer records; they do not own governing Notepad semantic state.
    A requested full historical readback remains possible within R01/R13.
T6. Make recorded Tracer records discoverable from existing retrieval
    without duplicating authoritative storage or making retrieval mandatory.
    Retrieval Live v0.3 has immutable deposits, but unique source paths
    cannot by themselves represent evolving versions at one path.
T7. Preserve interrupted and aborted preparation without claiming a
    completed turn; distinguish capture failure from work failure.
    FINISH records the response and recorded turn closure, not substantive
    task success or proof that every external operation completed. An abort
    explanation is attributed/reported unless independently established.
    Preserve material uncertainty about attempted external effects. Before
    repeating a potentially consequential operation whose effect is unknown,
    recover available effect/currentness evidence when it is material to
    safe repetition; if unresolved, retain uncertainty and do not treat
    missing results as proof of non-execution or license to retry.
T8. Clearly expose actual capture coverage, readback gaps and the manual
    host boundary. No automatic provider-turn hook is established.
T9. Make material observable tool/environment operations recoverable.
    Where available and permitted, distinguish requests/preparation,
    observed execution/attempt, immediate result/error, artifact transition,
    verified consequence and interruption/unknown effect. Associate source-
    native occurrence IDs, tool/interface/version, operation, target and
    request/result refs, available time/order and coverage where material.
    Bind to a run/turn/event only when supported; do not invent missing
    ordering or provider context. A result is not proof of correctness,
    causation, semantic importance, substantive success or judgment quality.
    Support permitted references to existing tool, Git and telemetry records
    instead of duplicating payloads or inventing a second authoritative log.
    The event family accommodates nondeterministic provider operations as
    well as deterministic tools. No exhaustive capture duty, required manual
    per-call annotation, automatic behavioral feedback or hidden-state capture.

Implementation order: improve the existing local interaction/readback path;
compose existing retrieval where a real recovery need warrants it; use
ordinary development and observe consequences as they occur. No required
interruption, artificial task, assay, rubric, or attractor estimator.

### 4.3. Adjacent tool-interface and change boundaries (conditional)

These clarify the Dao application of R03/R04/R06/R10-R13 and T9. They are
not new Tracer-owned semantic predicates or a requirement to implement
a tool registry, self-modifying runtime, permission broker or change loop.

- A participant may select, compose or construct a bounded local utility
  for an actual need within available capabilities and authorization. Prefer
  existing tools where sufficient. Temporary scripts, retained utilities
  and actively exposed capabilities are distinct. If capability discovery
  exists, make definitions and version references selectively recoverable;
  no mandatory catalogue injection, provider registration or automatic use.
  Tool creation is optional, not a standing improvement objective. Adapt
  the environment when current conditions and work warrant; self-improving
  harness is source terminology, not a recursive optimization objective.
- If a retained or activated tool is created or changed, verify its relevant
  mechanical contract before reliance where material and applicable. For
  a one-off read-only operation, proportionate inline checks may suffice;
  no universal test suite, activation gate or registry is required. A test
  result establishes only the checked property, not semantic sufficiency,
  judgment quality, authorization or improved cognition. A passing test
  does not itself activate a utility or authorize deployment or exposure.
- Tool creation, composition, modification, registration or verification
  must not itself enlarge permissions. Any enforced capability boundary
  must be controlled outside the surface that can modify the tool. Reuse
  existing host permissions and independently authorized operations. No
  implicit access to credentials, protected sources, semantic-owner writes
  or ordinary retained-history mutation. Explicitly authorized owner changes
  and R01/R06/R13 deletion remain separate operations. Do not claim enforced
  isolation when code and storage share unrestricted write access; expose
  that limitation and avoid relying on unestablished protection. The Tracer
  records available boundary provenance, not authority or permission decisions.
- Material naturally arising friction, suspected defects and suggestions may
  be preserved as attributed observations using existing passive telemetry
  or source references. A report, recurrence or stored rationale does not
  establish a defect, causal mechanism, rule, criterion or needed intervention.
  Do not automatically promote one report, score, check or local repair into
  an active instruction, hook, lifecycle requirement or persistent controller.
  A mechanically established defect may justify a separately authorized repair
  from one observation; other justified repairs need not meet a recurrence
  quota or await proof of a causal mechanism. No forced reflection or
  candidate triage loop.
- If actual retained scaffold/tool changes occur, preserve exact predecessor
  and successor/version or reconstructable delta under R03/R06/R09/R13 and
  existing stewardship, with available material trigger/rationale and source
  references. Reported rationale remains attributed; missing rationale is
  unknown, not retrospectively reconstructed as fact. Use a bounded change
  when sufficient. Preserve the ability to deactivate, replace or release
  active tools/instructions/hooks without erasing permitted historical
  provenance. Historical retention does not require active exposure. No
  mandatory lifecycle FSM, automatic optimizer, blanket rewrite prohibition
  or new change authority is created.

## 5. Mechanical verification (not behavioral evaluation)

For implemented features, verify exact-byte recovery, distinct occurrence
identity, replay/idempotence, retained version lineage, scoped correction,
delta/baseline consistency, interrupted-write recovery, index rebuild and
coverage reporting as applicable. Where implemented, verify interpretation
bindings across migrations, per-stream snapshot basis, addressable relation
correction, current access enforcement and deletion/redaction propagation
within the applicable retention scope. For implemented T9 support, verify
request/result association, source-native occurrence identity, missing-result
representation and recovery without duplicate consequential execution, as
applicable. Verify claimed permission/history isolation only where it is
actually implemented; do not infer it from a CLI or an append-only contract.
Verify that routine readback does not
mutate source history or semantic state. Check that an identical payload
reused at a different occurrence is not silently erased, and a reimport of
the same occurrence is not counted twice. These are deterministic data
integrity checks, not measures of model judgment. No test count establishes
cognitive benefit. Natural ordinary-work evidence remains separate.

## 6. Dao-specific exclusions and open implementation choices

Exclude old citation-coverage and quality-tier machinery, claim admission
gates, universal per-turn extraction, mandatory scientific annotation,
agent scoring/ranking, standing evaluation, global graph-status authority,
assays/rubrics, automatic causal attribution and hidden-state inference.
Do not require ingesting or reconciling the PDF archive before development
use. Keep historical research artifacts available on demand.

Open choices: exact storage layout and ID encoding; cross-project access
and exchange format; cache/index strategy and delta representation;
mechanism for capture in each host; migration of existing records. No
additional implementation is mandated merely because a capability is
listed. No live interoperability or benefit is
established by this review.

## 7. Distribution and provenance boundary

This public-safe distribution preserves R01-R13, T1-T9 and the shared Dao
application profile of the reconciled v0.5 design reference. Private source
locators, review correspondence, implementation baseline details and audit
provenance are excluded. The v0.2 public reference remains recoverable.
The exact private v0.3-v0.5 version lineage is retained separately.

Source v0.5 SHA-256:
04441dabcbe51276dacaad1eeae9ad10ba64984ade7202a4aa34159495346fdc

A bounded local Tracer resume repair has been implemented in the private
ordinary-use candidate: separate latest-preparation/completed-turn baselines,
explicit prior/declaration separation, compact read-only resume and pinned
kernel references. Eighteen local mechanical checks passed. The integrated
private testing candidate and its operational provenance are not published
here. This is not behavioral validation, full T1-T9 conformance, a provider
capture claim, or a change to the semantic owners.
