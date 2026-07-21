# Follow-up: receipt `output_hash` does not bind the returned output

Status: **observed upstream, not fixed here.** This file exists so the adapter's
wording stays accurate. It is not a change request executed by this repository.

## What was observed

FeedOracle grounding receipts contain an `output_hash` field. In the reviewed
server implementation, the value hashed at that point is a placeholder content
block rather than the payload that was actually returned to the caller. As a
consequence, receipts issued for different tool calls carry an identical
`output_hash`, which was confirmed across a large sample of stored receipts.

Reviewed location: `mcp_base.py`, the receipt-construction call site that passes
the response placeholder into the hashing helper (line ~889 in the reviewed
revision).

## Impact on what a receipt can prove

A FeedOracle receipt does authenticate the receipt fields that were actually
signed — among them the tool name, the observation time, the `input_hash` over
the request arguments, and the verdict. The signature itself is genuine: it is
produced with a private secp256k1 key and verifies against the published JWKS,
and version 0.4 receipts additionally carry a real ML-DSA-65 signature.

A FeedOracle receipt does **not** currently bind the response body. Two calls
that returned different content can carry the same `output_hash`. Therefore no
statement of the form "the receipt proves the exact returned output" is
permissible anywhere in this repository while the defect stands.

## How the adapter deals with it

- The adapter never reads or displays `output_hash` as evidence of the payload.
- It computes its own SHA-256 over the exact content it stores in the seed and
  labels it `content_sha256`. That hash is local and self-asserted: it proves
  the seed was not modified after generation, not that the server returned it.
- Both README files state this boundary in the same words.

## Boundaries of this note

- No production file, database, receipt or service was changed to produce it.
- No historical receipt is re-bound, migrated or re-issued.
- No claim is made that past receipts were, or could retroactively become,
  output-binding.
- A server-side correction belongs in its own change package, scheduled after
  the running production observation window ends. It is out of scope here.
