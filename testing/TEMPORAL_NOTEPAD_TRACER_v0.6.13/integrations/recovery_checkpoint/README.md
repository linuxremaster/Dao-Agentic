# Ten-turn recovery checkpoint (v0.1)

MPL-2.0. Requires the Tracer v0.6.13 runtime and Python 3.11+ with SQLite. This integration reads the existing event stream; no extra counter table. One closure (finish or abort) counts once. A pending turn does not count. Host turns missing from SQLite cannot be counted. The first due milestone is 10, then 20, etc. The status command reports the latest due milestone until a matching archive receipt covers it.

From the installation root, set the database and receipt directory on each call:

```sh
python -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts status
python -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts run begin --context REQUEST.json --criterion CRITERION
python -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts run finish --turn TURN --response REPLY.txt --next-inference-note NOTE.txt
```

At a due milestone, review current purpose, criterion, current evidence and context against the existing kernel. Write only material findings and recovery instructions to a new `evidence/HANDOFF-*.md`. With the offline installer, `python -B install.py backup --installation . --output /separate/storage/snapshot.zip`. Pause writes during backup; keep captures and private SQLite together. Upload to private durable storage (not public Git). Download to a different path, then:

```sh
python -B runtime/integrations/recovery_checkpoint/checkpoint.py --db state/operational.sqlite --receipts evidence/checkpoint-receipts ack --archive /path/snapshot.zip --readback /other/readback.zip --external-ref PRIVATE_FILE_LOCATOR --handoff HANDOFF-DATE.md
```

The acknowledgment compares exact archive SHA-256, verifies archived inventory and fileset, checks that archived SQLite event bytes form a prefix of the live run, and that the handoff file exists inside the archive. The locator is participant-supplied; the integration does not upload, authenticate the remote service or assess calibration quality. Retain the receipt separately alongside the archive (it cannot be inside the archive it acknowledges). Restore it under `evidence/checkpoint-receipts/` after snapshot recovery. Without a valid receipt, a due checkpoint remains due. `run --bridge chat-begin ...` and `run --bridge chat-finish ...` wrap the existing host bridge. Direct core calls remain supported; status is derived from SQLite, even after missed wrapper calls. See AGENTS.md for LLM instructions.
