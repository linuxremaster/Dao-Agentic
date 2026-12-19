# Current dependency and operation map

Release: v0.6.13-r11. All standalone installation inputs are below this project root.
Python 3.11+, its standard library and SQLite are the system requirements.

runtime/notepad.py imports runtime/academic_evidence.py plus the standard library.
runtime/trace_graph.py and operational_handoff.py read the existing core ledger.
runtime/local_capture.py invokes the core/checkpoint/installer through existing paths.
runtime/integrations/chat_feedback/ is bridge v0.3.1 with explicit host objects.
runtime/integrations/recovery_checkpoint/ counts recorded closures and preserves
matching archive receipts. No core module imports the optional retrieval extension.

runtime/DAO_ENVIRONMENT_PLUS_NOTEPAD.md retains the pinned kernel.
runtime/notepad.py owns the versioned gate for replay and packets;
runtime/ACTIVE_GATE.txt is its generated readable copy, not runtime configuration. policy/ contains the exact current
Environment, Temporal Notepad, combined context, changelog and stewardship sources.
No semantic version or authorization changes through relocation. The separate full
Notepad contract's testing designation does not classify the primary Tracer project.

install.py, seed/initial.sqlite, history/, START_HERE.md and LICENSE are required
offline installation/recovery inputs. BUNDLE_SHA256SUMS.txt and runtime/SHA256SUMS.txt
are the r11 installation inventories. dist/ indexes checksum-pinned r11, r10 and r9
ZIPs on the distribution branch; an ordinary source checkout needs none of them.
Bundled historical replay/reconstruction resources serve current recovery and are
retained inside this installation; superseded repository releases are in archive/.

reference/PROJECT_ORIGIN.md is source provenance for grounding, not a semantic owner.
reference/baseline_state.json is the dated predecessor sandbox projection, not a
current deployment registry or a Tracer ledger. Methodology and archival references
retain their own stated scope. Exact prior versions and all former research material
remain in the coherent repository archive.

The optional private retrieval_live/ extension requires a Git working tree with
the established private origin, its bundled provenance and a disposable local corpus.
It is not part of the portable core installation. Its implementation revision 0.3.3
changes only repository-layout source locators; previous source/corpus/note behavior
and privacy boundaries remain. Existing corpora and sessions are not migrated.
New bindings use the relocated immutable owner paths. Old source bindings are
historical provenance and are not silently promoted to new-path currentness.

Preparation, closure/abort, pending recovery, raw/source history, feedback, sequences,
local action records, participant imports, handoff, graph, bridge and snapshot/restore
remain reachable. The native host, provider delivery, packet use and judgment quality
are separate claims. No wrapper is made the exclusive interface.
