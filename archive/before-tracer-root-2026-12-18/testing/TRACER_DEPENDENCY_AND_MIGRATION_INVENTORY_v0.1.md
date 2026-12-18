# Tracer dependency and migration inventory v0.1

Date: 2026-12-16.
Revision: disposition correction; prior source remains recoverable in Git history.
Status: BOUNDED SOURCE INVENTORY / CONDITIONAL MIGRATION MAP.
Scope: the Tracer as the current operational machinery for ordinary work and development.
This is documentation for subsequent decisions, not a new semantic owner, migration mandate,
or authorization to move, remove or implement components.

## Purpose and source boundary

The research purpose remains improved judgment and reduced unnecessary sociotechnical
failure and polarization through bidirectional human-LLM environmental feedback.
Consolidation and capture are means serving that purpose. Neither fewer files, a single
entry point, complete-looking records nor successful commands establish better judgment.

Inspected source baselines:
- Private main: b31c9b9a007c3a91336c93830b017b897f1199f2; root tree 9967f2f902dbecf7e31c34b90b8722128726f62d.
- Public main: a1b5089c84cff9c218727db8654a0a66a8e49d67; root tree e94760e24d45b4b79399e66abe78e8db716700cd.
- Clean r8 archive SHA-256: e504526eee121f68c0c7d71af7c7011c5a86842f70898dea4963c21ae9f0d808.
- Combined kernel Git blob: 881ef1d3fc7bbd098b6763d88aa7c501b683f4dd.

Below, T means testing/TEMPORAL_NOTEPAD_TRACER_v0.6.13 and I means
testing/TEMPORAL_NOTEPAD_TRACER_INSTALLATION_v0.6.13-r8. Installed paths begin at
runtime/ beneath an installation root. Repository paths and installation paths are
different interfaces; this inventory does not silently substitute one for the other.

## 1. Current function and dependency inventory

| Surface | Operational effect | Required dependency or binding | Removal or relocation consequence |
| --- | --- | --- | --- |
| T/notepad.py, event format 0.6.13 | Preparation, closure, pending recovery, context history, evidence references, actions, feedback and sequences | Python standard library/SQLite; academic_evidence.py; existing ledger; declared supported historical formats/gates | A wrapper-only replacement must preserve these interfaces and exact supported replay behavior. Current necessity: RETAIN the functions. |
| T/academic_evidence.py | Optional host scholarly retrieval; materialization/replay of recorded receipts | Unconditionally imported by the core even when no URL is requested; HTTPS is needed only for actual retrieval | Optional network use does not make the module an optional import. Removing it currently breaks core startup and historical receipt handling. |
| T/DAO_ENVIRONMENT_PLUS_NOTEPAD.md | Portable owner context; optional init kernel input; exact kernel binding | PIN in core and retained init kernel; separate owner sources under policy/ | Preserve exact required kernel bytes and access paths. A hash match establishes byte identity, not policy application or judgment quality. |
| T/ACTIVE_GATE.txt and embedded gate branches | Direct inspection and version-scoped packet/replay representation | Current file matches the active embedded text; historical strings remain in core | Removal of a display copy or repeated exposure requires separate consumer/behavior evidence. Textual duplication alone is insufficient. |
| T/local_capture.py | Seven convenience operations: status, begin, action, claims, finish, review-read, snapshot | Core CLI, checkpoint wrapper, root/DB discovery; install.py for whole-installation snapshot | It does not expose abort, history, feedback or sequence operations. It cannot currently be the sole functional replacement for the full core interface. |
| T/integrations/recovery_checkpoint/checkpoint.py | Closure count, due milestone, core/bridge delegation, archive-prefix acknowledgment | Relative RUNTIME parent depth; explicit --db and --receipts; SQLite, ZIP and inventory framing | Moving the script without updating its root calculation can select the wrong executable. Preserve acknowledgment provenance separately from archive bytes. |
| T/integrations/chat_feedback/chat_feedback.py, source v0.3.1 | Explicit supplied host-message binding, repeated-closure checks and SQLite backup | --tracer-dir, initialized DB, message schema and actual request/reply IDs; core supports the declared versions | A new host adapter must preserve message/turn association and conflicting-repeat rejection. Do not manufacture host IDs to fit this bridge. |
| T/operational_handoff.py, v0.2 | Compact state/CSV/emergency projection using core lifecycle state; explicit constraint reports | Core readback; --db or documented defaults; optional text/source_ref reports | Preserve pending state, last successful output, latest preparation closure and exact note provenance as distinct fields. Reports do not establish authorization. |
| T/trace_graph.py | Read-only navigation over existing event references | Core reader, supported reference shapes, local DB IDs | Its graph is a projection, not persistent graph authority. Removal requires preserving any required navigation/recovery function. |
| I ZIP: install.py and START_HERE.md | Clean install, inventory verification, full snapshot and restore | Pinned runtime inventory; BASE runtime/seed/history/license/start files; Python 3.11+; initialized DB and evidence layout | Core-only copying loses the current full-installation recovery route. Preserve source/runtime/evidence correspondence and exact inventory validation. |
| Installed state/operational.sqlite and evidence/ | Retained events, source captures, notes and recovery material | Existing private ledger; source refs; single-writer/quiescent snapshot conditions | Never replace a missing run with the clean seed. Raw recovery and pending work must survive migration. Private records remain private. |
| T/test_operational_handoff.py and tests/test_tracer_installation_r8.py | Current regression and installation/recovery checks | Explicit source/archive paths; disposable fixture databases | Tests are verification consumers, not runtime judgment controllers. Moving sources or archives must update their actual locators and retain required offline verification access. |

