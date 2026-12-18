TEMPORAL NOTEPAD TRACER v0.6.13 - PAIRED INFERENCE CHECKPOINTS
2026-12-14 / experimental main release / event format 0.6.13

r_t = P(X_t, B_t) = W_t
X_t: available source; B_t: current criterion; r_t: working representation.
Select context blocks for B_t; retain recoverable originals. r_t may equal X_t.
Research and caveats: research/MEMORY_PRUNING_AND_ABLATION_2026-12-14.md
Operational definitions: research/OPERATIONAL_MEMORY.md

Handoff: retain only material deltas for the next inference: changed criterion,
new evidence/reference, decision/action, or unresolved blocker when relevant.
Do not repeat unchanged policy, history, or boilerplate. No material delta: empty note.
Prune the projection, not the retained source. Prefer observable actions,
measurable steps and verifiable outputs over abstract prose or proxies.


Pre-inference: begin automatically reads the immediately preceding finish or
abort note into packet.previous_inference {closure_ref, note}, even with
--no-feedback. Existing criterion history and selected source recovery remain.
Post-inference: finish/abort always persists next_inference_note in the same
transaction as the response or reason. The caller may supply a UTF-8 note file
with --next-inference-note FILE; null means no note supplied (including legacy
history), an empty file is an explicit empty note. The next packet carries
only the immediately preceding closure note, not an accumulated narration.
The note is participant-reported context, not a criterion, instruction or
semantic state mutation. Replay checks the exact closure/packet relationship.

Use the existing initialized private SQLite DB after making a separate backup.
Run begin before the dependent inference; supply its emitted packet to that
inference. Use the existing sequence and source recovery options when needed.
At the end, run finish or abort with the actual response or reason and any
material note to the next inference.

  python -B notepad.py --db PATH begin --context REQUEST.json --criterion CRITERION
  python -B notepad.py --db PATH finish --turn TURN --response REPLY.txt --next-inference-note NOTE.txt

For Dot's host message readbacks, use integrations/chat_feedback/README.md.
Ten-recorded-turn recovery: integrations/recovery_checkpoint/AGENTS.md (LLM)
and integrations/recovery_checkpoint/README.md (human).
Historical packaging revision 5 introduced bridge v0.3, shared research, delta handoffs and recovery checkpoints;
core executable and event format remain v0.6.13. See CONSOLIDATION_PLAN.md.
This is a Tracer boundary change, not a native host interception mechanism.
No extra log, controller, mandatory evaluation, or kernel/gate change.

Existing CLI, local action observations and participant imports, evidence
binding, sequences, academic retrieval and read-only graph are retained.
v0.6.12 and earlier history replays using its original recorded shape; its
local execution observations remain eligible for the current boundary.
The previous writer is retained intact at ../TEMPORAL_NOTEPAD_TRACER_v0.6.12/.
See that predecessor's README.txt for the unchanged CLI operations and source
recovery examples; its candidate status and earlier verification records
are historical. Use CHECKPOINT_RECONSTRUCTION.json for exact source delta.
Keep live data and notes private. Recover a pending turn or explicitly abort
it; do not fabricate closure to migrate.

Manual pre-send review: LOCAL_CAPTURE_PROCEDURE.md and local_capture.py review-read.
Shared capture revision 1 (first offline distribution r7; current distribution r8); event format and kernel remain v0.6.13.
Prior capture/installation versions retained. PRE_SEND_FIRST_USE_PUBLIC.json records the
public-safe observed first use; exact private source records are retained separately.

Preserved packaging revision 8: operational handoff v0.2, bridge v0.3.1, and cache-safe entry points.
Core event format, kernel and historical replay remain v0.6.13. See BOUNDED_REPAIR_NOTES.md.

Historical packaging revision 9: capture wrapper revision 2 forwards checkpoint stderr on successful calls and refuses an occupied derived readback before backup. The actual copy uses exclusive creation to reject a destination appearing after that check. Existing event format, kernel, gate, notes and core APIs remain v0.6.13. r8 is preserved unchanged.

Packaging revision 10: capture wrapper revision 3 refuses snapshot when its resolved database differs from the installation database. Custom paths still work for capture/status; snapshot does not back up a different database.
