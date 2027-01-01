# Prepare, compare, close

Read `criterion_projection.active_gate.instruction` before deciding, including
on capture-only turns. Compare the proposed action to the actual purpose and
constraints even when it satisfies the criterion. Recover evidence that could
change the judgment and apply warranted corrections before commitment. The
[readable copy](ACTIVE_GATE.txt) matches the current runtime instruction.
This field is current guidance for the reader. Its appearance on a historical
projection says nothing about original delivery. Use the raw event for the
original record. Preserve any distinct observation of acknowledgment, review,
correction, attempted publication and observed outcome.

1. **Prepare.** Start from the actual request. Declare what warrants the next decision or carry forward its exact identified revision. Select prior evidence only if it can change that decision. Use `--projection-source SEQ[:BLOCK_ID]`; select a closure note explicitly with `SEQ:@note`. A correction catalog must match the criterion ID, revision, and exact source.
2. **Compare before a consequential reply or action.** Record the criterion actually answered by the proposed and selected response, the source in the prepared view, and the disposition with its reason. If a material distinction remains unresolved, hold the dependent action and record why. Same/different is reviewer-reported, not a semantic verdict. Routine capture needs no new ceremony.
3. **Close.** Preserve the actual reply or action. Read back capture, reviewed-text match, criterion comparison, and timing separately. A started action is not a verified result. Missing comparison stays unassessed; missing or late host timing is not proof of pre-send review. A criterion declared at closure cannot justify an earlier action.

When a revision cites a correction excerpt, the bridge checks its supporting
receipt again in the closure transaction. A dispute preserves the observed
reply and historical review, records `INSUFFICIENT_EVIDENCE` and leaves the
prior criterion in force. A matched reply alone cannot establish adoption.
Check the declaration and decision in the finish event.

A later dispute leaves an installed revision in place. Check current state,
resume or the current packet for `REVIEW_PROVENANCE_UNRESOLVED`. Historical
packets retain the evidence boundary of their preparation. A qualified keep
of the exact revision can supply a new support reference. Each cited excerpt
must still qualify. An independently selected source can support a revision
or keep even when an unused correction on the same preparation is disputed.

A prior note is recoverable, not automatically exposed. Supplied inputs are not relevance decisions. Preserve original source bytes and never infer source absence from a partial view. Capture does not need a criterion; it does not establish one.

## Receipt timing for a revision or later keep

Use the unique receipt for this preparation, turn, request, reply ID and
body. Scoped preparations also require the original room and direct parent.
The serialized bridge records its observed reply ID at closure. Inspect
the original event for historical fields. Do not infer a missing room.

Require comparable timezone-aware instants and causal event order.
Preparation <= completed review < reported host send <= first bound receipt
start <= returned result <= closure. Capture-window grace applies only to
coverage. It cannot qualify review. Read `review_timing` and
`review_timing_reason` separately from visible capture. A late retry cannot
supply an absent original clock. Missing, inconsistent or disputed support
leaves a proposed revision uninstalled. A recorded revision remains installed
if its current support becomes REVIEW_PROVENANCE_UNRESOLVED. Check the
support_ref of a CURRENT_KEEP_REPORTED disposition against that keep's own
occurrence. Its timing cannot be borrowed from a different reply.

## A later observation can dispute an earlier reply

The ledger uses the existing reply ID namespace across preparations.
Both receipt starts and structurally bound observed finishes can contradict
a claim. Only the receipt path can confer credit. Check both preparation
references on an ambiguous readback. A conflict can remove current support
in either order. It preserves the installed revision, prior events and the
earlier view at its own cutoff. A new independent keep needs its own ID.

A historical finish without an observed ID cannot establish a unique
readback, a correction receipt, coverage or a new keep. For an already
installed revision, HISTORICAL_REVISION distinguishes the old receipt
chain from verified capture. Current support for that revision still
requires the corresponding review, exact declaration, valid sources,
chronology and no competing claim. No observed ID is added to history.
