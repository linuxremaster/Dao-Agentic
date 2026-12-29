# Temporal Notepad Tracer

**Accepted R2/R5a C2 source** [criterion-bound distribution](criterion-bound/START_HERE.md) packages projection, capture and pre-reply in one installable tree. Revision: `r2-r5a-output-integrity-c2`. See [publication, evidence and limits](verification/R2_R5A_C2_PUBLICATION.md), [standalone ZIP](../Temporal-Notepad-Tracer-R2-R5a-C2-20261228.zip) and [source/archive binding](../manifest.json). Owner context remains in [policy/](policy/). This is separately identified source, not an in-place upgrade. Stable r11 below remains unchanged.

Optional [observed-history reconciliation and timing adapter](candidates/OBSERVED_HISTORY_RECONCILIATION.md) is separately tested and requires an authorized caller.

This is the primary project for normal operational work, development and chat.
The current release is v0.6.13-r11, with core/event format 0.6.13 and capture revision 3.
The purpose is improved judgment and reasoning continuity through environmental
feedback in coupled human-LLM work. Efficacy remains an empirical question.

Everything needed for the standalone runtime and offline installation is in this
folder. Python 3.11+ with standard-library SQLite is required; no third-party Python
packages are required. See [DEPENDENCIES.md](DEPENDENCIES.md) for exact roles.

- `runtime/`: current core, source recovery, actions, graph, handoff, capture and bridge/checkpoint integrations.
- `install.py`, `seed/`, `BUNDLE_SHA256SUMS.txt`: verified r11 installation source.
- [`dist/`](dist/README.md): checksum-pinned downloads for r11, r10, and r9. Installer ZIPs are kept on the separate distribution branch, not in the main checkout.
- `policy/`: current governing sources, with their original bytes and scope.
- `reference/`: current method/archival guidance and explicitly labeled source provenance.
- `tests/`: installation and layout verification; private retrieval tests where present.
- `history/`: archived evidence and exact [reconstruction records](history/README.md).
- `retrieval_live/`, when present: optional private retrieval/currentness extension, not a core import or mandatory controller.

From this folder, install into a NEW destination outside the source tree:

    python -B install.py install --destination /chosen/path/tracer-run

For an existing run, preserve and restore its matching snapshot; never replace
missing history with seed/initial.sqlite. Read [the operations guide](START_HERE.md) and the installed
runtime/integrations/recovery_checkpoint/AGENTS.md. Stable r11 guide erratum: the optional snapshot --restore-to checks the archive/readback and invokes the installer, not an independent source-to-restored event/evidence comparison. Perform that separate comparison when claiming exact restoration. The complete core API remains
available. Capture remains explicit; no native host interception is introduced.

The r11 inventory covers the installation payload. The r9 and r10 ZIPs remain byte-identical. The
repository-root SHA256SUMS.txt covers the full project, optional material and archive.
The current r11 inventory/installer does not copy optional repository extensions.
Canonical source ownership is distinct from the bundled pinned kernel representation.
The separate full Temporal Notepad state contract retains its own testing status;
that status does not designate the Tracer project as an ablation candidate.

The complete predecessor repository is retained under ../archive/ with an exact
path map. Old source paths, candidates and prior versions are historical routes.
Existing external installations are not relocated or upgraded by this repository
change. Migration of a live run requires its own matching runtime/database/evidence
recovery, not directory-name inference. No cognitive-effect claim follows from this layout.

[r10 snapshot repair and exact reconstruction](verification/SNAPSHOT_BINDING_R10.md).
[r11 packaging verification](verification/PACKAGING_R11.md).
