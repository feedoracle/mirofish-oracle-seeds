"""Small, explicit registry for the endpoints used by this adapter.

Tool inventories are intentionally discovered at runtime. Static counts become
stale and are not a trust signal.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class OracleEndpoint:
    name: str
    url: str
    jwks_url: str = "https://feedoracle.io/.well-known/jwks.json"


ORACLES: dict[str, OracleEndpoint] = {
    "feedoracle_core": OracleEndpoint(
        name="FeedOracle compliance evidence endpoint",
        url="https://mcp.feedoracle.io/mcp",
    ),
    "dora_ampel": OracleEndpoint(
        name="DORA evidence assessment endpoint",
        url="https://feedoracle.io/ampel/mcp/",
    ),
    "mica_ampel": OracleEndpoint(
        name="MiCA evidence assessment endpoint",
        url="https://feedoracle.io/mica-ampel/mcp/",
    ),
}


def get_endpoint(key: str) -> OracleEndpoint:
    try:
        return ORACLES[key]
    except KeyError as exc:
        raise KeyError(f"Unknown endpoint key: {key}") from exc
