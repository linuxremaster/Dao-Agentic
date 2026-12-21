# Run Tracer hooks in a local chat host

Linux, Python 3.11+, no service credentials. The host commits published replies to one SQLite store, keeps the witness in another and uses the Tracer ledger for criterion-linked history. Only run backend commands you trust: they receive request text and any verified correction. Nothing is installed into Dot or sent to a model by default.

From the extracted or newly installed folder:

```sh
python3 -B local_chat_host.py --workspace ./new-workspace init
python3 -B local_chat_host.py --workspace ./new-workspace send \
  --id first --text "Summarize the next step." \
  --criterion "State only the next verified step" \
  --backend python3 -c 'import json,sys; print(json.load(sys.stdin)["text"], end="")'
python3 -B local_chat_host.py --workspace ./new-workspace read --id first
python3 -B local_chat_host.py --workspace ./new-workspace report
```

Replace the echo command with a model adapter. The backend reads one JSON object on stdin with `text` and `correction` (verified card or null) and writes only the reply on stdout. Put `--backend` last. For an authorized handoff, pass `--continue-ref REF --catalog FILE --key KEY`; add `--require-correction` if the turn depends on that correction. See the audit guide for card format. A catalog is not generated silently. No private catalog or transcripts are packaged.

The workspace serializes local writers. Reusing a published ID returns the committed reply without invoking the backend again; use unique IDs per accepted host request. After interruption, inspect `read`, then `report`; a visible reply is not a guarantee of a Tracer receipt. A witnessed but uncommitted ID may need operator reconciliation; this host does not resend automatically. With `--off`, the application still stores its visible reply but makes no new Tracer or witness record. Witness `gap` means no matching capture after settlement, not necessarily that the application published a reply.

## Toggle capture automation without toggling enforcement

- Default: `python3 -B local_chat_host.py --workspace ./new-workspace automation status`.
  Use `automation off` or `automation on` to change the workspace default.
- One turn: add `--automation on` or `--automation off` to `send`, before `--backend`.
  The workspace default applies again after that turn. The old `--off` spelling still works.
- Off skips witness capture, correction lookup and Tracer readback for that turn.
  The witness tracks on/off transitions without storing off-turn IDs, counts or text.
  The hosting application's own visible reply store still operates.
- A turn marked `--require-correction` cannot publish with automation off or unavailable.
  With automation on and no configured requirement, ordinary turns do not block on a correction.
  If the witness is unavailable, ordinary chat may continue with capture marked unknown.
- Status distinguishes the configured default from the last recorded effective mode.
  If interrupted during an override, the next send reapplies the default before handling a new turn.
  These are controls for the dedicated local host, not global Dot settings.

## Reproduce the handoff

```sh
python3 -B -m unittest -v test_local_chat_host
```

The test uses separate handler processes and two deterministic backend programs. The second gets an exact source-linked correction before generation despite receiving only a fresh request. It commits the corrected answer to the actual host database; an independent CLI read confirms the visible reply and the Tracer receipt matches. The test also checks an invalid correction is held, duplicate submission does not call the backend again, and capture-off creates no witness ID. This verifies the local path, not reasoning quality across real models or performance at swarm scale. This is one local, authorized workspace, not a shared service or a design for thousands of direct SQLite writers.
