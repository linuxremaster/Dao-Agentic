# R2/R5a C2 publication - 2026-12-28

The accepted [criterion-bound source](../criterion-bound/) is
`r2-r5a-output-integrity-c2`. Stable v0.6.13-r11, the ACTIVE GATE prompt and
existing installations remain unchanged. This publication performs no migration.

## Recovery and verification

- [C2 ZIP](../../Temporal-Notepad-Tracer-R2-R5a-C2-20261228.zip) SHA-256 `10281e0df20ef73e60246cdac540e608de575cd272c2cdc7c248b50cee6d0a90`
- C2 Git tree `42b21b45c061de4ab117bf68b93706696d7c5dcd`
- C2 bundle inventory SHA-256 `d8f9cb1d28a1520fa05ca33dfab6c0b2c07ac07172bb8e61667c4e4497f0f2df`
- [Previous R1 C3 ZIP](../../Temporal-Notepad-Tracer-R1-C3-20261227.zip) SHA-256 `6de6547b36b5734815e26ab6eb9028e141cbe20a750b4338af623c4fca4584fc`
- [R1 C3](R1_C3_PUBLICATION.md) Git tree `a8494bb8724a1109682a09e096d0d3a48a464635`
- [C3 to C2 patch](R1_C3_TO_R2_R5A_C2.patch) SHA-256 `9fe8d384f3668c5c1ed528208b7cb21360d1038d9ece09d60c560e967207761c`

Apply the patch with `git apply` inside the extracted C3
`temporal_notepad_tracer/` directory. Use `git apply -R` in the corresponding
C2 directory to restore C3. Both directions reproduced the listed Git trees
and all 67 files, including the executable launcher. Nine files changed.
The [manifest](../../manifest.json) identifies each repository's predecessor.
C1 was an intermediate review build. The independent C1 to C2 review covered
eight changed files. The archive and source retain the accepted bytes,
including earlier package identifiers and historical review notes.

## Observed behavior

- With abort insertion blocked, the witness stayed pending. After the fault
  cleared, restart closed the interrupted turn and allowed an unrelated
  request. Invalid reply text stayed unpublished. A unique draft with
  duplicate acknowledgments survived the interruption and required review.
  Repeating the review returned the same reply ID with one backend call
  and zero timely capture credit for the retrospective result.
- In a structurally unambiguous envelope, invalid optional usage earned no
  provider credit. A valid `NOT_NEEDED` acknowledgment allowed one publication
  when the other checks passed. `NEEDED` held the draft. Duplicate JSON keys
  anywhere blocked publication. Conflicting reply fields yielded no selection.
- Committed output without a verified hold and uncertain publication attempts
  stayed blocked on retry. Preserve the original evidence and reconcile an
  uncertain attempt before any resend. A hard exit before evidence commitment
  can still lose uncommitted bytes.

**Before migrating a C1 workspace**, reconcile any witness already marked
settled against an open ledger turn. C2 prevents the observed new failure
but leaves existing contradictions and prior review requirements intact.

## Reproduction scope

Run in a fresh copy of the extracted package directory, outside any live host.

```sh
python3 -B -m unittest -v test_package_first_run test_workspace_baseline test_local_chat_host test_owned_chat_hooks test_capture_window test_token_accounting test_r1_authority test_r1_corrections test_r1_c2_review
python3 -B -m unittest discover -s runtime -v
(cd runtime/integrations/capture_baseline && python3 -B -m unittest -v)
(cd runtime/integrations/pre_reply && python3 -B -m unittest -v)
```

The supplied runs recorded 114 host/package, 36 runtime, 19 capture and 10
pre-reply passes. Independent local execution passed 177 cases and skipped
two optional tokenizer checks for unavailable offline fixtures. These local
observations establish no effect on real-world judgment, operator workload
or external delivery. Private review packages, raw logs and coordination
records stay outside the distribution. The recorded runs therefore cannot
be independently reconstructed from public logs alone.
