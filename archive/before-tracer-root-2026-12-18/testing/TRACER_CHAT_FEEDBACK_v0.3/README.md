# Tracer chat feedback bridge v0.3

Use the existing v0.2 workflow and source recovery options (../TRACER_CHAT_FEEDBACK_v0.2/README.md).
With Tracer v0.6.13, chat-begin returns the previous inference note automatically.
Before the dependent inference, supply the returned packet. At chat-finish
pass --next-inference-note NOTE.txt with the actual host-read reply; a note file
is optional, and an explicitly empty file is valid. Repeated closure with a
different supplied note is rejected. Prior versions remain usable without
the note flag. No new host hook. Exact source lineage: BRIDGE_RECONSTRUCTION.json.