The core imports only local academic_evidence plus standard-library modules.
Graph, bridge and handoff import the core. The capture/checkpoint wrappers invoke
existing scripts as subprocesses. No installed Tracer module directly imports
Retrieval Live v0.3 or its corpus.

## 2. Entry points preserve different capabilities

| Route | Inputs and use | Boundary to preserve |
| --- | --- | --- |
| Core notepad.py | init; begin/finish/abort; view/history/resume; packet/event/raw-event; feedback; record-sequence/sequence; run-action/actions; import-action-start/result | Full command surface remains reachable. record-cycle and cycle are compatibility aliases, not a new required ontology. |
| checkpoint.py run | Delegates core commands; run --bridge delegates bridge commands; emits status before/after | Existing direct core/bridge routes remain supported. Recorded closures are not a count of all model invocations or host exchanges. |
| local_capture.py | Common local operations with derived defaults and decoded action output | Convenience does not imply feature completeness. Its begin takes a context file and its finish takes an explicit note file. |
| Bridge chat-begin/chat-finish/chat-readback | Explicit caller-provided host JSON; file or stdin '-' | Supplied objects are not authenticated host interception. Preserve current IDs, text and binding checks without fabricating unavailable fields. |
| Handoff / graph | Selected recovery views | Read-only views must remain distinguishable from persisted events, inferred current criteria and authorization. |
| Installer backup / install --resume-snapshot | Complete matching runtime, DB and evidence recovery | Preserve a pending packet or actual abort; no manufactured closure, history backfill or silent clean-seed substitution. |

The core Python API already accepts ordinary objects and strings:
begin(blocks, ...), finish(turn, response, ..., next_inference_note=...), and
abort(turn, reason, ...). Context/reply/note transport files are therefore a CLI
transport choice, not an intrinsic requirement of those core calls. This does
not grant native host-hook access or establish a currently executable native replacement.

## 3. Source owners, extensions and history

