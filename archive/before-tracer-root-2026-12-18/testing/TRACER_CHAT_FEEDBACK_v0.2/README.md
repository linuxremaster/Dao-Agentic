# Tracer chat feedback bridge v0.2

Candidate integration derived from the ordinary-work Dot chat feedback bridge, not a new Tracer core or semantic owner. Compatible source API: Tracer v0.6.11 and v0.6.12; select the installed directory explicitly. Do not open a v0.6.12 database with v0.6.11. The private v0.6.12 candidate is not promoted by this change.

The original bridge could recover a single prior reply but could not select recorded proposal/reconsideration sequences for a new preparation. This successor delegates repeated --recover-sequence selections to the existing Notepad.begin(cycles=...) path, so the packet contains the selected sequence and its resolved evidence. Repeated --recover selects prior finish events. Request IDs cannot be reused to begin another turn, and known conflicting/aborted closures are rejected before a new reply binding. The original backup, import and readback paths remain. Single writer only; multiple bridge operations are not one atomic transaction.

For an actual host-read request, using a compatible initialized private database:

    python chat_feedback.py --tracer-dir /path/to/Tracer --db /path/to/private.sqlite chat-begin --request request.json --criterion 'current task' --recover-sequence SEQ --recover-sequence SEQ

Omit selections when not relevant. The emitted packet must actually reach the dependent inference. Within an open turn, use the existing core record-sequence and sequence commands to preserve/recover a proposal, evidence, and revised decision; no new controller or mandatory checkpoint. For actual host-read reply:

    python chat_feedback.py --tracer-dir /path/to/Tracer --db /path/to/private.sqlite chat-finish --turn TURN --request-id ID --reply reply.json

Use chat-readback --reply reply.json to compare a supplied host object; MATCH means exact agreement with the stored binding, not authenticated host delivery. backup --output NEW_PATH makes a SQLite snapshot without changing the source. Message inputs may be files or stdin ('-'). Do not publish requests, replies, databases or recovered packets.

No automatic native host attachment, capture completeness, evidence delivery or cognitive improvement is established. The bridge cannot make an absent host hook run; an unrecorded interval remains a gap. Do not invent a closure for a pending turn. Codex's passive capture adapter is not imported here; it did not supply evidence to inference. No core, kernel, gate, or policy changes.

Source lineage: Dot cohort handoff chat_feedback.py SHA-256 714bbe99db8901a88ec48f3a83c54b62caa96785ae7c97c4338c5484ad2a2c7f. DOT_TO_v0.2.diff reconstructs the exact original by reverse application and the successor by forward application. Both directions were executed against the supplied original in a local working directory before publication. The successor's backup command was used on an actual recorded history and all stored event bodies matched the source. The new chat-begin and closure paths have not yet been exercised in a native ordinary-work host session. No synthetic demonstrations were run. Private operational evidence remains owner-side.
