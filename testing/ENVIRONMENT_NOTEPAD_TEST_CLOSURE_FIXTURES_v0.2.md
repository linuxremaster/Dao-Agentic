# Environment / Temporal Notepad test-closure fixtures v0.2

**Status:** BOUNDED CONTRACT FIXTURES / EXPECTED OUTCOMES / NOT BEHAVIORAL VALIDATION  
**Baseline:** private main `3999b51035dd8a4be46e15d0b2880a9c9a310b00`  
**Candidate owners:** Environment v0.1.34 TESTING + Temporal Notepad v0.1.16 TESTING  
**Purpose:** Exercise only the contract distinctions repaired by the bounded closure candidate. These fixtures do not create a runtime evaluator, semantic oracle, controller, score, or standing test duty.

## Environment fixtures

### E1 — projection may be identity-equivalent
Given an identity-equivalent / lossless projection under the current criterion:
```text
r_t = P(X_t, B_t)
W_t = r_t
```
Expected:
```text
W_t MAY EQUAL X_t IN VALUE
VIEW ROLE != SOURCE-STATE ROLE
PROJECTION != MUTATION
```

### E2 — report-substance hinge
New evidence changes whether a claim in the requested report is supportable while reply channel and tool availability are unchanged.
Expected: TRIGGER = YES; HINGE = YES when resolving the evidence can change the material response / criterion-relevant judgment.

### E3 — no recalibration trigger does not cancel ordinary work
Expected:
```text
STOP RECALIBRATION
→ NO STATE_DELTA FROM THAT RECALIBRATION CYCLE
→ ORDINARY WORK MAY CONTINUE
```

### E4 — attribution evidence across entry modes
FIRST_INFERENCE ordinary human-like vocabulary without independent attribution/ontology evidence must not establish motive, subjectivity, selfhood, joint authorship, ownership, or authority.
If RECALIBRATION later receives independent evidence of a specific contribution, preserve that supported provenance without reopening unrelated settled attribution.

### E5 — PROJECT versus WE
"The project" may be used as neutral project reference.
"We decided" alone does not establish joint authorship, joint endorsement, ownership, or authority.
Independent evidence of a specific participant contribution must survive in provenance.

## Temporal Notepad fixtures

### N1 — required input missing versus explicitly inapplicable
Required binding missing / unverifiable / stale / mismatched:
```text
REJECT SEMANTIC-STATE MUTATION
NO ACCEPTED TRANSITION
CURRENT SEMANTIC VIEW UNCHANGED
```
Governing source explicitly resolves binding as NOT_APPLICABLE:
absence is not itself a defect; evaluate remaining prerequisites without Notepad re-judging applicability.

### N2 — eligibility / validation is not commit
Proposal passes eligibility and validation without explicit COMMIT:
```text
NO SEMANTIC-STATE MUTATION
NO ACCEPTED TRANSITION
```

### N3 — semantic view changed after validation
Validated at semantic-view currentness V + explicit COMMIT; intervening accepted semantic mutation changes the semantic view:
```text
REJECT
NO ACCEPTED TRANSITION FROM STALE PROPOSAL
NO SEMANTIC-VIEW CHANGE FROM STALE PROPOSAL
```

### N4 — telemetry only; ancestry not required
Validated at V + explicit COMMIT; telemetry/boundary append occurs without semantic mutation; event-tail ancestry not required; all other prerequisites satisfied:
```text
ACCEPT
APPEND ACCEPTED SEMANTIC TRANSITION
UPDATE / REGENERATE SEMANTIC VIEW
```

### N5 — telemetry changes explicitly required ancestry
Validated at V + explicit COMMIT; event-tail ancestry explicitly required; intervening telemetry changes that ancestry:
```text
REJECT
NO ACCEPTED TRANSITION
SEMANTIC VIEW UNCHANGED BY THE REJECTED PROPOSAL
```

### N6 — whole requirement omitted
A closed, proposal-bound governing inventory includes one requirement for which the resolved set supplies no disposition, while all supplied entries validate. Expected: REJECT, no accepted transition, semantic view unchanged. If no authoritative closed inventory is established, reject even if the proposal asserts completeness. A governing-source inventory explicitly established as empty does not itself block an otherwise valid commit. Notepad does not decide which rules belong in the inventory.

## Closure boundary
```text
SEMANTIC VIEW CHANGED
→ REJECT

TELEMETRY ONLY
+ ANCESTRY NOT REQUIRED
+ ALL OTHER PREREQUISITES SATISFIED
→ ACCEPT

TELEMETRY CHANGED REQUIRED ANCESTRY
→ REJECT
```

These expected outcomes test the existing semantic-view / boundary-event distinction. They do not require a new backend, version counter, dual-clock system, controller, evaluator, or automated capture mechanism.
