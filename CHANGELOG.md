# Changelog

## 2.0.0 - 2026-07-21

Repositioned as an independent, unofficial pre-ingestion adapter.

### Adapter

- Discover tools live and validate scenario arguments against the advertised
  JSON Schema before any call.
- Fail closed on HTTP, JSON-RPC, envelope and tool errors; write no artifact
  when any required step fails.
- Verify grounding receipts: ES256K against the published FeedOracle JWKS,
  ML-DSA-65 required from receipt version 0.4, plus an input-hash check.
- Complete the MCP lifecycle with notifications/initialized and follow
  tools/list nextCursor pagination with fail-closed cursor handling.
- Send the optional credential as an X-API-Key header instead of a tool
  argument, which the advertised schemas reject and which would break the
  signed input_hash.
- Render a MiroFish-aware seed: a narrative section whose records survive the
  upstream 500-character chunking, followed by the complete raw audit appendix
  and a provenance sidecar.

### Documentation

- State the independence, data flow and interpretation boundaries in English
  and Simplified Chinese, with claim parity enforced by tests.
- Record that the server-side receipt output_hash does not bind the returned
  payload, and make no output-binding claim anywhere.
- Remove the retired inventory, pricing and free-unit claims.
- Complete the MIT licence text so the licence is detected.

### Repository

- Restore .env protection and keep .env.example credential-free.
- Run the suite as `python -m pytest` so a fresh checkout can import the
  packages.
- Add deterministic offline tests and CI on Python 3.11 and 3.12.
