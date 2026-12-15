# Tracer v0.6.13-r5: ordinary-work SQLite recovery, 2026-12-14

Status: observed local recovery; experimental, not behavioral validation. Operator-authorized continuation after interruption of the preceding development thread. This is a new local run, not a recovered predecessor database.

## Observed result

The installation was restored into a fresh directory using the existing offline installer. A second local restoration during publication preparation independently repeated the archive inventory check and restored event comparison (Python 3.13.5, SQLite 3.46.1).

- 10 recorded closures, 23 event rows, all identical on restoration; no pending turn.
- 48 evidence files and 23 runtime files, all byte-identical after restoration.
- Complete snapshot: 4,064,839 bytes, SHA-256 56e863ba3a3f80a68db1ddd55dd1b1c3bbb487108186c76659c530dc6b5ba837; 78 inventoried files plus inventory; ZIP CRC and SQLite integrity checks passed.
- Original poster and historical research document preserved in the restricted evidence set.
- Recorded turns are participant-recorded local work, not a complete or independently authenticated host transcript. Some host exchanges were not recorded as closures; selective source recovery and a visible-reply correction were retained. The tenth closure precedes the recovery report. Provider delivery remains unknown.
- No synthetic closures, behavioral assays, rubrics, runtime, kernel or semantic-owner changes. No claim of improved judgment or validated cognitive effect.

## Recovery

Use the existing [offline installation](../testing/TEMPORAL_NOTEPAD_TRACER_INSTALLATION_v0.6.13-r5/README.md) and [recovery instructions](../testing/TEMPORAL_NOTEPAD_TRACER_v0.6.13/integrations/recovery_checkpoint/README.md). For a private snapshot, reconstruct the exact archive, verify its SHA-256, extract into a fresh directory, run `python -B install.py install --destination /new/tracer --resume-snapshot`, then `python -B /new/tracer/install.py inspect --installation /new/tracer`. Recover the preceding note or pending packet before dependent work. Never substitute the clean seed for missing history. Keep the external readback receipt separately; local restoration alone does not acknowledge a milestone.

## Distribution boundary

The complete live database, original evidence, transcripts, captures, poster, handoff and local verification record belong in restricted storage under `testing/TEMPORAL_NOTEPAD_TRACER_RECOVERY_v0.6.13-r5/SOC-THREAD-120-010/` in the private repository. The archive is stored in seven numbered binary parts because a single connector transfer failed; concatenation in numerical order reconstructs the original archive, not a new snapshot. The exact SQLite database is also available separately there. These private records are omitted from the public mirror under the repository stewardship policy; public users cannot independently reconstruct the private run. The existing clean seed and complete offline runtime remain available in both distributions. This report records local observations, not a claim of completed external readback or receipt acknowledgment.

Long-term context: a shared bidirectional human-LLM environment is a research aspiration; changing industry incentives and judgment matters more than project recognition. It is not the active criterion or a development specification.
