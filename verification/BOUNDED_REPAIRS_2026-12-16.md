# Bounded source repairs - 2026-12-16

Scope: confirmed audit findings F01-F09 from the read-only SOC-THREAD-122 audit,
independently checked in SOC-THREAD-123. Thread labels are user-declared routing
provenance, not project roles or authentication. The operator explicitly requested
bounded repair under repository stewardship. No live ledger was changed.

Baselines:
- Private main: dbf02d448bb406f248e043fe047c996cf0ac1e0f.
- Public main: dd42bf15b69df2ad2b43a861b95476c99bdadac3.

## Resulting behavior

- F01-F02: handoff v0.2 uses the core's validated lifecycle view in a read-only
  transaction. Finish and abort count as closures. Last successful output is
  separate from the latest preparation's closure. Pending packets retain their
  preceding note and source reference. Null, empty and exact nonempty notes survive.
- F03: historical bus restrictions are no longer installed as unconditional
  defaults. Optional current-invocation text/source_ref reports are explicitly
  PARTICIPANT_SUPPLIED_NOT_VERIFIED. NOT_SUPPLIED does not cancel any real boundary.
- F04-F05: README/index installation routing selects r8. Cohort routing delegates
  to the current index; v0.6.11's test result remains explicitly historical.
- F06: the exact shared v0.2 expected-outcome fixture is included publicly. Its
  private baseline-commit identifier is provenance, not private capture content.
- F07: the five retained r6 distribution files are covered by the private root
  inventory. Existing predecessor archives and historical records are preserved.
- F08: cache suppression occurs before local imports in the relevant entry points;
  examples use -B. Exact executable-inventory verification is retained. Bridge source
  revision is v0.3.1; the standalone v0.3 predecessor remains intact.
- F09: private retrieval implementation revision 0.3.1 applies source-class scope
  before ranking exposure and counts overlap-eligible relationships toward the
  budget. Lexical fallback, separate channels, date labels and evidence links remain.

Incremental repair was selected because the concrete defects are localized;
reconstruction would add migration and verification burden without supporting
evidence of a better result. No governing owner, event-format, kernel, objective,
review interval or recording obligation is changed. Broader ablations remain unverified.

## Mechanical verification

- 5/5 handoff regression methods passed: null/empty/exact notes; abort/pending
  recovery; explicit constraint provenance; read-only CLI modes; plain-Python imports.
- 24/24 private retrieval regression methods passed, including the prior 21 methods
  and adversarial source-class/overlap budget cases. This is not a retrieval-quality
  or cognitive-effect benchmark.
- 2/2 disposable r8 installation methods passed: clean install, local action/draft
  capture, pending-packet snapshot, exact event-body/evidence restoration, graph read,
  plain bridge closure without a note, and subsequent inspect/backup verification.
- An initial cache regression failed because suppression inside the core occurred
  after import machinery could cache that core. Suppression was moved into the
  importing entry points as well; the final suite and installation paths pass.
- Portable r7-to-r8 source patch applied forward and backward against exact endpoint
  filesets. New source files are created and removed exactly; the clean seed is unchanged.
- The complete per-repository publication Git delta (including binary ZIP creation,
  manifests and this report) was generated and applied forward and backward against
  the exact materialized predecessor files. Git history of the publication commit
  and its first parent retains that explicit recoverable patch and endpoint bytes.

Commands:
    python -B -m unittest discover -s testing/TEMPORAL_NOTEPAD_TRACER_v0.6.13 -p test_operational_handoff.py -v
    python -B -m unittest discover -s tests -p test_retrieval_live_v0_3.py -v
    python -B -m unittest discover -s tests -p test_tracer_installation_r8.py -v

## Distribution and recovery

r8 archive SHA-256: e504526eee121f68c0c7d71af7c7011c5a86842f70898dea4963c21ae9f0d808
r8 byte count: 131173
Outer inventory entries: 37.
Runtime inventory entries: 30.

r7 remains unchanged at SHA-256
2e02c6fa34980ddd605fd63882ce0eb5737b66c9f4c5c7db096020a1d8f3417f.
r5/r6 remain preserved. The new ZIP is a clean installation, not a claim that a
live database was upgraded. Existing ledgers require their established matching
runtime/snapshot recovery; the clean seed never substitutes for missing history.

The portable source patch is history/R7_TO_R8_SOURCE.patch inside r8. The outer
inventory and the patch's own creation are bound by the whole publication Git delta,
avoiding a self-referential embedded patch. Root inventories cover the resulting
tracked filesets except themselves. Coverage is not full independent rehashing of
all untouched historical payloads.

Shared repaired sources, tests, fixture, r8 package, routing and this verification
record belong in both distributions. The existing integrated retrieval bundle and
its corpus/provenance remain private under their existing disposition; only generic
test observations are reported here. No private ledger, chat, recovery capture or
new external-storage locator is published. Exact Git readback in both repositories
is required before distribution can be reported complete; this document alone is
not proof of publication.

## Limits

No full historical Tracer suite, production migration, concurrent-writer/crash assay,
remote archive authentication, current monitor inspection, behavioral gate ablation
or scientific-effect validation was performed. The relationship query may inspect
more ranked candidates to fill its eligible budget; large-corpus cost is unmeasured.
Semantic sufficiency, overall correctness and improved judgment remain unverified.
