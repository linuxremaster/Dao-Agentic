# Tracer C3 repairs R3 · 30 December 2026

Use the [R3 ZIP](../../Temporal-Notepad-Tracer-c3-repairs-138-r3.zip) or the
[operational source](../START_HERE.md) in a fresh destination. The 91 files
retain the exact bytes and executable modes reviewed under the label
`c3-repairs-138-r3`. The word “candidate” in the portable instructions
records that review stage. The [manifest](../../manifest.json) identifies
the accepted release and its predecessor in this repository.

## What changed since Consolidation C3

- Correction lookup and capture coverage check which request and preparation
  own a reply. A disputed receipt can lose credit while the original event
  remains readable. An ambiguous second start on the same preparation can
  also withhold credit. See the [receipt checks](../AUDIT.md).
- Manual review binds the draft to its pending preparation. The r11
  continuation path preserves original draft bytes, purpose and source,
  and keeps missing historical identity explicit. Use the
  [r11 recovery steps](../START_HERE.md#continuing-a-historical-installation)
  and the matching [installer](../dist/README.md).
- The [closure transaction](../runtime/protocol_bridge.py) rechecks a
  correction excerpt before adopting a criterion revision. If its receipt
  is disputed, the actual reply and review remain recorded. The prior
  criterion stays in force and the decision records `INSUFFICIENT_EVIDENCE`.
  A matched reply alone cannot establish adoption.
- A dispute after adoption leaves the revision in place. Current views
  report `REVIEW_PROVENANCE_UNRESOLVED` when support is lost. A qualified
  keep can supply a new support reference. Historical packets keep their
  original cutoff. Independent sources remain usable. See
  [review and recovery](../runtime/CRITERION_PROJECTION.md).

## Observations and limits

The independent replay covered 209 distinct tests across seven suites.
207 passed and two optional tokenizer tests skipped for missing local assets.
The six dispute regressions are included in that count. With the same
review followed by a competing claim before closure, repair R2 installed
revision 2 and R3 retained revision 1. A second writer was excluded during
qualification. Reopening three disputed R2 ledgers under R3 left their
bytes unchanged. Repeated new support and later disputes changed the
current provenance while preserving recorded history.

From the extracted payload directory, run the focused checks below. Set
`TRACER_ARCHIVE_DIR` to the folder holding the original r11 installer ZIP
to include the historical installation test.

```sh
python3 -B -m unittest -v test_r1_c2_review.CorrectionAdoption
python3 -B -m unittest discover -s runtime -p test_local_capture.py
sha256sum --check --quiet BUNDLE_SHA256SUMS.txt
(cd runtime && sha256sum --check --quiet SHA256SUMS.txt)
```

These observations cover synthetic replies and disposable local ledgers.
They establish neither improved judgment nor reduced operator effort.
R5b and mandatory review remain outside this release. Publication leaves
existing installations and ledgers in place. Private coordination and
review records remain excluded. The included regressions exercise the
reported behavior without those records.

## Exact recovery

| Artifact | Identity |
| --- | --- |
| [Consolidation C3](../../Temporal-Notepad-Tracer-consolidation-20261229-c3.zip) | Git tree `ccfcecc6bfbfc0639f36f8f3469b183b9ce1417a` |
| R3 payload | Git tree `6edcf77e978922803f0275acab90a528936f6c69` |
| R3 archive | SHA-256 `323f126d1e6012a5ce14020dab976168eeab83676d1958c296c9181d382aa438` |
| [C3 to R3 source patch](CONSOLIDATION_C3_TO_REPAIRS_R3.patch) | SHA-256 `fa7b79729061a472729c5273ccfd65cea061dabcea0571e986fc128c1cd299be` |

The patch covers all 24 changed payload paths. It preserves the fileset
and modes. Direct and staged reconstruction reproduced the source trees
in both directions. For the direct check, use a disposable copy of the
extracted C3 `temporal_notepad_tracer/` directory. Set `PATCH` to the
absolute path of the downloaded source patch.

```sh
git init -q
git -c core.autocrlf=false add -Af .
git write-tree
git apply --index --whitespace=nowarn "$PATCH"
git write-tree
git apply --index --whitespace=nowarn -R "$PATCH"
git write-tree
```

Expect C3, R3 and C3 in order. This procedure reconstructs source files
only. Preserve working data separately. Earlier recovery paths remain in
the [Consolidation C3 verification record](CONSOLIDATION_20261229_C3.md).
