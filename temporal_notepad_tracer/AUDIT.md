# Distribution audit

## Offline retest of c3-repairs-140-c4

Run the existing groups separately from the added controls.
Run `python3 -B -m unittest -v test_repair140 test_140_controls` from
the extracted root. Standard output contains synthetic observations.
Run `python3 -B -m unittest -v test_140_c2` separately for optional
time, portable identity, scope, retry and reopened state.
Run `python3 -B -m unittest -v test_140_c3` for conflicting reply IDs,
both event orders, already returned receipts and historical ambiguity.
Run `python3 -B -m unittest -v test_140_c4` for bound portable denials,
malformed controls, recovery and distribution identity. The verification
archive includes both core orders and the actual R3 compatibility path.
After restoring a disposable snapshot, rerun the four added suites above
from the restored root. Compare every packaged file with its original
digest and check `snapshot/metadata.json` for `c3-repairs-140-c4`. A
regenerated manifest alone can conceal an omitted test.

Compare the same reply ID on two preparations against two distinct IDs.
Check each original envelope, the alternate receipt ID, repeated finish,
current support after reopen and the next preparation. Inspect the stored
declaration as well as the returned status. A conflicting reply must never
authorize a revision or keep. Verify that a later independent review still
works. For synthetic positive coverage and excerpt fixtures, record the
observed reply ID explicitly. The old unmarked variant is tested separately.

C1's badTimeType assertion expected a park. A single malformed optional
clock leaves room, direct parent, ID and text unambiguous. C2 checks one
verified capture, unverified timing and revision 1 in that case.
Duplicate JSON keys, non-finite numbers and invalid required fields
still cannot qualify a reply.
The verification kit supplies the R3 comparator and historical ledger checks.

Positive fixtures now place the reported send after review and before receipt.
Repeat observations keep that instant. A distant future date still exercises
the negative path. Inspect the committed declaration, current support and next
preparation even when readback matches. A dispute can remove support without
removing an installed revision. A later timely keep must have its own support.

## Earlier repair controls

Run `python3 -B -m unittest test_owned_chat_hooks.OccurrenceTest test_local_chat_host.HostTest.test_held_correction_rechecked_before_resume`
and `python3 -B -m unittest discover -s runtime -p test_local_capture.py`.

Run `python3 -B -m unittest -v test_r1_c2_review.CorrectionAdoption` to
check receipt disputes before review, at closure and after adoption.
The transaction test inserts a competing claim from a second connection
after the reply receipt and checks that a concurrent writer is excluded
during qualification. Separate controls exercise independent evidence,
historical replay and later support for an installed revision.

Correction selection and passive coverage now consult the same receipt
authority as the witness report. An independently supplied ID remains in
the denominator when a competing occurrence makes its capture unknown.
The passive meter reads a complete Tracer ledger. Invalid or incomplete
ledger structures yield unknown. Its output omits transcript content.
The v1 diagnostic still accepts its historical excerpt format and checks
for competing claims beyond the excerpt boundary.

Two receipt starts targeting the same preparation make its receipt ambiguous,
even when the second has only an unrelated reply ID. The witness and passive
meter report `unknown`, and the reply cannot qualify a current correction.
A malformed mention on a different preparation does not by itself establish
competing ownership. The receipt resolver is unchanged in R2.

To repeat the restored r11 manual review test, set `TRACER_ARCHIVE_DIR` to
the directory containing the original `Dao-Temporal-Notepad-Tracer-v0.6.13-r11-installation.zip`
and run the local capture tests above. The test verifies the archive digest
before running the original installer, backup, restore and continuation in
temporary directories. If the directory is unset, this integration test skips.

A conflict can withhold a new correction even when the original event
and quote remain readable. Use `packet --turn N` for the historical view
and `raw-event --seq N` for the original record. A pending packet checks
current correction eligibility. A dispute leaves the original data intact.
Do not resubmit a held request as a new send to bypass a dispute.

See the [local capture procedure](runtime/LOCAL_CAPTURE_PROCEDURE.md) for
review inputs, exact closure binding and recovery. The synthetic controls
exercise reported evidence and local publication only.

## Reproduce

Run from the extracted folder:

```sh
python3 -B -m unittest discover -s runtime
(cd runtime/integrations/capture_baseline && python3 -B -m unittest)
(cd runtime/integrations/pre_reply && python3 -B -m unittest)
```

The end-to-end fixture checks a witnessed turn with no criterion, a settled capture gap, an absent off-turn ID, a wrong criterion ID, a stale revision with the same ID, a valid correction pair, and closure at the exact prepared view. Wrong-scope attempts leave the ledger byte-for-byte unchanged. Replay verifies the source pair, not that a correction improved a decision.

## Catalog record

`pre-reply/v2`: `cards[KEY]` holds `criterion` with `id`, `revision` and `declaration_event_ref` copied from the intended view, plus `mistake` and `correction` records. Each record contains `finish_event`, `role`, exact message `id`, and an exact substring `quote`. The mistake is an assistant reply with a matching visible-reply receipt; the correction is a later user request. No catalog is supplied. The older v1 standalone reader is a diagnostic only; it does not bind to a criterion and is not a kernel input.

## Boundaries and provenance

- Source baseline: the verified r10 local runtime through turn 650, plus the private-main capture baseline and pre-reply candidates. Core methods are consolidated with compatible bridges in one tree. The capture witness is still a fixture unless an authorized independent host supplies events.
- Legacy raw events remain untouched and readable. Compatibility checks validate historical gate and projection records without emitting their prose in a new view. No old ledger, transcript, private catalog, relay records, or historical prose bundle is shipped. Archived research and packaging provenance remain on the predecessor, rather than being rewritten as active requirements.
- The evidence proves the software path, not improved judgment or use in provider inference. The earlier candidate is on both main branches. This follow-up is staged for audit; publishing source is not a live migration.

## What evidence to inspect

Use actual ordinary-work cases. Read back capture, review, applied criterion and timing independently; use the local action list for missing and reported comparisons. Inspect the concrete difference between what was asked and what was answered. If capture receipts improve while the same correction still has to be repeated, investigate whether the proxy displaced the objective. Neither missing records nor a proxy-outcome divergence alone establishes a causal Goodhart effect. Do not collapse these observations into one score.

## Package verification versus repository verification

Record the SHA-256 of the exact downloaded ZIP before extraction (`sha256sum PACKAGE.zip`) with test results. Do not reuse results for a different archive with a similar name. Record original behavior and any local workaround separately.

From the standalone package, run `python3 -B -m unittest -v test_package_first_run test_workspace_baseline test_local_chat_host test_owned_chat_hooks test_capture_window test_token_accounting` in addition to the runtime and integration suites above. The first-run test removes executable permissions from an isolated copy, installs it, then checks the installed launcher and local host. Checkout-only `tests/test_project_layout.py` requires the full repository and predecessor archive; it is not a standalone ZIP release check.

The standalone launcher intentionally does not include relay access. It had no bundled relay reader or documented standalone relay workflow. Older relay tools and separate handoff/stewardship candidates are not replaced by this package.
