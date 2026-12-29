# Tracer hooks for an application-owned chat handler

This candidate uses three lifecycle points: witness the accepted request ID, retrieve a verified correction before generation, and close only from an independently read visible reply. It does not add a Dot or provider hook.

Install into a new directory. Give one serial handler a dedicated initialized Tracer ledger and a separate private witness directory. Do not point it at the live Dot's database. A local ledger uses the legacy chat bridge event names for compatibility; those names do not prove a provider or host identity.

```python
from owned_chat_hooks import ChatHooks, VisibleReply

hooks = ChatHooks("state/operational.sqlite", "private-witness",
                  run="owned-chat-1", enabled=True)
# Run once during setup, not for every request:
hooks.initialize_witness()

# In the handler, AFTER its existing authentication and idempotency check:
result = hooks.handle(
    request.id, request.text,
    generate=generate,       # (original text, verified correction or None, projection) -> draft
    with_projection=True,
    send=publish,            # draft -> committed reply ID (called at most once)
    read_visible=read_visible, # ID -> VisibleReply from the host store, not the draft
    continue_ref=criterion_ref,
    catalog=private_catalog, key=selected_key,
    require_correction=True,  # only when this action depends on the correction
)
coverage = hooks.report()
```

Pass `projection["active_gate"]["instruction"]` and applicable evidence to the
decision maker before generating. With the two-argument callback, the first
argument contains the review instruction, the explicitly selected governing
criterion as JSON when applicable, and `User request:` followed by a newline
and the original text. Declarations and continuations are checked against
the committed pending packet before either callback runs. A missing or
misbound required projection holds before generation and send. Select the
governing declaration explicitly when using a criterion-scoped correction.
Ordinary capture-only calls need no declaration. Choose `with_projection=True`
when the first argument must stay byte-exact. Both forms record the original
request unchanged. These callbacks do not implement the local host publication
protocol or establish that review occurred.

With `with_projection=True`, read `projection["criterion_selection"]["mode"]`.
The handler verifies the pending packet and requested mode before generation.
`DECLARED` and `EXPLICIT_CONTINUATION` carry the selected criterion, identity
and provenance. For `CAPTURE_ONLY`, the delivery copy has status `CAPTURE_ONLY`
and sets those three fields to null. The gate is still present. The stored
preparation retains the historical declaration for recovery. Changes to the
callback's copy do not change the preparation passed to admission.

Every admitted request invokes the hooks before generation, including ordinary chat. Omit the catalog, key and criterion only when none governs; do not omit the invocation. The direct hook is a capture integration, not the local host acknowledgment protocol. A withheld or failed capture is not proof of a bad answer. If a selected correction cannot be verified, the ordinary handler can proceed without it; a correction-dependent handler returns `HELD` before generation or send. If readback is absent or belongs to a different request, the witness remains pending. Use host recovery rather than sending again. After an unknown send or interruption, do not infer delivery, retry, or settle from elapsed time. Actual visible bytes, not draft bytes, are captured. A retrieved correction is evidence supplied to the generator, not proof it was used.

The direct hook witness stores IDs and settled status. The [local host](LOCAL_CHAT_HOST.md) also stores private backend stdout and held drafts in that database. A generator can raise `OutputBlocked` before send when it has no eligible draft. The hook attempts an abort and checks committed closure for that exact request, preparation and turn before settling. A confirmed rejection before preparation can settle. A preparation with uncertain closure or an uncertain send stays pending. The Tracer ledger stores the request and observed reply. False capture configuration is rejected. Unavailable witness or preparation holds before generation and publication. This reference uses one serial worker per ledger. The application owns authentication, durable send idempotency, restart reconciliation and retention. Do not use an untrusted client payload as the visible reply source.

Verify in the extracted or newly installed folder: `python3 -B -m unittest -v test_owned_chat_hooks`.
