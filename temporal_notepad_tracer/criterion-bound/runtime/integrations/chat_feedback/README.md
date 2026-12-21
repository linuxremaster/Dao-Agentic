# Portable chat bridge

From this bundle, use `./tracer chat-begin --request REQUEST.json --criterion 'CURRENT CRITERION'` before dependent work. Use `--continue-criterion EVENT` to retain a governing criterion, or `--capture-only` to capture without declaring one. An already governing criterion is not released by capture-only mode.

Read the packet before acting. Add exact prior sources with `--projection-source SEQ[:BLOCK_ID]`, or select a verified correction with the catalog and key options described in [the audit guide](../../../AUDIT.md).

After sending, supply the actual host-read reply using `./tracer chat-finish --turn TURN --request-id ID --reply REPLY.json`; use `chat-readback --reply REPLY.json` to check the closure. Request/reply objects require channel `chatgpt`, author `user` or `aeon`, message_id, and content.text. Keep actual messages and catalogs private.
