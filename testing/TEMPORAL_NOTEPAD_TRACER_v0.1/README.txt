DAO TEMPORAL NOTEPAD + TRACER v0.1
2026-12-07
Standalone research candidate. Not a replacement for the policy owners.

PURPOSE
  Retain original purpose alongside the currently declared criterion.
  Capture every admitted and completed turn in this local adapter.
  Trace changes in host-prepared context. No reasoning supervisor.

REQUIREMENTS
  Python 3.8+ standard library. No API, packages, or network required.
  One local SQLite database per research run. Keep the DB to resume.

TEST
  python -m unittest -v test_notepad

DEMO (use a new database filename for each run)
  python notepad.py --db demo.db init --purpose "Investigate reasoning continuity"
  python notepad.py --db demo.db begin --context context_1.json --criterion "Verify mechanical operation"
  python notepad.py --db demo.db finish --turn 1 --response response_1.txt
  python notepad.py --db demo.db begin --context context_2.json --criterion "Investigate operational behavior"
  python notepad.py --db demo.db finish --turn 2 --response response_2.txt --release
  python notepad.py --db demo.db view
  python notepad.py --db demo.db history

ORDINARY WORK
  The example files are synthetic. Replace them with real visible context
  and response text. The host supplies an ordered JSON list of blocks with
  stable id, role and content strings. Supply the begin packet to the instance.
  Finish using its actual visible response. On the next begin, the purpose,
  retained criterion, current context, last output reference and trace are
  available again. Full context and responses remain recoverable via history.
  A missing --criterion preserves the last explicitly declared criterion;
  it is a memory record, not a claim that it still governs the task. Use
  --release for explicit null, or --criterion for a justified change.
  No declaration is required. No semantic judgment is inferred by the tool.
  Purpose is fixed within a run by design. A changed original purpose starts
  a new database; retain the old database as provenance if needed.

  Use --no-feedback on begin to withhold the trace while still recording it.
  If interrupted, use packet to recover the pending packet, finish to close
  it, or abort --turn N --reason TEXT to explicitly record failure. Abort
  preserves what was prepared, including the declared criterion, but does
  not claim a completed inference. The trace compares prepared contexts,
  including aborted ones, not actual provider input.

KERNEL (optional for standalone mechanical testing)
  For real Dao testing supply the unchanged existing file at initialization:
  python notepad.py --db dao.db init --purpose "Investigate reasoning continuity" --kernel DAO_ENVIRONMENT_PLUS_NOTEPAD.md
  Exact expected Git blob: 881ef1d3fc7bbd098b6763d88aa7c501b683f4dd
  Public repo: linuxremaster/Dao-Agentic
  policy/DAO_ENVIRONMENT_PLUS_NOTEPAD_v0.1.34_v0.1.16_CONTEXT_PASTE.md
  The file is bundled; mismatched bytes are rejected. The prepared packet
  includes the kernel verbatim. This does not establish provider role priority.

SCOPE
  This is an ablation of the prior inverse harness, not its full gate or
  provenance system. Reuses stable-ID context comparison and SQLite atomic
  transactions. Working-memory event history is separate from the governing
  Notepad's semantic-state mutation interface. The existing kernel is not
  rewritten. No external actions, full semantic gate, signing, or tamper
  resistance. No automatic ChatGPT host hook or hidden-state access.
  Automatic persistence applies only to turns admitted through the adapter.
  Within ChatGPT the adapter calls and packet delivery are manual. Actual
  kernel integration and behavioral effect remain untested. No claim of
  strict platform capture. Database holds plaintext context; keep private.
