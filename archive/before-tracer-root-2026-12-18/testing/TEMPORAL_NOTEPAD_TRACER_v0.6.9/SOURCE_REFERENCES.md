# Academic and external source references

Status: CURRENT LEAN ORDINARY-WORK PATH / v0.6.9

North Star: preserve enough shared evidence across humans, models and time that richer
source can be recovered when a judgment needs it, without forcing the present working
representation to carry the whole source.

For ordinary academic/external evidence, use:

```json
{
  "source_url": "https://...",
  "citation": "..."
}
```

The two fields are a bounded working representation, not the evidence itself.

- `source_url` is the recovery route.
- `citation` is the human/model-readable reference.
- Retrieve or inspect the PDF/source directly when the current criterion requires richer
  methods, results, exact wording or provenance.
- Manual PDF retrieval is sufficient for the current workflow.
- Citation presence does not establish relevance, support, independence or correctness.
- When an UNKNOWN, INFERRED, HYPOTHETICAL, UNVERIFIED, ASSUMED or otherwise
  unresolved proposition becomes load-bearing, recover/search the relevant source rather
  than relying on the label. Search must be open to support, contradiction, narrowing,
  invalidation or remaining unresolved; update the reported status/evidence binding from
  what is actually recovered. Non-load-bearing uncertainty creates no retrieval duty.
- Do not require PDF ingestion, connector receipts, byte hashes, capture IDs or another
  evidence database for ordinary use.

The Tracer context interface still uses ordinary blocks with exactly `id`, `role` and
string `content`. Example:

```json
[
  {
    "id": "source-1",
    "role": "external_evidence",
    "content": "{\"source_url\":\"https://example.org/paper\",\"citation\":\"Author et al. (2026)\"}"
  }
]
```

No special adapter is required. Serialize the URL+citation object inside the ordinary
context block. When exact historical evidence is itself load-bearing, use a version-
specific or immutable source locator, or retain an immutable recovery pointer already
supplied by the source system. This is conditional escalation, not a requirement to
restore mandatory receipts or PDF ingestion.

The existing v0.6.6 academic-receipt event shape and v0.6.7/v0.6.8 packet/gate semantics remain replay-compatible in v0.6.9.

`CAPTURE != RETRIEVAL != INTERPRETATION != JUDGMENT`

Prefer the smallest representation that preserves sufficient access to the richer source
for the current judgment.
