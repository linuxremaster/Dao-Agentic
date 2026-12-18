# Chat feedback bridge v0.3.1 (bundled)

Run from the Temporal Notepad Tracer v0.6.13 package directory. Select this package using --tracer-dir . and an existing initialized private SQLite database.

Before inference, provide the actual host-read user message JSON:
    
    python -B integrations/chat_feedback/chat_feedback.py --tracer-dir . --db PATH chat-begin --request REQUEST.json --criterion CRITERION

Repeat --recover FINISH_EVENT for relevant previous replies and --recover-sequence EVENT for relevant iterative decision records. Supply the returned preparation packet before the dependent inference. The core automatically includes the preceding closure note.

After inference, provide the actual host-read reply JSON and, when relevant, a UTF-8 next-inference note:

    python -B integrations/chat_feedback/chat_feedback.py --tracer-dir . --db PATH chat-finish --turn TURN --request-id ID --reply REPLY.json --next-inference-note NOTE.txt

Omit the note flag when no material note is supplied. An empty note file is valid. Conflicting repeated closure notes are rejected.

    python -B integrations/chat_feedback/chat_feedback.py --tracer-dir . --db PATH chat-readback --reply REPLY.json
    python -B integrations/chat_feedback/chat_feedback.py --tracer-dir . --db PATH backup --output NEW_PATH

Request/reply JSON uses channel "chatgpt", author "user" or "aeon" respectively, message_id, and content.text. Input may be a file or stdin ("-"). Readback compares the supplied object with the stored binding. Single writer; keep records private. No new hook or executable behavior change.

The standalone v0.3 bridge is the frozen predecessor. v0.3.1 suppresses bytecode generation before importing the selected runtime; message binding and event format are unchanged. The r8 reconstruction patch preserves the exact source delta. The accompanying BRIDGE_RECONSTRUCTION.json is the exact historical v0.2-to-v0.3 delta; its path labels refer to the original sibling directories under testing/, which remain frozen and recoverable. The parent package checksum inventory covers this integration.
