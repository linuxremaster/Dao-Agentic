Tracer source repair r8 - 2026-12-16

Handoff v0.2 derives pending/latest closure and last successful output from the
existing core readback in a read-only transaction. It counts finish and abort,
retains exact null/empty/text notes (from the pending packet when a turn is open),
and labels explicitly supplied constraint
reports without treating them as authority. No supplied report is not proof
that no restriction applies. Use --db PATH; installed defaults and TRACER_ROOT /
TRACER_DB are supported. CSV adds closure/note/constraint-status rows; consumers
must account for those rows and null notes. Old source remains in r7.
latest_closure_* describes the latest preparation's closure and is null while
that preparation is pending. inference_note_source_ref identifies the preceding
closure carried in its prepared packet; it does not claim the open turn closed.

Core, graph and bridge entry points suppress cache generation before local
imports. Examples use -B. Executable inventory verification remains exact;
unexpected caches are not silently ignored. Event format and kernel pin remain
v0.6.13. Bridge source revision is v0.3.1; its v0.3 predecessor remains intact.

Run the synthetic regression suite from runtime/ with:
  python -B -m unittest -v test_operational_handoff

The clean r8 seed is for a new installation. Preserve existing live databases,
captures and matching runtimes with their established recovery procedure. Do
not replace lost history with the clean seed or infer a completed live upgrade.
No semantic owner, recording quota, review schedule or authorization is added.

Capture repair r9 - 2026-12-17

Capture wrapper revision 2 exposes successful checkpoint stderr and creates readback copies exclusively, with an occupied-path preflight before backup. The core event format, pinned kernel, active gate, review cadence and previously retained history are unchanged. r8 remains recoverable as the immediate predecessor. The portable r8-to-r9 source patch is retained inside the r9 archive.
