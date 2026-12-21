# Local capture

Use the [decision procedure](CRITERION_PROJECTION.md). The wrapper's `begin` writes the prepared packet; `action` records actual subprocess input and result; `finish` closes the turn. `status` and `snapshot` support checkpoint recovery.

For a consequential local action, `action --target-ref EVENT --criterion-observation FILE -- COMMAND ...` records a report immediately before that exact invocation. The JSON binds `criterion` (text answered), `relationship` (`SAME_REPORTED` or `DIFFERENT_REPORTED`), `source` (event/block in the prepared view), and `basis`. Run only the action already warranted; the report grants no authorization. `tracer projection-audit` shows actions with `NOT_RECORDED` separately. The optional manual `review-read` exposes the draft plus exact referenced source; it does not intercept send.
