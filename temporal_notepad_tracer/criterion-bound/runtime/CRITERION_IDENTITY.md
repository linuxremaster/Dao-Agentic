# Operational criterion identity v0.1

The SQLite declaration event remains the authoritative record. New explicit declarations have a UUID and revision beside, not instead of, the exact event reference. This is append-only metadata in the existing event stream, not a new store or a decision gate. Native packet bytes stay unchanged; new readers project the governing identity into packet and state output.

- Declare with `--criterion TEXT`. A genuinely new declaration gets its own ID, even if its text matches the previous one. If an identified criterion governed, the replacement links to its exact declaration.
- Carry forward with `--continue-criterion EVENT` where the entry point takes an explicit choice; the core's existing keep behavior also carries the currently governing criterion. The ID and revision stay the same.
- Revise with `--criterion TEXT --revise-criterion-ref EVENT`. The old event must be the governing identified declaration and the criterion text must change. The ID stays the same, revision increments, and the previous event remains intact. A release links its exact predecessor. An abort doesn't make the pending criterion govern.
- Old declarations and work with no recorded criterion stay unidentified. Don't infer equivalence or backfill IDs from wording. IDs are readable by any model that has the ledger; copying a bare ID is not a verified import into a different ledger. No new host hook or coverage guarantee is provided.

The shared writer handles ordinary work, development, and captured chat; use the relevant entry point. Codex's capture bridge can accept explicit selection, not infer it from raw chat or coding prompts. This candidate adds identity, not evidence of better judgment.
