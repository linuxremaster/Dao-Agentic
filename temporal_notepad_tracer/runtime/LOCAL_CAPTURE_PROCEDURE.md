# Local capture

Read the prepared packet before selecting a command. The caller receives the gate through `--packet-out`. The wrapper does not inject instructions into arbitrary subprocesses or certify a prior review. Use the [decision procedure](CRITERION_PROJECTION.md). The wrapper's `begin` writes the prepared packet; `action` records actual subprocess input and result; `finish` closes the turn. `status` and `snapshot` support checkpoint recovery.

For a consequential local action, `action --target-ref EVENT --criterion-observation FILE -- COMMAND ...` records a report immediately before that exact invocation. The JSON binds `criterion` (text answered), `relationship` (`SAME_REPORTED` or `DIFFERENT_REPORTED`), `source` (event/block in the prepared view), and `basis`. Run only the action already warranted; the report grants no authorization. `tracer projection-audit` shows actions with `NOT_RECORDED` separately. The optional manual `review-read` exposes the draft plus exact referenced source; it does not intercept send.

Use the exact `turn` and `begin_ref` returned together by `begin`. Relative database,
receipt and input file paths start in the caller's directory. The action command
still runs from the installation root. If packet export fails after preparation,
recover the pending view with `./tracer packet` on the same database. Do not repeat
the preparation or action to recreate the file.

`review-read --target-ref BEGIN --draft-ref RESULT` reads the pending packet,
draft, current_purpose and purpose_declaration from one ledger snapshot. Check
the declaration against its source_block_id in context and the actual request.
An absent purpose remains null. A participant declaration can be wrong.
The read itself establishes neither inspection nor approval.

Use the pending preparation event even on a restored r11 turn. The reader
checks its exact sequence number in the same read transaction as the draft.
A stored projection must also match its history boundary. An r11 preparation
without a stored projection keeps `PREPARATION_NOT_BOUND`. Its purpose and
source remain readable without assigning a historical criterion identity.

`finish --turn TURN --target-ref BEGIN` checks both identifiers inside the
commit transaction. On mismatch the turn remains open. Recover the current
packet, verify the reply and retry closure with its own preparation reference.
