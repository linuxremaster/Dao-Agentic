# Tracer C3 repairs C4 · 31 December 2026

The [C4 archive](../../Temporal-Notepad-Tracer-c3-repairs-140-c4.zip) and
[operational source](../START_HERE.md) contain the same 97 reviewed files.
The [manifest](../../manifest.json) identifies this repository release.
The candidate label, disposable-copy instructions and promotion hold inside
the ZIP record the earlier offline review. The files retain their exact
reviewed bytes. Publication leaves installations, ledgers and the mandatory
review setting unchanged. Mandatory per-turn review remains on hold.

## Changes from R3

- The [input reader](../runtime/observations.py) rejects ambiguous required
  JSON. The [manual bridge](../manual_chat_hook.py) checks request and room
  bindings. Malformed optional timing or conflicting auxiliary evidence
  can lose credit while the exact reply remains available.
- The [protocol bridge](../runtime/protocol_bridge.py) and
  [evidence checks](../runtime/evidence_authority.py) distinguish a captured
  reply from support for a keep or revision. A bound reply ID observed on a
  different preparation can defeat a unique claim. A precise older portable
  denial can establish a conflict. It cannot supply a receipt or a send time.
- The [installer](../install.py) identifies C4 and carries the documented
  controls through installation, backup and restoration. Core and event
  format remain at 0.6.13.

## Observed consequences

On both bridges, an earlier portable closure on R3 recorded a disputed
reply ID at event 16. The paired histories retained the same first 19 event
bodies. Reusing that ID closed at 21 without a declaration. Both lookups
were ambiguous and revision 2 remained unresolved after reopening and at
the next preparation. With a fresh ID the keep qualified at 19 and the
primary revision path installed revision 3 at 22. The portable revision
path retained revision 2.

In reverse order the earlier cutoff remained qualified and the later
conflict withdrew current support. An already installed revision 3 stayed
in place. A fresh keep at 25 restored support, a later bound conflict
withdrew it, and independent evidence at 33 restored it again. Malformed
or unrelated reports left independent support intact.

Both core and workspace backups identified C4. Restoring each retained
the source files and all 19 pending event bodies, resuming turn 4 at
preparation 17. The pinned r11 recovery test also restored its pending draft.

## Verification and limits

Use a new disposable extraction. Run the following from its
`temporal_notepad_tracer/` directory. Set `TRACER_ARCHIVE_DIR` to the
directory containing the [r11 installer](../dist/README.md) to include
the older recovery test.

```sh
sha256sum --check --quiet BUNDLE_SHA256SUMS.txt
(cd runtime && sha256sum --check --quiet SHA256SUMS.txt)
python3 -B -m unittest -v test_repair140 test_140_controls
python3 -B -m unittest -v test_140_c2 test_140_c3 test_140_c4
python3 -B -m unittest discover -s runtime -p test_local_capture.py
```

The [audit guide](../AUDIT.md) covers the other suites. The optional
wheelhouse and vocabulary fixture and the cached tiktoken fixture were
unavailable. Those checks remain unverified. The independent review used
synthetic messages. Private coordination, full review records and working
ledgers are excluded from the distribution. The included tests reproduce
the core distinctions. The full historical replay needs the original
review fixtures.

Keep the [original packet and host evidence](../START_HERE.md#reviewing-older-evidence-in-this-offline-candidate).
Older closures can be indistinguishable even when one reply genuinely
matched. Withholding identity, timing and coverage credit can also prevent
current use of a historical correction. An independently supported source
can still qualify. A witness reporting `gap` cannot by itself establish
absence. These tests establish no improvement in reasoning or reduction
in operator effort.

## Exact recovery

| Artifact | Identity |
|---|---|
| [Accepted R3 baseline](../../Temporal-Notepad-Tracer-c3-repairs-138-r3.zip) | Git tree `6edcf77e978922803f0275acab90a528936f6c69` |
| C4 payload | Git tree `86310db30426a674d7ca88436060ce5ca2e13919` |
| C4 archive | SHA-256 `99c0cf41cc5629f23a4fce69a95e0f66d0c6cb8d64408fc2453044e1b8a91bec` |
| [R3 to C4 patch](C3_REPAIRS_R3_TO_C4.patch) | SHA-256 `a8eb1af17ff10493cb50766d74e5302a488065b1ca5a428dc9e52ce7f117e610` |

The direct patch changes 24 files and adds six. No original file or mode
is removed. Apply it only to a disposable copy of the extracted R3 payload,
inside `temporal_notepad_tracer/`. Set `PATCH` to the absolute path of the
downloaded patch. The tree IDs below must match R3, C4, then R3.

```sh
set -eu
git init -q --object-format=sha1
git config core.autocrlf false
git config core.filemode true
git add -Af .
test "$(git write-tree)" = 6edcf77e978922803f0275acab90a528936f6c69
git apply --index --whitespace=nowarn "$PATCH"
test "$(git write-tree)" = 86310db30426a674d7ca88436060ce5ca2e13919
sha256sum --check --quiet BUNDLE_SHA256SUMS.txt
(cd runtime && sha256sum --check --quiet SHA256SUMS.txt)
git apply --index --whitespace=nowarn -R "$PATCH"
test "$(git write-tree)" = 6edcf77e978922803f0275acab90a528936f6c69
```

Retain the original ZIPs for exact archive recovery. Use the matching
installation and its backup for working data. The [R3 release record](C3_REPAIRS_R3.md)
preserves the path back to Consolidation C3.
