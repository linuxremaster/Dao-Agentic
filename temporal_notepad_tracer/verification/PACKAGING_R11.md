# Tracer r11 operator documentation and packaging verification

The new package replaces five operator guides with one `START_HERE.md`, retaining the readable gate, recovery agent entry point, optional JSON template and source policies as separate objects. Ten historical files moved to `history/` without byte changes; the three reference files now sit together in `runtime/research/`. The r10 ZIP retains all previous bytes and paths, including the folded guides. The predecessor tree and archive were not modified.

`ACTIVE_GATE.txt` is generated from `notepad.epistemic_gate()["requirement"]` plus a newline when assembling the package. From the packaged runtime, the generation command is:

    python -B -c 'import notepad; print(notepad.epistemic_gate()["requirement"])' > ACTIVE_GATE.txt

The generated gate matches r10 exactly. Core, kernel, seed, capture/bridge/checkpoint executables and event format are unchanged. Installer changes are limited to the runtime inventory pin and package-revision metadata. The recovery agent entry point points at the consolidated guide.

## Observations

- Compared every r10 installation entry and retained r9/r10 ZIP against the Git blob IDs on both reviewed parent trees. Compared the exact baseline repository checksum filesets with those trees.
- Compared r11 ZIP bytes and member paths to the candidate source: 37 package files (r10: 40), 17 runtime inventory entries (r10: 31). All 11 relocated files match their r10 originals byte for byte. The other two research notes did not move.
- Applied [the exact package patch](R10_TO_R11_SOURCE.patch) forward and backward and compared all files and executable modes to both endpoints. Reverse application retains legacy whitespace intentionally.
- 10 runtime tests and 3 disposable r11 installation/bridge/checkpoint tests passed. Restored an r10 pending ledger exactly, read the same ledger with r11 and got identical resume/view output, and confirmed the r11 wrapper rejected the mismatched ledger before creating backup/readback files. These are local regression checks, not evidence of cognitive effects or native host interception.
- No live installation, ledger, owner policy, private evidence or public/private distribution boundary was changed.

Use the original snapshot's matching installer for recovery; this is not an in-place live migration.
