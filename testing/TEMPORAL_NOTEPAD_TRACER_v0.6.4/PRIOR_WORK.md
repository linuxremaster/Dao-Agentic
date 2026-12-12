# Academic interoperability and scope

Correction in v0.6.1, retained in v0.6.2: this is a literature comparison, not a substitute
for r_t = P(X_t, B_t). No exact semantic equivalence has been established.
The original mathematics and non-collapse requirement are active in new
packets; arbitrary observation notation remains allowed. The decisions
below document v0.6 history, not removal of the active gate.

This candidate removes a local notation requirement; it does not adopt a new
cognitive theory or claim formal conformance to a research framework.
A two-argument function is standard mathematics, not a project invention.

## Observation mapping and information history

Steven M. LaValle, Planning Algorithms (2006), section 11.1.1:
https://lavalle.pl/planning/node538.html

Published examples (ASCII transcription):
    y = h(x)
    y = h(x, psi)
    y_k = h_k(x_1, ..., x_k, psi_k)

In the second expression psi is a nature sensing action, not a chosen
cognitive criterion. The third allows observation to depend on history.
These mappings are useful precedents for partial observation, not an
unrestricted substitute for every meaning of the old equation. The Tracer
does not implement h or have access to the complete underlying world state.

Vadim Weinstein, Basak Sakcak and Steven M. LaValle (2022).
An enactivist-inspired mathematical model of cognition.
Frontiers in Neurorobotics 16:846982.
https://doi.org/10.3389/fnbot.2022.846982
https://pmc.ncbi.nlm.nih.gov/articles/PMC9561910/
Sections 2.2 and 4 and discussion: histories of observations and actions,
sensorimotor coupling, sufficiency and minimal sufficient refinements.
This is a particularly close research direction, not an adopted runtime
contract. The paper uses a specific sensorimotor model and explicitly
avoids assuming contentful internal representations. Transfer to LLM
interactions, human judgment or collectives has not been established.

## Attribute-relative information

Andrzej Skowron and Soma Dutta (2018). Rough sets: past, present, and future.
https://doi.org/10.1007/s11047-018-9700-3
https://pmc.ncbi.nlm.nih.gov/articles/PMC6244804/
Published information signature (ASCII transcription, renamed attribute set B):
    Inf_B(x) = {(a, a(x)) : a in B}
Here B is a subset of attributes; the signature preserves attribute/value
pairs. This is not equivalent to an arbitrary criterion-conditioned map.
No rough-set universe, partition, approximation or reduct is enforced by
the candidate. Such analysis can be applied later when assumptions fit.

## Distributed cognition

James Hollan, Edwin Hutchins and David Kirsh (2000).
Distributed Cognition: Toward a New Foundation for Human-Computer Interaction
Research. ACM Transactions on Computer-Human Interaction 7(2), 174-196.
https://doi.org/10.1145/353485.353487
https://escholarship.org/uc/item/8sb9s5rm
Relevant to observation across participants, representations and time.
The current Tracer retains local ordered histories; it does not reconstruct
the total distributed cognitive system or merge histories across agents.

## Provenance

W3C PROV-DM (2013), W3C Recommendation.
https://www.w3.org/TR/prov-dm/
Provenance concepts distinguish entities, activities, agents and derivation.
Local evidence links and historical views are comparable at the design
level only. A report of a relationship is not a verified derivation.
No PROV serialization, validation, global identity, or conformance claim.

## Implementation crosswalk (descriptive, not a taxonomy)

Local storage: append-only event history; SQLite sequence and body.
Context blocks: host-prepared input records, not complete observations.
Finish: recorded visible response, not verified external consequence.
Abort: reported interruption, external effect unknown.
Selected packet or graph: historical view, not source mutation.
Reported sequence: optional ordered observations/representations;
    order is participant-reported rather than instrumented cognition.
Evidence links: checked references, not proof of semantic warrant.
Comparison: manifest delta, not a complete packet or state comparison.
Criterion and purpose: optional declarations, not a sensor or controller.
Original formula: active epistemic scaffold in new v0.6.2 packets;
    no formula is required in new observations.

Sources were examined at the relevant HTML passages or indexed abstracts
during this refactor; this is not a full systematic literature review.
Use the authors' terminology in future academic searches. Do not require
their terms or these correspondences as conditions of evidence capture.

## Decisions and limits

- Changed executable requirement, not merely the README: v0.6 sequences
  accept arbitrary or null form text; observations can stand alone.
- Removed automatically computed return classification from new records.
- Retained local wire labels and historical validation for compatibility.
- No new tables, external packages, mandatory taxonomy, inferred mental
  states, scoring, automatic context injection or controller.
- No governing Environment or Temporal Notepad owner changes. The exact
  pinned kernel remains for compatibility; this candidate does not change
  its vocabulary or authorize a project-wide lexical migration.
- This refactors the attached base v0.5 only. The separate relational
  observations candidate is not merged. No live database is migrated.
- No new claim of empirical cognitive benefit, formal mathematical
  equivalence, academic standard compliance, or cross-agent telemetry.
- Predecessor checksum validation, historical fixtures and test execution
  are reported in CANDIDATE_TEST_RESULTS.txt. Older logs are historical.
