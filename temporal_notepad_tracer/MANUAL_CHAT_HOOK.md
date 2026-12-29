# Manual Dot capture entry: mandatory on invocation

The wrapper automates preparation, closure and exact receipt verification when invoked. It does not call the model, send a reply, fetch Dot history, or receive a native turn event. The caller must supply request and visible reply JSON obtained independently from the host. Do not use draft text or a success acknowledgment as readback. Keep the ticket private: it contains the prepared view.

For every admitted turn using this path, run before composing the reply. Do not classify chat, materiality, or expected review need before deciding whether to invoke it:

```sh
umask 077
python3 -B manual_chat_hook.py before --request request.json > ticket.json
# Read view.criterion_projection.active_gate.instruction and the relevant prepared evidence before acting.
# After the host has sent the reply, fetch its actual visible message JSON:
python3 -B manual_chat_hook.py after --ticket ticket.json --reply visible-reply.json
```

Every new preparation requires capture. `--automation on` remains compatible; `--automation off` and legacy environment value off are rejected rather than treated as successful invocation. If a prepared turn cannot be finished, `abort --ticket ticket.json` records a discontinuation rather than inventing a receipt. Historic off tickets are not new preparations. Run serially per ledger. Substantive review is conditional on the actual gate result; the invocation is not conditional. `MATCH` verifies the receipt, not judgment or comprehensive coverage.

For host-verified pairing, send a direct reply to the request, then fetch the host record. The hook checks `reply_to_id` against the prepared request ID before any receipt or closure write. A top-level reply without a parent, a reply to a different message, a missing or unreadable reply, or a matching thread root alone does not close as captured. The default `after` parks an open preparation, returns `PARKED_UNRESOLVED` with its reason, and exits 2. This frees the serial ledger for the next capture without inventing a reply. Add `--keep-open` only when deliberately waiting for exact host evidence; it returns `PAIRING_UNRESOLVED` and exits 2. The caller must not invent or normalize a parent into a match. This is evidence from the host's readback, not an automatic Dot trigger.

Exit 0 alone is not evidence of capture: check `MATCH` or the separately labeled recovery result. Keep the ticket across a parked turn. If the caller crashes before `after`, there is no timeout or native hook to park automatically; run `park` explicitly.

For strict Dot pairing, supply the host readback envelope for both messages: the host-provided `room_id` and the untouched `message` object. Missing room scope is unverified. Never attach a reply by thread root or timestamp proximity.

## Recover an unresolved reply

If the turn is still open and its exact host reply becomes available, run `recover --ticket ticket.json --reply visible-reply.json`. It verifies the direct parent and can finish the original open turn without resending. If the reply is unavailable and capture needs to continue, run `park --ticket ticket.json`. This records a distinct parked abort, not a successful finish, and frees the serial ledger for a new turn. Keep the private ticket. Later `recover` records the exact verified reply as retrospective evidence linked to the parked preparation and abort. It does not reopen history, rewrite the abort, count as a live receipt, or imply pre-send review. Repeating the same recovery is safe; conflicting evidence is rejected. Neither command sends a message or automatically parks a turn.

New tickets verify the exact ledger event prefix through preparation, independent of location. For an older ticket, while its original ledger is still accessible, run `manual_chat_hook.py --db TARGET migrate-ticket --ticket OLD --source-db ORIGINAL` and save the returned ticket privately. It checks both ledgers against the exact original preparation. Without the original source, a legacy ticket cannot be safely migrated by editing its path alone.

If the original folder is gone, `migrate-ticket --source-snapshot EXTRACTED_ORIGINAL_SNAPSHOT` can use a trusted snapshot whose inventory verifies and includes the exact legacy ticket, original source identity, and matching preparation bytes. It will not migrate from a ticket alone.

A setup or operation summary is not a literal visible chat reply. Preserve
such summaries as separate operation evidence or context-source blocks; do
not manufacture a visible-reply JSON envelope from a summary. If exact host
readback is unavailable, leave the reply unresolved or park it. The manual
bridge checks supplied host evidence; it cannot independently obtain the
native chat event or distinguish a fabricated host envelope from authentic
readback. Native Dot/MCP automatic capture remains unconfigured.