| Surface | Current role | Migration treatment |
| --- | --- | --- |
| policy/environment.md v0.1.34 | Non-state semantics; TESTING, closure pending | RETAIN bounded ownership or an explicitly justified successor. A transport adapter does not decide purpose, sufficiency or authorization. |
| policy/temporal_notepad.md v0.1.16 | State-semantics contract; TESTING | RETAIN its contract. The Tracer ledger is not evidence that the full semantic commit boundary is implemented. |
| Combined context paste and bundled kernel | Manual portability and offline pinned representation | Preserve requisite access and exact historical bindings if generation or location changes. Independent maintenance may be investigated separately. |
| Root index, manifest, README and cohort handoff | Routing, source hashes/roles, recipient entry | Update affected consumers together. A dated inventory is not a complete current deployment registry. |
| T/CONSOLIDATION_PLAN.md | December 14 operator-directed plan; next-step inventory pointer | This inventory advances the dependency/migration step. The dated description of its earlier packaging revision is provenance, not a new current-version owner. |
| T/SOURCE_REFERENCES.md | Supplied lean URL+citation workflow, independently versioned v0.6.10 candidate | Preserve the ordinary external-source recovery path. A citation is not support; legacy receipt ingestion is a separate optional capability. |
| Retrieval Live v0.3, private-only | Separate retrieval/currentness extension; implementation revision 0.3.1 | No demonstrated import dependency from the Tracer. Keep available separately; do not merge a corpus or controller merely to make one package larger. Any required integration needs a material work question. |
| Frozen writers, r5/r6/r7 installations and reconstruction records | Historical comparison, rollback and exact recovery | RETAIN requisite recoverable history. An old writer is not automatically able to read newer event formats. Do not infer compatibility from release labels alone. |
| Installed history/v0.6.12_README.txt | Offline historical CLI/recovery documentation | Present in r8. The sibling predecessor writer referenced by the source README is not bundled; START_HERE routes to history. Preserve or clarify offline documentation access before changing that route. |

Actual Dot installations, other external consumers, latest private source captures
and cross-provider host integrations were not enumerated. Their paths, runtime
versions and migration readiness remain UNVERIFIED. No complete consumer closure
is claimed from repository references or static imports.

## 4. Conditional migration map

The current disposition is to retain the r8 layout while preserving the following
bindings. No destination layout is selected by this document.

| Proposed change | Required function at risk | Evidence needed before performing it | Current disposition |
| --- | --- | --- | --- |
| Make the convenience wrapper the sole entry point | Abort, historical/raw recovery, feedback, sequences and optional core arguments | An explicit complete route map or verified equivalent interfaces | UNVERIFIED replacement equivalence; RETAIN access to the full core |
| Relocate or flatten runtime/integrations | Root discovery, checkpoint RUNTIME calculation, subprocess paths and --tracer-dir | Installed and repository-layout invocation checks; current deployed consumer inventory | RETAIN current paths until those consumers and calculations are resolved |
| Reduce transport JSON/TXT files through an actually available caller route | Exact context, response and note content; source/turn binding | A demonstrably accessible implementation preserving the existing core inputs/outputs | Native host hooks are outside the current migration path; evaluate only feasible alternatives |
| Change package contents or omit an import module | Startup, historical receipt replay, strict inventory, offline verification | Import/replay checks, exact fileset accounting, regenerated pins and retained predecessor | RETAIN required functions; omission is not justified by low ordinary-use frequency |
| Change kernel/gate representation | Source ownership, packet compatibility, historical replay and direct inspection | Byte/consumer mapping plus a discriminating check of any claimed behavior change | Consolidated maintenance may be explored; exposure-removal equivalence is UNVERIFIED |
| Replace snapshot/receipt mechanisms | Exact DB/evidence/runtime recovery and covered-prefix provenance | Restored event/evidence comparison and an explicit independent durability route | RETAIN current recovery functions; local equality does not authenticate remote storage |
| Integrate Retrieval Live or add a persistent graph | Retrieval/navigation currently required by actual work | A surviving need not met by existing source recovery, with scoped alternatives and privacy handling | No implementation or integration mandate |
| Remove historical versions or old routes | Rollback, older installations, source comparison and recoverability | Verified recovery and downstream migration, with exact reversible fileset delta | RETAIN historical sources; only retire active routes when their consumers are accounted for |

A later authorized change should bind its baseline, preserve source and recovery,
verify the affected behavior and immediate forward/reverse reconstruction, and
reconcile shared distributions. Those are the existing stewardship requirements;
this inventory adds no standing evaluator or recurring inventory duty.

## 5. Historical native-capture proposal: outside current implementation scope

Origin: an operator-relayed suggestion attributed to Muse during this inventory,
2026-12-16. It is a proposal, not independently observed native functionality or
authorization to implement a new substrate adapter. Collaborator permissions
remain outside this artifact.

