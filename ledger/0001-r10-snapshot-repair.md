# Receipt 0001: Tracer r10 snapshot database binding

**Decision:** Refuse a snapshot when the capture database and the installation's backup database resolve to different files. Use the existing snapshot and restore path when they match. This does not add alternate-database backups.

**Why:** Capture allowed a database override, but the installer backed up the default file. A successful command could therefore archive the wrong history.

**Observed on 2026-12-18:** The packaged r10 command rejected mismatched paths before writing an archive or readback. With matching paths, the readback matched and a separate restore reproduced the stored events and pending resume result.

**Evidence:** [Merged public repair](https://github.com/linuxremaster/Dao-Agentic/pull/126) · [Pinned verification record](https://github.com/linuxremaster/Dao-Agentic/blob/632b18e2e792be188cb56283ba26b73c2b8c47fd/temporal_notepad_tracer/verification/SNAPSHOT_BINDING_R10.md) · [Pinned r10 installer and checksum](https://github.com/linuxremaster/Dao-Agentic/blob/0132d3b7cabaaccea18d5a42a417160f804da31f/temporal_notepad_tracer/dist/README.md#standalone-tracer-downloads)

**Boundary:** The source and restored operational ledgers are private and are not distributed here. This is a release verification record, not proof of off-machine durability, judgment, or successor use.
