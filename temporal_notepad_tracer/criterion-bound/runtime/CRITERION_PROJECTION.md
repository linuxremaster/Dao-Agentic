# Prepared evidence

Declare or continue the criterion before preparing a turn. The kernel resolves the exact governing declaration, then builds a view from current inputs and explicitly selected historical evidence. The default does not copy unrelated history into that view. Finish and abort reference the same preparation. A late criterion declaration governs only subsequent work.

- `--projection-source SEQ[:BLOCK_ID]`: recover an exact historical source when it can change the next action. Repeat as needed.
- `--correction-catalog FILE --correction-key NAME`: resolve a reviewed pair of exact excerpts. The card must name the governing ID, revision, and declaration event. A stale, wrong-scope, or unverifiable card is not exposed; retry without the card or with appropriate evidence.
- `packet --turn N`: inspect the result. `projection-audit`: distinguish bound, unbound, and missing criteria without guessing.
- Historic events replay unchanged. Historical prose is not emitted in a newly prepared view. Use `raw-event` to inspect the exact original body when auditing.

Do not infer source absence from a partial view. Recover additional source if it would change the decision. A correct readback does not establish which evidence a model used.