Correction to the prior working disposition: the operator supplied further evidence
that the suggesting agent acknowledged having no host hooks and characterized the
proposal as provider-substrate work. No accessible native implementation route
within this workflow has been established. The earlier framing as a migration
candidate, including a next step of host selection, is withdrawn for current work.

Disposition: EXTERNAL DEPENDENCY / NOT ACTIONABLE IN THE CURRENT WORKFLOW.
Retain the idea as historical provenance, not a development task. This is scoped to
current capabilities, not a permanent claim about every provider or future host.
Supporting screenshots remain private; public readers cannot reconstruct them from
this inventory.

In the historical proposal, the intended benefit was less manual transport while
retaining criterion, state and delta. The phrase pre-send needs an explicit boundary: preparing a model input
before dependent inference and reviewing an assistant draft before emission are
different events. Post-generation, actual emission, provider acknowledgment and
host readback likewise carry different evidence.

| Boundary | Existing function identified in the earlier comparison | Evidence boundary |
| --- | --- | --- |
| Input preparation before dependent work | Actual supplied context, criterion declaration, purpose/source refs, packet and prior-note association | Do not infer a missing criterion or claim complete hidden model context |
| Draft/pre-emission capture or review, when applicable | Exact draft and selected source/directive records; a real opportunity to apply any required hold | Capturing a draft does not perform review or prove that a hold was enforced |
| Response or actual abort | Correct preparation/turn binding, exact observed text/reason, and conflict/retry handling | Generated text is not automatically delivered text; unavailable host IDs stay unavailable |
| Persistent state and next-inference delta | Existing transaction/replay relation, null/empty/text note distinction, pending recovery and source reference | Recorded participant state is not complete inference state or semantic warrant |
| Action/source evidence used by the work | Existing local-observed versus participant-imported distinction and recoverable source references | A host callback must not promote imported claims into independently observed execution |
| Restart and portability | Retained event history, matching runtime/kernel and private recovery route | Removing temporary transport files must not erase durable source or recovery material |

The core's object/string API is an observed property; it supplies no provider
pre-send/post-response hook access. No native adapter implementation or host-selection
task follows from that API property. Keep the current recording route unless an
actually available alternative is shown to preserve the required functions.

Absence of native access does not establish that every manual file, wrapper step
or associated burden is necessary. Assess individual steps against implementable
alternatives and their consequences. Do not substitute an inaccessible counterfactual
for that assessment.

## 6. Verification, limits and next decision

Performed for this inventory:
- Read the selected current sources and component roles at the pinned baselines.
- Enumerated the seven installed Python component imports and inspected --help for
  the six command-line entry scripts. Inspected current core object/string APIs.
- Checked the installed r8 layout, historical README availability and absence of
  a bundled sibling predecessor writer.
- Compared proposed sole-wrapper use with the actual exposed command surfaces.
- Resolved actual root-tree objects through commit metadata and checked their returned
  identities. An earlier misbound tree identifier was corrected in the private trace;
  the file maps were unchanged.
- Prepared a shared-safe artifact; private ledger, raw conversation and capture
  records remain outside the public repository.
- Verified this documentation/routing publication's exact Git delta forward and
  backward, including file creation/removal in the reconstruction check.

This work used an explicitly new local r8 task run. It does not reconstruct prior
uncaptured work, restore a predecessor ledger or establish complete native-host/
inference capture. Imported source bindings are participant records. The r8 repair
test results remain separately documented in
[BOUNDED_REPAIRS_2026-12-16.md](../verification/BOUNDED_REPAIRS_2026-12-16.md);
they were not rerun as a new behavioral experiment for this inventory.

Unperformed: production consumer discovery, native hook capability verification,
implementation/prototype of the native adapter, new model experiments, full
historical replay suite, production migration and full transitive consumer audit.

Next work remains ordinary Tracer use and development with capabilities the
project can actually execute. Native provider hooks are not the next development
step. Reopen that external dependency only if concrete, authorized access changes
the condition. Retain this map for material decisions about feasible improvements;
no component move, removal or new machinery follows from completing an inventory.
