# Tracer v0.6.9 replay repair 1

Date: 2026-12-13
Status: IMPLEMENTATION REPAIR / NO SEMANTIC OR EVENT-FORMAT CHANGE

The v0.6.8 and v0.6.9 readers selected compact history and evidence reconstruction
using the current VERSION constant, omitting earlier compact packet formats.
Exact packet comparison consequently rejected genuine predecessor records.

The v0.6.9 reader now explicitly dispatches v0.6.7, v0.6.8 and current v0.6.9
records to compact reconstruction. Exact packet validation remains in place.
No stored event, predecessor package, owner or gate changes.

test_cross_version_replay.py uses actual retained predecessor writers to generate
temporary SQLite databases, tests completed and pending turns and continuation,
compares retained event bytes, and checks rejection of corrupted compact fields.
These are synthetic mechanical fixtures, not participant telemetry.

The implementation revision is independently identified by this record and the
bound Git delta; the semantic release and event format remain 0.6.9.
See TEST_RESULTS.txt for validation status.

## Bound implementation bytes and result

Pre-repair notepad.py SHA-256: 65e14c919912faea3912b7afefa17d74a2903c64b21b91597b0f0f3b50da2b00
Repaired notepad.py SHA-256: b0bdaa85faa29a7ee5c398a4ac5abc898c648a223662f7e04dff324c4fbc969d
Regression test SHA-256: dbb7612517502a46d2c49b33369e6353fc307ed3d5fd43b178597b10728b332e

All four original-reader failure cases reproduced; repaired suite 122/122
passed, including the new continuation and corruption-rejection tests.
The pre-repair runtime remains recoverable from the bound Git predecessor;
see TEST_RESULTS.txt for validation provenance.
