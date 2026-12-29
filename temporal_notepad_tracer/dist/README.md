# Standalone Tracer downloads

Use the GitHub file page and **Download raw file**. Private downloads require access to the private repository. Each link points to an exact commit on the [installer distribution branch](https://github.com/linuxremaster/Dao-Agentic/tree/distribution/tracer-installers), not to a changing branch tip.

| Package | SHA-256 |
|---|---|
| [0.6.13-r11 (preserved)](https://github.com/linuxremaster/Dao-Agentic/blob/b1d0fa28498f3ca1d6053e6b5712aeef0bc54fe3/Dao-Temporal-Notepad-Tracer-v0.6.13-r11-installation.zip) | `7e0b8907e4c82052b6dcab711fb095c3085d8b651c3e34712e3872934d454b89` |
| [0.6.13-r10](https://github.com/linuxremaster/Dao-Agentic/blob/b1d0fa28498f3ca1d6053e6b5712aeef0bc54fe3/Dao-Temporal-Notepad-Tracer-v0.6.13-r10-installation.zip) | `817df5833b936f3862647d1062a71a36620670a5f9cce12b7f63f7761b93d10e` |
| [0.6.13-r9](https://github.com/linuxremaster/Dao-Agentic/blob/b1d0fa28498f3ca1d6053e6b5712aeef0bc54fe3/Dao-Temporal-Notepad-Tracer-v0.6.13-r9-installation.zip) | `cf4fb7027a623e79211c6d91e57e604c22e932da1e405624de0cb01120beb10b` |

See the [operations guide](../START_HERE.md) and [r11 verification](../verification/PACKAGING_R11.md). For a private snapshot, use its matching installer. Source-folder installation remains offline and does not fetch an archive.

## Distribution housekeeping

The three installer ZIPs were downloaded from the new branch and compared byte-for-byte with the copies on the previous main before removing those paths from the current checkout. The branch contains only the shared ZIPs, their checksum manifest, and its README. Existing tracked archive and private retrieval/provenance files remain unchanged. Previous main commits and their archived download paths remain intact; no history was rewritten. Core, package revision, installation source, seed, and any live ledger are unchanged.

The source-folder test works without downloading an archive. To check the preserved r11 download against its own inventory, place the ZIP in a separate directory and run:

    TRACER_ARCHIVE_DIR=/path/to/downloads python -B -m unittest discover -s temporal_notepad_tracer/tests -p test_project_layout.py

Without that variable, only the archive comparison is skipped. The historical r9 recovery test reads its exact preserved predecessor ZIP.
