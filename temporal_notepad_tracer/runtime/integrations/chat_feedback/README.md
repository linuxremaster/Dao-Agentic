# Chat capture and review

From the distribution root use `./tracer chat-begin --request JSON --criterion TEXT`, `--continue-criterion EVENT`, or `--capture-only`. Capture-only does not release an existing criterion. See the [decision procedure](../../CRITERION_PROJECTION.md).

For a consequential Dot reply, use `python -B codex_feedback_hook.py --mode dot-propose --turn N --request-id ID --candidate FILE`. Before sending, use mode `dot-review` with the same turn/request plus `--selected FILE --disposition keep|restore|revise|hold --source-event SEQ --source-block ID --basis TEXT`. Record the criterion actually answered with `--proposed-criterion TEXT --proposed-relationship same|different` and the corresponding `--selected-criterion` / `--selected-relationship`. Omit a pair if unassessed. A hold can send a blocker, not the held action.

After sending, use `./tracer chat-finish --turn N --request-id ID --reply JSON` and `./tracer chat-readback --reply JSON`. The root bridge reads `sent_at` when supplied by the host. A matched receipt without it leaves timing unverified. The portable bridge is capture-only. JSON requests/replies use `channel: chatgpt`, `author: user` or `aeon`, `message_id`, and `content.text`. Keep records and catalogs private.
