# HORIZONTAL / LONGITUDINAL EVIDENCE SCAFFOLDING
# Consolidated requirements v0.2 - public distribution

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
Preserve exact admitted source bytes, or a resolvable version-specific
reference to them, independently of extracted records and views. A hash
without an accessible source is not recovery. Record source locators and
spans when available. Do not overwrite source history when an interpretation
changes. Authorized privacy deletion remains possible; do not claim
recovery of deleted or inaccessible payloads.

R02. Distinct identities
Distinguish occurrence/event ID, exact content ID, logical referent ID,
version identity and evidence independence. Use SHA-256 for byte fixity
where applicable; content identity is not event identity, semantic
identity, actor authentication or independence. Preserve separate genuine
occurrences even when their bytes match. Reingesting the same occurrence
must not manufacture another event. Retain uncertainty about logical
identity and independence rather than guessing equivalence.

R03. Version and provenance binding
Bind observations and relationships to the particular source versions
and relevant context actually available. Keep locators separate from
identity: paths, names and mutable branch heads may change. Reuse native immutable version references and existing record references
where available. A declared routing identifier is provenance, not
authenticated identity or authorization.
A local sequence is namespaced by its originating run or stream.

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
No mandatory semantic extraction or exhaustive graph maintenance.

R06. Append-oriented correction and lineage
Preserve admitted historical records and corrections as separate events.
Identify the exact predecessor and affected scope for a correction or
supersession. Do not treat a later timestamp, parallel view, disagreement
or different criterion as implicit supersession. Preserve unresolved
concurrent alternatives rather than applying silent last-writer-wins.
Operational append-only semantics do not imply cryptographic tamper proofing.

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
baseline covers; unchanged material need not be copied. A delta belongs to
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
Use source-derived block IDs when a stable occurrence locator exists;
retain identity uncertainty where it does not. Hash changes alone do not
establish substantive drift. Missing capture must not block unrelated work.
The design direction is lower burden, not a numeric performance target.

R12. Callable operations and interoperability
Provide callable deterministic operations with inspectable results and
errors. Reuse existing source owners and storage/retrieval facilities where
they suffice. Mechanically determined readback may be automatic, including
resolving a known source pointer, retrieving a specified predecessor or
pending record, and reconstructing a requested version. Search execution
and index maintenance may be automated. Mechanical readback does not
establish semantic relevance, materiality, sufficiency or action authority.
The information layer does not assume ownership of those judgments.

R13. Privacy and integrity
A shared index does not grant source access or permission to disclose it.
Preserve recoverability only within authorized retention and access
conditions. Protect private payloads and derived records. Preserve
mechanically verified source/version bindings and bounded deltas for
published successors under applicable stewardship; do not silently mutate
an original release. No particular paid or local technology is intrinsic
to this information geometry.

## 3. Logical data geometry (not a mandated physical schema)

    SOURCE_OBJECT
      exact content ID, version-specific locator, recoverable bytes/ref
      optional logical referent and version-family relationship

    OCCURRENCE / EVENT
      stable namespaced ID, event family, origin/stream and time if known
      source/payload refs, context/environment refs, coverage
      optional criterion declaration, predecessor and correction refs

    RELATION
      endpoints, type, provenance, optional scope/disposition

    DERIVED VIEW / SNAPSHOT / DELTA
      selection criterion (where declared), basis/cursor, coverage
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
criterion; r_t is the criterion-conditioned working view. A stored record
of a previous criterion or projection is not an instruction to reuse it.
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

No reasoning controller, scheduler directing judgment, mandatory retrieval
loop, global evidence authority, duplicate semantic-state owner, comparative
participant score, behavioral assay or rubric. Preserve the Environment and
Temporal Notepad ownership boundaries. Reuse Git commit/path/blob references,
Drive file/version references, SQLite/FTS5, Tracer and passive telemetry where
sufficient. No external inference API, paid embeddings, subscription or new
service required; prefer local standard-library operations and existing
authorized tools. Keep private context and live databases out of shared
repositories. Apply existing repository stewardship to any publication.

### 4.2. Tracer-specific application and remaining work

The current Tracer already preserves admitted begin/finish/abort events,
compares supplied stable block IDs, records host-prepared context, and uses
atomic SQLite transactions. It does not capture the full provider context.

T1. Separate run-local sequence from a recoverable cross-run event reference.
T2. Preserve the exact kernel binding while avoiding unnecessary repeated
    storage/exposure of the same kernel and unchanged context blocks.
T3. Retain ordered block occurrence identity separately from content hashes;
    distinguish relabeling, changed content, movement and unknown mapping.
T4. Provide cheap continuation: explicitly prior criterion, relevant
    retained context and directly recoverable last response/pending packet.
    Do not silently treat the original run purpose as current criterion.
T5. Avoid loading all payload history for every view/state reconstruction;
    maintain a rebuildable bounded index or equivalent selective access.
T6. Make admitted Tracer records discoverable from existing retrieval
    without duplicating authoritative storage or making retrieval mandatory.
    Retrieval Live v0.3 has immutable deposits, but unique source paths
    cannot by themselves represent evolving versions at one path.
T7. Preserve interrupted and aborted preparation without claiming a
    completed turn; distinguish capture failure from work failure.
T8. Clearly expose actual capture coverage, readback gaps and the manual
    host boundary. No automatic provider-turn hook is established.

Implementation order: improve the existing local interaction/readback path;
compose existing retrieval where a real recovery need warrants it; use
ordinary development and observe consequences as they occur. No required
interruption, artificial task, assay, rubric, or attractor estimator.

## 5. Mechanical verification (not behavioral evaluation)

For implemented features, verify exact-byte recovery, distinct occurrence
identity, replay/idempotence, retained version lineage, scoped correction,
delta/baseline consistency, interrupted-write recovery, index rebuild and
coverage reporting as applicable. Verify that routine readback does not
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

This public-safe distribution preserves all R01-R13 and T1-T8 requirements
from the exact reconciled v0.2 design reference. The source review, private
Drive locators, audit correspondence, private implementation baseline and
v0.1 predecessor are retained in the private research repository. Their
omission here protects private provenance and coordination records; it does
not modify shared requirements. Historical manifest coverage through RAG 27
and reported acquisition through RAG 57 do not establish the cause of the
maintenance gap or validation at scale. The review was source inspection,
not a behavioral evaluation or implementation conformance test.

Source v0.2 SHA-256:
3ded03330b247440fe5506c90ae23a6cbac2706decc63f77643e1f0e8ca66d2c

Publication is preservation of a design reference, not adoption of a semantic
owner or an implementation mandate. No executable or governing owner changes.
