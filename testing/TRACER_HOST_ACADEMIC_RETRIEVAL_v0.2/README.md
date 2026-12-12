# Tracer host academic retrieval v0.2 - delegated search

Status: ordinary-work integration companion to Temporal Notepad Tracer v0.6.6. The existing active requirement already asks for primary academic evidence before scientific judgment. This companion makes the retrieval route explicit without changing that requirement or the executable Tracer.

The participating LLM uses its existing search or retrieval tool when relevant evidence is needed. The Tracer does not need network access to convey that request. No particular provider, plugin, proxy, DNS resolver, mandatory search, or source-count target is required.

## Prepare and use

From the v0.6.6 Tracer directory, with a real local context file:

    python ../TRACER_HOST_ACADEMIC_RETRIEVAL_v0.2/request_search.py < context.json > prepared_context.json
    python notepad.py --db local.db begin --context prepared_context.json

Add any existing purpose/criterion options as appropriate. The request helper appends one ordinary id/role/content block, is idempotent, and leaves the original context and existing block order intact. The prepared packet must actually be supplied to the participant by the host. In a host without the Python executable, the same conditional request can be used directly as supplied context; this is textual application, not executable tracing. The request is not a new authority or controller. The participant determines relevant evidence and uses the actual search results before judgment.

## Record what occurred

Keep actual source material and tool records in authorized private host history where accessible. A native search result obtained after begin is not part of that immutable preparation. Do not backdate it, manufacture a native receipt, or reconstruct a tool response from a citation. A later ordinary preparation can include the exact retained source record if available; distinguish prior exposure from current exposure. The original response and any missing decision binding remain recoverable through the existing finish interface. A host that can capture the tool response directly should use that capability rather than model transcription.

Direct Tracer HTTPS retrieval remains available where functional. The [v0.1 host capture companion](../TRACER_HOST_ACADEMIC_RETRIEVAL_v0.1/README.md) remains optional where a host-bound callback can capture extracted source text. Neither path should misrepresent its provenance. An ordinary context block is not an academic: receipt. Native web search to SQLite transfer remains unimplemented, and provider delivery is not established by packet construction.

No new event type, schema, database, kernel, gate, capture switch, or provider dependency. No automatic tool invocation or inference-boundary integration is claimed. No package replacement or migration. See VERIFICATION.txt for the exact scope tested.

Run the helper's mechanical tests with:

    python -m unittest discover -v
