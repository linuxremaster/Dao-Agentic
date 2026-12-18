# Bounded repairs - 2026-12-17

Scope: the consolidated source/interface findings C01-C07, independently checked
against exact current artifacts before repair. Implementation, documentation and
packaging changes only. The objective, owner semantics, pinned kernel, gate text,
event format, review cadence and private live ledgers are unchanged.

Exact baselines:
- Private main: ab980fe9fb39b7b60495edca57b66b0e7015e78a.
- Public main: 75ef93a4ec49fcf992afe171326e7aa7e14fb4ff.

## Resulting behavior

Shared capture wrapper revision 2 forwards checkpoint stderr for successful
begin/finish calls, preserving separate JSON stdout. Snapshot rejects an occupied
derived readback before backup and uses exclusive private-file creation for the
copy, so a destination appearing after preflight is also rejected. Existing
bytes are not replaced. The copy is local correspondence, not remote retrieval.

The Control Room routing repair retains the complete prior dated body as historical navigation; its live issue readback is checked separately from repository files.

The current clean offline installer is v0.6.13-r9. r8 remains unchanged and
recoverable. The r9 seed equals r8 byte-for-byte; it never substitutes for lost
live history. Core, bridge, handoff, historical replay and source-recovery routes
remain available. The core object/string API is documented for callers that can
avoid temporary CLI transport without losing retained evidence.

Private Retrieval Live implementation 0.3.2 corrects a stale active derivative,
validates exposure limits before side effects, and distinguishes manifest-active
corpus excerpts from exact bound owner sources. Its explicit refresh preserves
historical source/note bytes and prior manifest selection on failed imports.
Details and private source bindings remain in the private verification companion.
The integrated bundle stays private under its existing distribution boundary.

Incremental repairs were selected because the failures are localized.
Reconstruction or broad ablation would add migration/verification burden without
evidence that it preserves the required behavior better.

## Verification

- 28/28 private retrieval methods pass, including the prior source-class/budget
  regressions, invalid-limit rejection, generated exact-owner routes, corrected
  context activation, preservation of old deposits/notes/custom membership,
  idempotent refresh and failed-refresh manifest preservation.
- 5/5 capture-wrapper methods pass: success/failure stderr, real wrapper argument
  paths with process fixtures, exact private exclusive copy, occupied path and
  dangling-symlink preflight.
- 5/5 current handoff methods pass, including null/empty/exact notes, abort/pending
  recovery, constraint provenance, read-only modes and cache-safe entry points.
- r8 installation tests remain retained and were rerun unchanged: 2/2 pass.
- 3/3 r9 installation methods pass and exercise clean install, local actions/draft capture,
  pending snapshot/exact restore, bridge closure, milestone stderr, occupied
  readback refusal and successful wrapper snapshot/restore.
- The r8-to-r9 portable source patch was applied forward and reverse against
  exact endpoint filesets. Its own creation and outer inventory are covered by
  the whole repository publication delta, avoiding a self-referential patch.
- Whole per-repository affected-file Git deltas, including binary archive
  creation, are verified forward and reverse before publication. Root inventories
  cover complete resulting tracked filesets except themselves.
- Required changed sources and tree entries are read back in both distributions
  before reporting publication complete. This document alone is not that receipt.

## Preservation, distribution and limits

The archived installer and exact prior context remain recoverable. No audit,
historical diff, existing archive or live record is silently cleaned. The shared
wrapper, tests, r9 installer, routing and this record belong in both repositories.
Private corpus/provenance and private-only runtime tests remain private; public
supporting observations are generic mechanical outcomes, not raw captures.

No full historical replay suite, actual existing-ledger upgrade, production
corpus refresh, concurrent-writer/crash assay, remote archive authentication,
behavioral gate/cadence ablation or cognitive-effect validation was performed.
No independent remote durability or judgment-improvement claim follows.

## Exact distribution endpoint

r9 archive SHA-256: cf4fb7027a623e79211c6d91e57e604c22e932da1e405624de0cb01120beb10b

r9 bytes: 140901; archive members: 40; outer inventory entries: 39; runtime inventory entries: 31.

The exact r8 archive remains at e504526eee121f68c0c7d71af7c7011c5a86842f70898dea4963c21ae9f0d808.
