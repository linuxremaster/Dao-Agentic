# Dot Trap — evidence and remediation audit (public research report)

Date: 2026-12-12. Source: 25 screenshots of ordinary human–AI work, reviewed in a private audit of Tracer v0.6.3 and its subsequent correction. This public report preserves the substantive findings and their limitations; private conversation excerpts, screenshot identifiers, raw traces, database, relay identifiers and restricted storage links are intentionally omitted under repository stewardship.

## Objective and observations

The objective is evidence-grounded judgment before decisions, not the performance of a method or the accumulation of audit records. The foundational research object remains r_t = P(X_t, B_t). The observations below concern criterion substitution: a criterion changes while the objective remains unchanged.

- F01 — A more readily measurable issue (the cause of a delay) displaced the question of whether evidence informed the next decision. Remedy: retain the relevant question rather than substitute the easier measurement.
- F02 — Documenting criterion drift became the measure of success instead of using evidence to interrupt drift before acting. Remedy: documentation supports decisions; it does not replace them.
- F03 — A prediction about the next inference was stated more strongly than the observed evidence warranted, then corrected. Remedy: bind a prediction to actual relevant evidence.
- F04 — Recognition and verbal acknowledgment recurred alongside related failures and repeated human intervention. Remedy: recover and apply the relevant correction in the next decision, rather than repeat acknowledgment.
- F05 — An assessment of action despite relevant adverse evidence was weakened into absence of evidence of better judgment. These are not equivalent. Remedy: preserve the direction and strength of relevant adverse evidence.
- F06 — Failure to find evidence was distinguished from evidence of absence. Remedy: ground negative findings in the actual sources and scope examined.

The original audit reported a synthetic v0.6.3 probe in which an irrelevant source reference (phone battery percentage) was accepted as a participant-reported justification. A valid reference is not a rational justification. The implementation records evidence bindings at finish/abort, not at an independently verified pre-action boundary. The audit also reported acceptance of an altered historical comparison and unsupported legacy coverage declaration. A separate integrity-review branch exists; its repair has not been incorporated into this exact v0.6.4 lineage.

## The auditor reproduced the observed failure

The private report included a section listing propositions that the evidence did not establish. It was not justified by their relevance to the requested evidence-and-remediation judgment. That section displaced the objective with an unrelated qualification criterion. The human pointed this out, and the auditor acknowledged it. The original failure is preserved in private history, rather than erased. It is itself evidence for remediation.

The issue is not uncertainty in general: material uncertainty can change the warrant of a relevant claim or decision. The issue is introducing unrelated propositions solely to disclaim them, thereby weakening or diverting attention from evidence that matters.

## Remediation in v0.6.4

The existing per-turn preparation gate now explicitly requires evidence-grounded relevance to the objective for qualifications, caveats, decisions, criterion changes and proposed remediation before responding. Omit immaterial uncertainty; retain uncertainty that changes the judgment; do not weaken adverse evidence through irrelevant qualifications. Recover and apply relevant historical corrections. Preserve actual failures. Do not require formula recitation, a new scoring mechanism, a mandatory relevance report or a predetermined outcome.

The prepared packet requirement is mechanically checked. Its presence is not the cognitive application of the requirement; failures remain recordable. The original kernel is unchanged. The v0.6.4 source release remains a local ordinary-work testing artifact, not a provider-integrated reasoning controller.

## Evidence and verification record

The original audit reported reviewing 25 screenshots and six evidence-binding tests. The delivered v0.6.4 package reports 91 distinct passing mechanical tests. For this repository promotion, the archive and 54 checksums were independently verified; the five relevance regression tests passed, and the immediate four-file patch reconstructed both endpoint byte sets. A full new test run timed out, so the packaged 91-test count is not represented as a fresh complete run. The shared executable, synthetic tests, fixtures, active requirement and kernel are identical to the private release. Private evidence and the separate integrity repair remain recoverable in private storage.

The objective remains evidence-grounded judgment, not successful evidence binding, caveat generation, software tests or detection for its own sake.
