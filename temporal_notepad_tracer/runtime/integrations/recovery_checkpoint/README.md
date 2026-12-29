# Ten-turn recovery checkpoint (v0.2)

Follow [the active instructions](AGENTS.md). Check status on entry after
restore or r11 continuation, and after each direct closure. The commands below
use the core ledger. For another ledger select its own database and receipt
directory. Never mix receipts between runs.

MPL-2.0. Requires the Tracer v0.6.13 runtime and Python 3.11+ with SQLite. This integration reads the existing event stream; no extra counter table. One closure (finish or abort) counts once. A pending turn does not count. Host turns missing from SQLite cannot be counted. The first due milestone is 10, then 20, etc. The status command reports the latest due milestone until a matching archive receipt covers it.

From the installation root, set the database and receipt directory on each call:

```sh
python -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts status
python -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts run begin --context REQUEST.json --criterion CRITERION
python -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts run finish --turn TURN --response REPLY.txt --next-inference-note NOTE.txt
```

## Workspace ledgers

Use the same `--db` for status and acknowledgment. The resolved database
path determines the exact archive member. Keep one receipt directory per run.

| Selected database | Required archive member |
| --- | --- |
| `state/operational.sqlite` | `snapshot/state.sqlite` |
| `$HOST/ledger.sqlite` | `snapshot/workspace/owned/ledger.sqlite` |
| `state/codex/NAME.sqlite` | `snapshot/workspace/state/codex/NAME.sqlite` |

Use installed or restored paths. Retain the exact session filename. Other
filenames follow the legacy core convention. The command never searches for
a different ledger with matching events. A workspace member must appear in
the verified file inventory, workspace file list and plan. The owned host
must also match the planned initialization digest.

For the local chat example set `HOST=../owned-chat` (after workspace restore,
`HOST=owned`). Set `ARCHIVE` and `READBACK` to separate private files outside
the installation and host. Set `LOCATOR` to the actual private storage
reference. At a due milestone follow [the active instructions](AGENTS.md),
write the dated handoff in evidence and set `NOTE` to its relative filename.
Pause writers and follow the [workspace backup procedure](../../../START_HERE.md#private-workspace-backup)
with all required stores and the applicable plan.

```sh
CHECK=runtime/integrations/recovery_checkpoint/checkpoint.py
DB="$HOST/ledger.sqlite"
RECEIPTS=evidence/checkpoint-receipts/owned
python3 -B "$CHECK" --db "$DB" --receipts "$RECEIPTS" status
# When due, after the handoff and with the installation's default plan
python3 -B install.py backup --installation . --workspace --owned "$HOST" --output "$ARCHIVE"
# Save privately and retrieve an independent copy to READBACK before ack.
python3 -B "$CHECK" --db "$DB" --receipts "$RECEIPTS" ack --archive "$ARCHIVE" --readback "$READBACK" --external-ref "$LOCATOR" --handoff "$NOTE"
python3 -B "$CHECK" --db "$DB" --receipts "$RECEIPTS" status
```

For a session use `DB=state/codex/NAME.sqlite` and a separate directory
such as `RECEIPTS=evidence/checkpoint-receipts/NAME`. A workspace backup
includes installed session ledgers. Omit `--owned` only if the host is
outside the intended scope and the plan permits it. A single verified
workspace archive can support separate acknowledgments. Each new receipt
records `ledger_member` and its inventoried `ledger_sha256`. Retain receipts
separately and put them back in their matching directories on restore.
Legacy receipts without these fields apply only to the core.

## Core backup and acknowledgment

The following backup covers the core ledger and evidence only.

At a due milestone, review current purpose, criterion, current evidence and context against the applicable governing context. Read the installed [owner sources](../../../policy/) and pinned `runtime/DAO_ENVIRONMENT_PLUS_NOTEPAD.md` where needed. A new run can bind a verified context with the core init --kernel PATH option; a restored run retains its recorded kernel binding. Do not reinitialize an existing ledger. Write only material findings and recovery instructions to a new `evidence/HANDOFF-*.md`. With the offline installer, `python -B install.py backup --installation . --output /separate/storage/snapshot.zip`. Pause writes during backup; keep captures and private SQLite together. Upload to private durable storage (not public Git). Download to a different path, then:

```sh
python -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts ack --archive /path/snapshot.zip --readback /other/readback.zip --external-ref PRIVATE_FILE_LOCATOR --handoff HANDOFF-DATE.md
```

The acknowledgment compares exact archive SHA-256, verifies archived inventory and fileset, checks that archived SQLite event bytes form a prefix of the live run, and that the handoff file exists inside the archive. The locator is participant-supplied; the integration does not upload, authenticate the remote service or assess calibration quality. Retain the receipt separately alongside the archive (it cannot be inside the archive it acknowledges). Restore it under `evidence/checkpoint-receipts/` after snapshot recovery. Without a valid receipt, a due checkpoint remains due. `run --bridge chat-begin ...` and `run --bridge chat-finish ...` wrap the existing host bridge. Direct core calls remain supported; status is derived from SQLite, even after missed wrapper calls.
