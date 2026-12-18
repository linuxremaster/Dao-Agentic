# Reasoning lineage integrity v0.1

**Status:** available experimental, read-only verification utility; not a live semantic authority or a validated cognitive intervention.

```text
r_t = P(X_t, B_t)
r_t ~ K(. | X_t, B_t)
K(. | X_t, B_t) = delta_{P(X_t, B_t)}

b_t = (ref(r_t), ref(X_t), ref(B_t), ref(P), ref(K), ref(b_(t-1)))
ref = (commit, path, SHA256)
```

Here P is a general deterministic mapping, X a richer available source, B a criterion, r the resulting view, and K a probability kernel (point-mass case assumes appropriate measurability). The lineage binds exact declared bytes and prior records using existing Git history. It does not require a blockchain network, consensus, a second persistence store, or an optimization score.

Run `python tools/verify_reasoning_lineage.py --help` for the checkpoint interface and `python -m unittest discover -s tests -p test_reasoning_lineage.py -v` for synthetic fixtures. An independently retained checkpoint and recoverable Git objects are prerequisites. A valid hash chain establishes neither capture completeness nor contemporaneity, truth, criterion fidelity, or intent. A retrospective declaration remains retrospective.

For cross-source observation, apply the same projection primitive under the current discrepancy criterion to available source records, including verification claims. Preserve distinct observations and references rather than compress them to a score. Distinguish missing expected observations, publication versus event times, claims exceeding test scope, and documented contradictions. Do not infer gaming from legitimate criterion revision or a failed test. Unobserved events are not established. Verification success is not an objective in itself.

Repository snapshots can preserve changes, including errors and corrections, separately from the history being observed. Hashes alone are not backups; independent authentication, encryption and scoped access require separate operational provisions. This publication does not deploy a monitor, claim behavioral effectiveness, or add a semantic rule. Private source artifacts, operational configuration, checkpoints, relay history and archival inventories are intentionally excluded. The generic verifier and tests are shared unchanged.
