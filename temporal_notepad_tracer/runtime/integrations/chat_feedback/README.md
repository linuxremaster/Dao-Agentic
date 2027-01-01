# Chat capture and review

From the distribution root use `./tracer chat-begin --request JSON --criterion TEXT`, `--continue-criterion EVENT`, or `--capture-only`. Capture-only does not release an existing criterion. See the [decision procedure](../../CRITERION_PROJECTION.md).

For a consequential Dot reply, use `python -B codex_feedback_hook.py --mode dot-propose --turn N --request-id ID --candidate FILE`. Before sending, use mode `dot-review` with the same turn/request plus `--selected FILE --disposition keep|restore|revise|hold --source-event SEQ --source-block ID --basis TEXT`. Record the criterion actually answered with `--proposed-criterion TEXT --proposed-relationship same|different` and the corresponding `--selected-criterion` / `--selected-relationship`. Omit a pair if unassessed. A hold can send a blocker, not the held action.

After sending, use `./tracer chat-finish --turn N --request-id ID --reply JSON` and `./tracer chat-readback --reply JSON`. The root bridge reads `sent_at` when supplied by the host. A matched receipt without it leaves timing unverified. The portable bridge is capture-only. JSON requests/replies use `channel: chatgpt`, `author: user` or `aeon`, `message_id`, and `content.text`. Keep records and catalogs private.

Use unambiguous UTF-8 JSON throughout. A room envelope must carry room_id
with its message. Use the original room and direct reply_to_id on the
visible reply. Bare records in the direct bridge establish no room.
A runtime without preparation binding cannot open a scoped request.
A receipt match alone does not establish review timing or adoption.
See [timing and support](../../CRITERION_PROJECTION.md).

The portable adapter remains capture-only. With a capable core it checks
the actual reply ID and clock inside serialized closure and records the
observed ID. It cannot install a revision. A timely keep for the same
occurrence can support an existing revision. A different ID cannot supply
that support even if text and send instant match. Inspect the returned
receipt status, committed decision and current support separately.

A core lacking serialized identity binding can preserve the text and a
diagnostic, leaving the occurrence unverified. Old decisions explicitly
reporting an identity conflict or no bound closure cannot by themselves
identify the observed reply. Preserve the original events.

## When one reply ID appears on two preparations

A recorded finish can contradict an occurrence even if its own receipt
named another ID. A finish alone supplies no receipt or host clock.
Standalone lookup returns AMBIGUOUS with candidate preparation and
finish references when both visible records compete. Inspect the original
envelopes and the corresponding raw events. A retry targeted at one of
those recorded finishes returns CAPTURED_UNVERIFIED. Do not resend.

For a historical closure without an observed ID, identical text cannot
establish which reply was seen. A receipt may remain visible while
identity and timing credit are withheld. An ambiguous historical reply
may have been genuine. Preserve both the ledger and any independent host
evidence. No reader can reconstruct an unrecorded ID from those events alone.

## Portable closures written with an older core

A legacy adapter decision named PORTABLE_CLOSURE_IDENTITY_UNVERIFIED
can preserve a competing ID. The reader checks the single denial, the
exact request reference and its resolved source at closure, the preparation
and turn, and the single JSON identity field. An unrelated rationale or
unbound reference cannot dispute another request. A valid denial can
withhold unique credit. It cannot confirm capture or send time.

Inspect `portable_denial_refs` when present and retrieve the original
events and retained input bytes. With conflicting candidates inspect both
preparations. A missing or unusable ID remains unknown. Do not infer
delivery, repair the evidence in place or resend a reply.
