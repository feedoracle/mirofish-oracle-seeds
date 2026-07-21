"""Versioned scenarios composed only from tools discovered on their endpoints."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ToolRequest:
    endpoint: str
    tool: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Scenario:
    title: str
    hypothesis: str
    simulation_requirement: str
    requests: tuple[ToolRequest, ...]


SCENARIOS: dict[str, Scenario] = {
    "usdt_mica_market_stress": Scenario(
        title="Hypothetical USDT MiCA market stress",
        hypothesis=(
            "A hypothetical EU trading restriction affects USDT. The hypothesis is "
            "not asserted by the collected evidence."
        ),
        simulation_requirement=(
            "Using the observed evidence as the initial state, simulate a 60-day market "
            "response to a hypothetical EU restriction on USDT. Keep observed facts "
            "separate from simulated events and label uncertainty."
        ),
        requests=(
            ToolRequest("feedoracle_core", "mica_status", {"token_symbol": "USDT"}),
            ToolRequest("feedoracle_core", "mica_status", {"token_symbol": "USDC"}),
            ToolRequest("feedoracle_core", "peg_deviation", {"token_symbol": "USDT"}),
            ToolRequest("feedoracle_core", "reserve_quality", {"token_symbol": "USDT"}),
            ToolRequest("feedoracle_core", "evidence_profile", {"protocol": "tether"}),
        ),
    ),
    "stablecoin_liquidity_shock": Scenario(
        title="Hypothetical stablecoin liquidity shock",
        hypothesis=(
            "A hypothetical redemption shock propagates through stablecoin markets and DeFi."
        ),
        simulation_requirement=(
            "Simulate 14 days of market and protocol reactions after a hypothetical "
            "stablecoin redemption shock. Treat the seed evidence as observations, not "
            "as proof that the hypothetical event occurred."
        ),
        requests=(
            ToolRequest("feedoracle_core", "peg_deviation", {"token_symbol": "USDT"}),
            ToolRequest("feedoracle_core", "peg_deviation", {"token_symbol": "USDC"}),
            ToolRequest("feedoracle_core", "market_liquidity", {"protocol": "aave"}),
            ToolRequest("feedoracle_core", "evidence_leaderboard", {"top_n": 15}),
        ),
    ),
    "rlusd_integrity_review": Scenario(
        title="RLUSD integrity and access review",
        hypothesis=(
            "Observed RLUSD evidence is used to explore operational adoption scenarios; "
            "it is not a certification or investment recommendation."
        ),
        simulation_requirement=(
            "Explore a 30-day institutional adoption scenario for RLUSD. Separate source "
            "observations, agent assumptions, and simulated outcomes."
        ),
        requests=(
            ToolRequest("feedoracle_core", "rlusd_integrity", {}),
            ToolRequest("feedoracle_core", "mica_status", {"token_symbol": "RLUSD"}),
            ToolRequest("feedoracle_core", "reserve_quality", {"token_symbol": "RLUSD"}),
            ToolRequest(
                "feedoracle_core",
                "compliance_preflight",
                {"token_symbol": "RLUSD", "action": "custody", "jurisdiction": "EU"},
            ),
        ),
    ),
    "dora_provider_outage": Scenario(
        title="Hypothetical DORA ICT-provider outage",
        hypothesis=(
            "A hypothetical critical ICT-provider outage affects a demo entity. No real "
            "institution or enforcement action is asserted."
        ),
        simulation_requirement=(
            "Simulate a 30-day operational response to a hypothetical AWS outage affecting "
            "the demo entity. Use the DORA evidence only as starting context and preserve "
            "human approval for regulatory conclusions."
        ),
        requests=(
            ToolRequest("dora_ampel", "readiness_check", {"entity_id": "demo_bank"}),
            ToolRequest("dora_ampel", "gap_report", {"entity_id": "demo_bank"}),
            ToolRequest(
                "dora_ampel",
                "whatif_provider",
                {"entity_id": "demo_bank", "provider_name": "AWS"},
            ),
            ToolRequest(
                "dora_ampel", "regulation_impact", {"dora_article": "dora_art28"}
            ),
        ),
    ),
    "mica_evidence_comparison": Scenario(
        title="MiCA evidence comparison for selected stablecoins",
        hypothesis=(
            "Evidence coverage for selected tokens is compared without declaring legal "
            "compliance or market suitability."
        ),
        simulation_requirement=(
            "Simulate how exchanges, custodians, issuers, and users could respond over 60 "
            "days to different evidence-coverage signals. Do not convert evidence indicators "
            "into legal verdicts."
        ),
        requests=(
            ToolRequest("mica_ampel", "readiness_check", {"token_symbol": "USDT"}),
            ToolRequest("mica_ampel", "readiness_check", {"token_symbol": "USDC"}),
            ToolRequest("mica_ampel", "readiness_check", {"token_symbol": "EURC"}),
            ToolRequest("mica_ampel", "readiness_check", {"token_symbol": "RLUSD"}),
        ),
    ),
}
