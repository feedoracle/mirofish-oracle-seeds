# Security policy

## Reporting

Please report a suspected vulnerability privately to `security@feedoracle.io`.
Do not include API keys, customer data, private receipts, or wallet material in
a public GitHub issue.

## Operational guidance

- Use `FEEDORACLE_API_KEY`; do not pass keys in shell history or commit them.
- Review generated Markdown before uploading or publishing it.
- Keep the provenance sidecar with the seed if results must be audited later.
- A signature validates the signed receipt. It does not validate legal meaning,
  truth of a hypothetical scenario, or a MiroFish simulation outcome.
- Regenerate seeds when freshness matters. A previous receipt remains
  cryptographically verifiable but may no longer describe the current world.

## Supported versions

Security fixes are applied to the current `main` branch. Version 1.x is not
supported because it accepted partial results, did not verify receipts, and
could emit misleadingly successful output after failed calls.
