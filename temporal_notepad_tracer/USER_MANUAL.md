# Temporal Notepad Tracer: Operations User Manual

## Start here

Check [checkpoint status](START_HERE.md#checkpoint-on-entry-and-after-closure)
on entry, including after restore or r11 continuation. Follow the installed
[checkpoint instructions](runtime/integrations/recovery_checkpoint/AGENTS.md)
and [command guide](runtime/integrations/recovery_checkpoint/README.md) for
each due ten-closure milestone. Use the ledger and receipt directory for the
same run. Receipts and evidence stay private.

**Choose the local chat host for your first run.** It exercises the hooks from request through visible reply without accounts, API keys, or a model. Once that works, connect a backend you trust. This guide assumes Linux, Python 3.11+, Bash, and `unzip`. Use a private folder you control.

| What you want | Use | What runs automatically |
|---|---|---|
| Try Tracer and verify your first turn | Local chat host | Request witness, gate acknowledgment prompt, optional correction lookup, publish, readback, and evidence index |
| Capture a turn from an existing Dot chat | Manual Dot bridge | Preparation and readback checks **after you invoke the bridge**. It cannot fetch messages or intercept Dot turns itself. |
| Trace a shell operation | Local command wrapper | Captures the command and result when you run it through the wrapper. See [local capture](runtime/LOCAL_CAPTURE_PROCEDURE.md). |
| Use Codex lifecycle events | Codex adapter | Only where your Codex host is configured to emit the supported events. See [Codex hooks](CODEX_HOOKS.md). |

Read [current review and historical recovery](START_HERE.md) before continuing a run. The local host supplies the current review instruction and asks for an [ACTIVE GATE acknowledgment](LOCAL_CHAT_HOST.md#per-turn-active-gate-acknowledgment) before each backend reply. It does not run the gate itself.

Tracer keeps the full record recoverable and selects evidence relevant to the decision at hand. It is not a controller by default. A matching receipt verifies recorded evidence, not the quality of the answer, whether a model used a correction, or whether every turn was captured.

## 1. Install offline

Unzip the **code package** into a new folder. Open a terminal in its extracted `temporal_notepad_tracer` folder. These commands create a sibling install called `tracer-live`. Use a different name if it already exists. Never overwrite a working installation with a fresh seed.

```sh
umask 077
python3 --version
python3 -B install.py install --destination ../tracer-live
cd ../tracer-live
python3 -B install.py inspect --installation .
```

**Expected:** a fresh install reports `events: 1`, `turn: 0`, and `pending: false`. It creates `workspace-expected.json` for the new core ledger and evidence directory. No prior chats, Codex sessions, local hosts, or private catalogs are assumed. If you are restoring existing work, skip fresh install and use §5.

## 2. Verify your first capture

Run from `tracer-live`. This example uses a tiny backend that echoes the input; it does not call an AI service. `../owned-chat` must not exist on the first run. Use a new request ID for each new message.

```sh
python3 -B local_chat_host.py --workspace ../owned-chat init
python3 -B local_chat_host.py --workspace ../owned-chat send \
  --id first --text 'Verify the first capture.' \
  --backend python3 -c 'import json,sys; print(json.dumps({"text":json.load(sys.stdin)["text"],"gate_ack":"NOT_NEEDED"}))'
python3 -B local_chat_host.py --workspace ../owned-chat read --id first
python3 -B local_chat_host.py --workspace ../owned-chat report
python3 -B runtime/integrations/recovery_checkpoint/checkpoint.py --db ../owned-chat/ledger.sqlite --receipts evidence/checkpoint-receipts/owned status
```

After that first capture, the local host has one closure. The core count is
independent. At a due milestone use the [workspace ledger procedure](runtime/integrations/recovery_checkpoint/README.md#workspace-ledgers)
with the same host and receipt directory.

**Expected:** `init` returns `READY`. The send returns `CAPTURED`, the visible text matches, and `evidence_index.steps.readback.status` is `MATCH`. The separate `read` returns `PUBLISHED`; the coverage report lists `first` as `captured`. Sending the same request ID again returns `ALREADY_PUBLISHED` rather than calling the backend again. If the command was interrupted, run `read` and `report` before submitting anything again.

To connect a model, replace the command after `--backend` with a program you trust. Keep `--backend` last. The program reads one JSON object from stdin with `text` and `correction` (a verified source card or null), and returns JSON containing `text` and `gate_ack` on stdout. This acknowledgment is required before an enabled host publishes the reply; see [local chat host](LOCAL_CHAT_HOST.md#per-turn-active-gate-acknowledgment). It receives that content in plain text, so only connect services authorized to see it. The starter host serializes work in one local workspace; it is not a distributed service.

### Mandatory pre-reply loop

```sh
python3 -B local_chat_host.py --workspace ../owned-chat automation status
python3 -B local_chat_host.py --workspace ../owned-chat automation on
```

The owned host initializes with the gate required and has no off toggle.
A legacy workspace already paused will not invoke the backend or publish until
explicitly enabled. `automation off`, `--off`, and `--automation off` are
rejected. The host does not force capture when the mode is unavailable. Stop
using the host if you do not want to run the mandatory loop. Native Dot chat
and the manual bridge have separate operational boundaries.

### Carry a correction forward

Start with a governing criterion (what would make the next action appropriate), not a target like a receipt count. Set `--criterion "Private reviewers only"` on a relevant send. For an authorized correction on a later turn, pass `--continue-ref REF --catalog FILE --key KEY`. `REF` is the exact declaration event reference for the criterion; the catalog card binds that ID and revision to the recorded mistake and correction. See [catalog fields and audit procedure](AUDIT.md). A missing or stale card is not a successful retrieval. Use `--require-correction` only when this turn must hold rather than proceed without the correction. The hook can establish retrieval, not whether the backend acted on the card.

## 3. Capture a turn in an existing Dot

Use a **dedicated initialized ledger**, not the database of another running agent. By default the bridge uses the installation’s `state/operational.sqlite`; an explicit `--db PATH` goes before `before`, `after`, `park`, or `recover`. To avoid mixing up ledgers, use the same database on both calls.

1. **Before answering:** obtain `request.json` from the caller’s authorized host readback. It must be the host envelope with `room_id` and the untouched `message` object. A copied chat bubble is not sufficient.
2. Run preparation. Read the returned view before composing. The ticket is private; it contains the view, not just an ID.

   ```sh
   umask 077
   python3 -B manual_chat_hook.py before --request request.json \
     --criterion 'State the next verified action' > ticket.json
   ```

3. Send the **substantive answer** as a direct reply to the request. Then have the caller fetch the exact visible reply envelope into `visible-reply.json`. Do not supply a draft, a thread-root ID, a nearby reply, or an acceptance acknowledgment in its place.
4. Close and verify the same turn.

   ```sh
   python3 -B manual_chat_hook.py after --ticket ticket.json \
     --request request.json --reply visible-reply.json
   ```

   **Expected:** `status: MATCH`, `request_pairing: HOST_PARENT_MATCH`, and a finish event. Optionally pass `--send-receipt send.json` to index the host acceptance separately. The collector still shows review as not recorded if none occurred.

Invoke preparation on every admitted request, before evaluating whether deeper review is needed. Off configuration is rejected. **This does not install an unattended native Dot hook.** The host or caller still must invoke the bridge before generation. If you cannot obtain the exact host envelopes, use the local host for your first run instead of fabricating them.

## 4. Recover without resending

| What you see | What to do |
|---|---|
| Open ticket and exact reply is available | Run `recover --ticket ticket.json --reply visible-reply.json` with the same host envelope. It can finish the original open turn. |
| Pairing unresolved, next capture needs to proceed | Run `park --ticket ticket.json`. Keep the ticket privately. The turn stays recorded as parked, not successful. |
| A parked turn’s exact reply is found later | Run `recover` with the parked ticket and exact reply. Expect `RECOVERED_RETROSPECTIVELY`, not a live receipt. The original parked record is preserved. |
| No direct parent, wrong room, or only a nearby reply | Keep pairing unresolved. Never resend just to manufacture a receipt, and never fill in a missing parent. |
| Send reports failure but a reply is visible | Keep send outcome, reply-ID agreement, and readback separate. Inspect the source records before acting. |

Keep tickets and source envelopes needed for future recovery under the installation’s private `evidence/` directory if they should travel with the workspace. A current ticket can follow an exact ledger restore to a different folder. Old path-bound tickets need the original database or a verified original snapshot that contains the exact ticket. Migration commands are in [manual chat hooks](MANUAL_CHAT_HOOK.md).

## 5. Make and verify a private workspace backup

Pause writers. In `tracer-live`, choose a private destination **outside** the installation. The example includes the local host from §2. If you never created a local host, omit `--owned ../owned-chat`.

```sh
mkdir -p ../private-backups
python3 -B install.py backup --installation . --workspace --owned ../owned-chat \
  --output ../private-backups/first.zip
```

**Expected:** a new archive and a receipt. `live_plan: ADVANCED` means new verified entries became required; `UNCHANGED` means the plan did not need updating. If enrollment is `UNVERIFIED`, retain the archive and check the archived plan before retrying. If a required store is missing or a writer changed the workspace mid-copy, stop and resolve the reported gap. Don’t make a new, smaller plan just to get a successful backup.

A workspace backup includes the core ledger, selected private evidence, Codex session ledgers present in scope, and the explicitly selected host’s ledger, visible replies, and witness store. A core-only backup omits those extra stores and does not require a workspace plan. Neither backs up a provider’s conversation history or automatically finds tickets outside the chosen evidence directory. A selected host is bound to the original ledger initialization event digest, not its absolute path. A different host is rejected; a restore of the same logical lineage remains usable. An old v1 presence-only owned-host plan requires an explicitly selected new plan with `--output`. This does not authenticate physical hosts or distinguish deliberate clones. For an older known-good install, use `workspace-plan --installation .` to establish the baseline; see [workspace setup and scope](START_HERE.md) for declaring a host or required evidence before backup.

Restore only an archive you trust. Use new directories. The following commands start in `tracer-live`:

```sh
mkdir ../restore-input
unzip -q ../private-backups/first.zip -d ../restore-input
(cd ../restore-input && python3 -B install.py install --resume-snapshot --destination ../restored)
cd ../restored
python3 -B install.py inspect --installation .
python3 -B local_chat_host.py --workspace owned read --id first
python3 -B local_chat_host.py --workspace owned report
```

**Expected:** `workspace_plan: RESTORED`, the original ledger state, and the same `first` reply and coverage. Run the last two commands only if the archive included an owned host. A legacy/core-only restore reports `UNVERIFIED_NOT_CREATED` when it has no workspace plan. A legacy plan that selected a host without identity reports `RESTORED_LEGACY_HOST_UNBOUND`; reselect the intended host explicitly before the next workspace backup. If restore stops on a missing snapshot, check that you ran the installer **from the extracted archive** and included `--resume-snapshot`. Don’t substitute a fresh seed.

A successful local restore is not proof of off-machine durability. Keep a second private copy and verify a restore from that copy before relying on it. Never publish a workspace ZIP, live database, ticket, catalog, or host receipt. The distributable **code ZIP** is separate.

## 6. Audit what happened, not just what got a receipt

Read the [turn collector](TURN_COLLECTOR.md) to inspect preparation, correction, review, send, visible readback, closure, and late recovery independently. A known gap is not proof the agent answered badly; a matching receipt is not proof it answered the right question. The passive coverage report needs an independent set of request IDs. If it cannot see a range or determine its boundary, mark it unknown rather than assuming coverage.

For a handoff, carry forward the governing criterion, the exact correction if it changes the next action, and anything still unresolved. Keep the original records intact. Verify the next agent’s action and its actual result, not just that it received a packet.

See [Token accounting](TOKEN_ACCOUNTING.md) for optional input/output inventory, one-time managed tokenizer setup, offline restoration, compact reports and model-mode comparisons.
