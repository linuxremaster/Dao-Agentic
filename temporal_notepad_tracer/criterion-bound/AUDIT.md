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
