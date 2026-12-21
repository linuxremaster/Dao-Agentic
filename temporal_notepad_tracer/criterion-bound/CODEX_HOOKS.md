# Use the Tracer at Codex turn boundaries

This Python hook is an adapter for an existing Codex client, not a copy of the
Codex agent. It uses the existing Tracer writer and Python standard library.

Place the supplied hook config in the intended Codex project's
`.codex/hooks.json` only after reviewing and trusting it. Do not overwrite
an existing config: merge the event entries if one is already present.
Set the command paths to the absolute location of `codex_feedback_hook.py`
in this extracted distribution. The config example is not installed globally.
See https://learn.chatgpt.com/docs/hooks.

- UserPromptSubmit saves the actual prompt under its Codex session and turn IDs.
- Stop saves the latest assistant message supplied by Codex. Interrupt records
  an interruption without inventing a reply. Conflicts are surfaced as gaps.
- These hooks never approve a permission, grade a reply, or ask Codex to continue.
  They capture no tool calls or transcript files. Codex sends the last assistant
  message at Stop, not independent evidence that a UI displayed it.
- Native Codex session databases are private under `state/codex/`. No previous
  text is injected automatically. Recover an exact event only when it is needed
  for a later decision, using `TRACER_DB=/absolute/path/to/session.sqlite bash tracer event --seq EVENT`.

For this Dot chat, the same Python entry point can be called manually with
`--mode dot-before --request request.json --criterion 'CURRENT TASK'` and an
optional `--recover FINISH_EVENT`, then
`--mode dot-after --turn TURN --request-id REQUEST_ID --reply reply.json`.
The Dot bridge expects actual ChatGPT message readbacks and reuses the
message-ID binding from the sandbox. It does not install a native Dot hook.
