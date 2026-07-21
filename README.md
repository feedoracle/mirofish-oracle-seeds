# MiroFish pre-ingestion seeds from FeedOracle

[![CI](https://github.com/feedoracle/mirofish-oracle-seeds/actions/workflows/ci.yml/badge.svg)](https://github.com/feedoracle/mirofish-oracle-seeds/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

An **unofficial pre-ingestion adapter** that collects selected FeedOracle MCP
responses, verifies their grounding receipts, and renders a Markdown seed that
can be uploaded to MiroFish.

This is not an official MiroFish project. It is not a native or real-time MCP
integration. Current MiroFish runtime agents do not receive MCP tool access from
this adapter.

## Exact data flow

```mermaid
flowchart LR
    A[Scenario definition] --> B[FeedOracle MCP calls]
    B --> C[Receipt and schema verification]
    C --> D[Markdown seed and provenance JSON]
    D --> E[Manual upload to MiroFish]
```

The adapter is tested against MiroFish commit
[`4ebb2ed6e9d33e12b6c06e59789ca6a14cd74661`](https://github.com/666ghj/MiroFish/commit/4ebb2ed6e9d33e12b6c06e59789ca6a14cd74661).
At that commit, MiroFish accepts Markdown files during project creation. The
commit pin describes tested compatibility; it is not an endorsement by the
MiroFish maintainers.

## What version 2 verifies

- Each required tool is advertised by `tools/list` at collection time.
- Scenario arguments satisfy the tool's advertised JSON Schema.
- HTTP errors, JSON-RPC errors, malformed envelopes, and `isError=true` fail the run.
- ES256K signatures are checked against the public FeedOracle JWKS.
- Receipt v0.4+ additionally requires a valid ML-DSA-65 signature.
- The signed `input_hash` must match the arguments sent on the wire.
- Every untruncated content block gets an adapter-side SHA-256 hash.
- No artifact is written if any required call or verification fails.

A valid grounding-receipt signature proves integrity of the signed receipt. The
adapter separately hashes the content it places in the seed. It does not claim
that an evidence indicator is a legal verdict, certification, investment
recommendation, or prediction.

## Install

Python 3.11 or 3.12 is recommended to match the pinned MiroFish backend range.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## Generate a seed

```bash
python seeds/generate_seed.py --list
python seeds/generate_seed.py \
  --scenario usdt_mica_market_stress \
  --output output/usdt_mica_market_stress.md
```

If an API key is required, prefer an environment variable so it does not enter
shell history:

```bash
export FEEDORACLE_API_KEY='...'
python seeds/generate_seed.py --scenario rlusd_integrity_review
```

Successful generation writes two files:

- `*.md` — the complete, human-readable MiroFish seed.
- `*.provenance.json` — machine-readable inputs, receipts, verification results,
  hashes, adapter version, and tested MiroFish commit.

The API key is never written to either artifact.

## Use with MiroFish

1. Run the generator and inspect both output files.
2. Start MiroFish at the pinned commit or validate compatibility with a newer one.
3. Create a MiroFish project and upload the generated `.md` file as seed material.
4. Paste the seed's **Simulation requirement** into the project requirement field.
5. Treat the generated report as a simulation, not as source evidence or a
   regulatory conclusion.

The `.provenance.json` sidecar is for review and audit. MiroFish only needs the
Markdown seed.

## Included scenarios

| Scenario | Purpose |
|---|---|
| `usdt_mica_market_stress` | Hypothetical market response using current evidence as initial state |
| `stablecoin_liquidity_shock` | Hypothetical redemption/liquidity propagation |
| `rlusd_integrity_review` | Operational adoption scenario grounded in RLUSD evidence |
| `dora_provider_outage` | Hypothetical ICT-provider outage for a demo entity |
| `mica_evidence_comparison` | Comparison of evidence signals without legal verdicts |

Scenario definitions and tool calls are in [`seeds/scenarios.py`](seeds/scenarios.py).
There are no static claims about the total size of FeedOracle or OracleNet;
inventories change and are discovered live where needed.

## Reproducible checks

```bash
python -m pip install -r requirements-dev.txt
pytest -q
```

CI runs offline with deterministic mock MCP responses and signing keys. It tests
signature tampering, input-hash tampering, JSON-RPC failure handling, scenario
consistency, complete rendering, and byte-for-byte deterministic output.

## Security boundaries

- Only explicit HTTPS endpoints in `connectors/oracle_registry.py` are used.
- The verifier refuses receipt-supplied JWKS locations other than the configured
  FeedOracle JWKS.
- Redirects are disabled for MCP and JWKS requests.
- Generated artifacts may contain third-party data. Review them before sharing.
- The adapter performs read-only collection. It does not pay, settle, sign
  transactions, invoke MiroFish, or make autonomous decisions.

See [SECURITY.md](SECURITY.md) for reporting and operational guidance.

## Independence and trademarks

MiroFish is maintained by its own project authors. FeedOracle and OracleNet are
independent third-party services. No affiliation, verification, or endorsement
by the MiroFish maintainers is claimed. Product and project names belong to
their respective owners.

## License

MIT. See [LICENSE](LICENSE).
