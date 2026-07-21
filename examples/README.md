# Example output

Run:

```bash
python seeds/generate_seed.py \
  --scenario usdt_mica_market_stress \
  --output output/usdt_mica_market_stress.md
```

The generated Markdown begins with compatibility, provenance, hypothesis, and
simulation-requirement sections. Each complete tool result follows with its
arguments, receipt call ID, observed time, ES256K/ML-DSA verification status,
input-hash status, and adapter-side content hash.

No live output is committed here because it would become stale. The offline
test suite builds deterministic signed fixture output on every CI run and checks
that long results are not truncated.
