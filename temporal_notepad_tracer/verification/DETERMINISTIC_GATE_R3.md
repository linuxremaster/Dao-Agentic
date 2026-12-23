# Deterministic gate r3 - bounded verification, 2026-12-23

Candidate: criterion-bound-20261223-deterministic-gate-r3.
Exact standalone archive: Temporal-Notepad-Tracer-Deterministic-Gate-20261223-r3.zip
SHA-256: 89d781e9c589055f2c010d70d23cc42a9bf85b9790b838089e03877df8693465.
Predecessor r6 source tree: 84e93f3828ededd648327e4af25c1c419bb0a4b5.
Predecessor archive SHA-256: 7e698aa28c16bceef32462085e70b23cd6a524e7bb1173213f54c47c619ffa4f.
Stable r11 remains unchanged.

Owned host requires an acknowledgment and verified receipt before publication.
NEEDED and MISSING hold the exact draft; resume uses the same request and reviewed
digest. No off toggle: automation off, --off, --automation off and false setters
reject. A legacy paused workspace cannot generate/publish until explicitly enabled.
The wrapper does not itself execute or semantically validate ACTIVE GATE. It does not
intercept a provider's native request path.

Immediate file-to-file [r6-to-r3 patch](DETERMINISTIC_GATE_R6_TO_R3.patch) applied
forward and reversed against the exact endpoints with all 61 package paths preserved.
The r3 archive supplied separately passed 129 distinct tests (64 host/package, 36 core,
19 capture baseline, 10 pre-reply; zero skips) including real-tokenizer and managed
offline restore. Reproduce via the [audit guide](../criterion-bound/AUDIT.md). 
Actual owned-host operation produced a recorded acknowledgment before publication
and matching readback; explicit invocation is not equivalent to native automation.
Private ledger, transcripts, and individual receipt identifiers remain private.
No cognitive-effect claim follows.

[Observed-history reconciliation adapter](../candidates/OBSERVED_HISTORY_RECONCILIATION.md)
is a separate optional source-level distribution. It includes caller-stage duration,
monotonic replay/index and counting/preparation timing on observed records. The three
adapter tests are separate from the exact 129 standalone r3 tests.
