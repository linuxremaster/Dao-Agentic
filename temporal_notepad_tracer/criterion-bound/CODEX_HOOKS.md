# Codex capture adapter

Review and merge `codex-hooks.example.json` into the intended project's `.codex/hooks.json` rather than replacing an existing file. Set executable paths to this bundle. The adapter is not installed globally.

- UserPromptSubmit records the prompt under its session and turn IDs; Stop captures the latest reply; Interrupt records the interruption. No automatic source injection, approval, pre-send interception, or verification of UI display.
- Session databases remain private under `state/codex/`. Read a view with `TRACER_DB=/path/session.sqlite ./tracer packet --turn N`.
- Dot review commands are in the [chat bridge guide](runtime/integrations/chat_feedback/README.md), and the [decision procedure](runtime/CRITERION_PROJECTION.md) is shared.
