# Distribution audit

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
