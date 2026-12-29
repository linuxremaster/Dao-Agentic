# Active checkpoint instructions

Start at [START_HERE](../../../START_HERE.md) and the latest dated handoff in
`evidence/`. Use the [existing commands](README.md) from the installation
root. Check `status` on entry, after restoring or continuing an installation
and before dependent work. Recover a pending packet or the last closure from
the actual ledger. Preserve the recorded criterion and evidence.

Use `checkpoint.py run` around begin, finish and abort, or `run --bridge`
for bridge calls. Read status on stderr before and after the invocation.
For direct calls, check status after closure and before the next work.
Count only recorded finishes and aborts. Never interrupt a pending turn
to manufacture a closure.

At every 10 closures, review purpose, criterion, current evidence, uncertainty
and context against the [pinned kernel](../../DAO_ENVIRONMENT_PLUS_NOTEPAD.md).
Recalibrate only on a material trigger. Record changes or a no-change finding,
remaining gaps and recovery steps in a dated `evidence/HANDOFF-*.md`.
Resume overdue work at the next available entry. Off-cycle backups do not
reset the count.

Pause writers. Back up the required workspace outside the installation.
Use authorized private storage and retrieve an independent copy. Follow
the guide's `ack` procedure with the exact locator and archived handoff.
Keep the receipt beside the archive and restore it to the matching receipt
directory. Recheck `status`. A missing or rejected receipt leaves the
milestone due. A receipt establishes no judgment quality or authority.
