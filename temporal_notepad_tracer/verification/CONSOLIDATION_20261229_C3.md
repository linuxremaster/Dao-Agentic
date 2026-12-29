# Consolidation C3 · 29 December 2026

[Install from the current source](../START_HERE.md) or use the
[standalone ZIP](../../Temporal-Notepad-Tracer-consolidation-20261229-c3.zip). Both contain the same 91 operational
files. The accepted source retains the integration candidate label used in
review. The [manifest](../../manifest.json) records publication and the prior
repository commit. Use a fresh destination. Existing installations and live
ledgers remain in place.

## What changed

The shared installation brings the former nested R2/R5a C2 sources and the
root recovery tools together. The [C1](CONSOLIDATION_20261229_C1.md) and
[C2](CONSOLIDATION_20261229_C2.md) notes describe intermediate builds.
C3 corrects two behaviors observed in Consolidation C2.

- [Checkpoint acknowledgments](../runtime/integrations/recovery_checkpoint/README.md#workspace-ledgers)
  verify the selected core, owned host or named session against its own
  inventoried archive member. The tests covered separate matching readback,
  equal event histories in distinct members, restored receipts, a divergent
  tenth closure and a pending extension. Old core receipts retain core scope.
- The [three-argument callback](../OWNED_CHAT_HOOKS.md) gets the verified
  selection mode in a separate delivery copy. Capture-only requests withhold
  the prior criterion. Explicit continuation carries it. Tests checked the
  exact request, current gate, failure before generation on mismatched context
  and preservation of committed history.

Independent review accepted both corrections and reported 19 affected tests
passing. The implementation run recorded 118 standalone passes with two
optional offline tokenizer skips, 36 runtime passes, 19 capture passes and
10 pre-reply passes. Suites overlap. The four new regression tests and the
comparison probes passed again during release preparation. From the extracted
payload root, run the focused tests with Python 3.11 or later.

```sh
python3 -B -m unittest -v test_owned_chat_hooks test_workspace_baseline -k projected -k checkpoint
```

These checks used disposable SQLite stores and local archive copies. They
do not establish remote durability, external client forwarding, model use
or judgment quality. Private review records, workspaces and transcripts
are excluded. No live ledger was migrated.

## Exact recovery

| Artifact | Identity |
| --- | --- |
| [Published R2/R5a C2](../../Temporal-Notepad-Tracer-R2-R5a-C2-20261228.zip) | Git tree `42b21b45c061de4ab117bf68b93706696d7c5dcd` |
| Consolidation C2 review baseline | Git tree `7799a58a643e2cdbaf58576006d51a1800ebdafe` |
| Consolidation C3 | Git tree `ccfcecc6bfbfc0639f36f8f3469b183b9ce1417a` |
| C3 archive | SHA-256 `3d61429e2448bc387e4ae5f106ec3ed56ec4ea34a847340d609070b9a7a038bf` |
| [Published C2 to C3 source patch](R2_R5A_C2_TO_CONSOLIDATION_C3.patch) | SHA-256 `aedb75255bd80654743361608bd22794c6a528f80a8db7fcfef4471aea69a7d9` |

The patch spans the previous published portable source through C3, including
the intermediate changes. In a disposable copy of the extracted R2/R5a C2
`temporal_notepad_tracer/` directory, set `PATCH` to the absolute patch path.
The same patch runs in reverse from the extracted C3 payload. Preserve
historical whitespace and executable modes.

```sh
git init -q
git -c core.autocrlf=false add -Af .
git write-tree
git apply --index --whitespace=nowarn --check "$PATCH"
git apply --index --whitespace=nowarn "$PATCH"
git write-tree
git apply --index --whitespace=nowarn -R "$PATCH"
git write-tree
```

Both directions reproduced the expected trees and file bytes. The old
67-file nested source survives in the preserved ZIP. The original r11
checkpoint entry is in [history](../history/R11_CHECKPOINT_AGENTS.md).
Use the [historical installers](../dist/README.md) for matching snapshots.
Paths in older reports resolve at the recorded predecessor commits.
