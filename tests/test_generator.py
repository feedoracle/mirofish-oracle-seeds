from __future__ import annotations

import json
from datetime import datetime, timezone

from connectors.feedoracle_mcp import ToolCallResult
from connectors.oracle_registry import ORACLES
from seeds.generate_seed import (
    CollectedRecord,
    build_manifest,
    collect,
    render_markdown,
)
from seeds.scenarios import SCENARIOS, Scenario, ToolRequest


def _record(signing_material):
    _, make_receipt = signing_material
    arguments = {"token_symbol": "USDT"}
    return CollectedRecord(
        endpoint_key="feedoracle_core",
        endpoint_url="https://mcp.feedoracle.io/mcp",
        tool="mica_status",
        arguments=arguments,
        data={"status": "fixture", "payload": "x" * 3000},
        content_sha256="sha256:" + "1" * 64,
        receipt=make_receipt(arguments, tool="mica_status"),
        verification={
            "valid": True,
            "classical_valid": True,
            "pqc_required": False,
            "pqc_valid": None,
            "input_hash_valid": True,
            "canonical_sha256": "sha256:" + "3" * 64,
            "issues": [],
        },
    )


def test_render_is_deterministic_and_untruncated(signing_material):
    scenario = SCENARIOS["usdt_mica_market_stress"]
    generated_at = datetime(2026, 7, 21, 12, 0, tzinfo=timezone.utc)
    record = _record(signing_material)
    first = render_markdown(
        build_manifest("usdt_mica_market_stress", scenario, [record], generated_at)
    )
    second = render_markdown(
        build_manifest("usdt_mica_market_stress", scenario, [record], generated_at)
    )
    assert first == second
    assert "x" * 3000 in first
    assert "Runtime MCP access: **No**" in first


def test_all_scenarios_reference_known_endpoints_and_unique_calls():
    for scenario in SCENARIOS.values():
        seen = set()
        for request in scenario.requests:
            assert request.endpoint in ORACLES
            identity = (request.endpoint, request.tool, json.dumps(request.arguments, sort_keys=True))
            assert identity not in seen
            seen.add(identity)


def test_collect_discovers_schema_and_verifies_before_return(signing_material):
    jwks, make_receipt = signing_material
    arguments = {"token_symbol": "USDT"}
    scenario = Scenario(
        title="Fixture",
        hypothesis="Fixture",
        simulation_requirement="Fixture",
        requests=(ToolRequest("feedoracle_core", "mica_status", arguments),),
    )

    class FakeClient:
        api_key = None

        def list_tools(self):
            return [
                {
                    "name": "mica_status",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"token_symbol": {"type": "string"}},
                        "required": ["token_symbol"],
                        "additionalProperties": False,
                    },
                }
            ]

        def call_tool(self, tool, supplied_arguments):
            text = json.dumps({"status": "fixture"})
            return ToolCallResult(
                data={"status": "fixture"},
                content_text=text,
                receipt=make_receipt(supplied_arguments, tool=tool),
                raw_result={},
            )

        def close(self):
            pass

    records = collect(
        scenario,
        client_factory=lambda _url, _key: FakeClient(),
        jwks_by_url={"https://feedoracle.io/.well-known/jwks.json": jwks},
    )
    assert len(records) == 1
    assert records[0].verification["valid"] is True


def test_readme_contains_no_old_static_inventory_claims():
    readme = open("README.md", encoding="utf-8").read()
    assert "484 MCP tools" not in readme
    assert "44 oracle servers" not in readme.lower()
    assert "receive no\n> MCP access from this repository" in readme
