# Codex capture adapter

Review and merge `codex-hooks.example.json` into the intended project's `.codex/hooks.json` rather than replacing an existing file. Set executable paths to this bundle. The adapter is not installed globally.

- UserPromptSubmit records the prompt under its session and turn IDs; Stop captures the latest reply; Interrupt records the interruption. The submit hook emits the current review instruction in `hookSpecificOutput.additionalContext` for its pending turn. It does not inject historical prose or echo the prompt. Stop and Interrupt are capture events. Check host support and forwarding separately. No approval, pre-send interception or verification of UI display is implied.
- Session databases remain private under `state/codex/`. Read a view with `TRACER_DB=/path/session.sqlite ./tracer packet --turn N`.
- Explicit `--criterion` and `--continue-criterion` selections include the prepared criterion with the gate. The hook emits context to the client. It cannot enforce forwarding or control the client's generation.
- Dot review commands are in the [chat bridge guide](runtime/integrations/chat_feedback/README.md), and the [decision procedure](runtime/CRITERION_PROJECTION.md) is shared.
