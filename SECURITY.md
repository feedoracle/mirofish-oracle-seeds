# Security policy

## Reporting

Please report a suspected vulnerability privately to `security@feedoracle.io`.
Do not include API keys, customer data, private receipts, or wallet material in
a public GitHub issue.

## Operational guidance

- Use `FEEDORACLE_API_KEY`; the adapter sends it as an `X-API-Key` header. Do
  not pass keys on the command line, in shell history, or in a commit.
- Review generated Markdown before uploading or publishing it.
- Keep the provenance sidecar with the seed if results must be audited later.
- A signature validates the receipt fields that were signed. It does not
  validate legal meaning, the truth of a hypothetical scenario, or a MiroFish
  simulation outcome, and it does not bind the returned payload: see
  docs/FOLLOW_UP_RECEIPT_OUTPUT_BINDING.md.
- The adapter's content_sha256 is computed locally. It shows the seed still
  carries what the adapter stored; it is not a server-side attestation.
- Regenerate seeds when freshness matters. A previous receipt remains
  cryptographically verifiable but may no longer describe the current world.

## Supported versions

Security fixes are applied to the current `main` branch. Version 1.x is not
supported because it accepted partial results, did not verify receipts, and
could emit misleadingly successful output after failed calls.
