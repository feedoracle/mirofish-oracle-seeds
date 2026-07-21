"""Every scenario call must exist and validate against the advertised schemas.

The inventory in tests/fixtures/tool_inventory.json is a frozen, read-only
capture of the three public endpoints. It keeps this check offline and
reproducible; re-capture it when the servers change.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from jsonschema import Draft7Validator, ValidationError, validate

from connectors.feedoracle_mcp import ToolCallResult
from seeds.generate_seed import collect
from seeds.scenarios import SCENARIOS

INVENTORY = json.loads(
    (Path(__file__).resolve().parent / "fixtures" / "tool_inventory.json").read_text()
)["endpoints"]


def _schema(endpoint: str, tool: str):
    for entry in INVENTORY[endpoint]["tools"]:
        if entry["name"] == tool:
            return entry["inputSchema"]
    return None


def _all_requests():
    for key, scenario in sorted(SCENARIOS.items()):
        for request in scenario.requests:
            yield key, request


def test_every_scenario_tool_exists_on_its_endpoint():
    missing = [
        f"{key}: {request.tool} not on {request.endpoint}"
        for key, request in _all_requests()
        if _schema(request.endpoint, request.tool) is None
    ]
    assert not missing, missing


def test_thirteen_distinct_tools_are_referenced():
    distinct = {(request.endpoint, request.tool) for _, request in _all_requests()}
    assert len(distinct) == 13, sorted(distinct)


def test_every_argument_set_validates_against_the_advertised_schema():
    seen, failures = set(), []
    for key, request in _all_requests():
        identity = (request.endpoint, request.tool, json.dumps(request.arguments, sort_keys=True))
        if identity in seen:
            continue
        seen.add(identity)
        schema = _schema(request.endpoint, request.tool)
        try:
            validate(request.arguments, schema)
        except ValidationError as exc:
            failures.append(f"{key}/{request.tool}: {exc.message}")
    # 21 scenario requests, 20 distinct (endpoint, tool, arguments) triples:
    # peg_deviation on USDT is shared by two scenarios. An earlier review note
    # said "18"; that count was assembled by hand and is superseded by this
    # machine-checked one.
    assert len(seen) == 20, f"expected 20 distinct argument sets, got {len(seen)}"
    assert not failures, failures


def test_request_and_distinct_counts_are_stable():
    total = sum(len(scenario.requests) for scenario in SCENARIOS.values())
    distinct = {
        (request.endpoint, request.tool, json.dumps(request.arguments, sort_keys=True))
        for _, request in _all_requests()
    }
    assert (total, len(distinct)) == (21, 20)


def test_credential_would_be_rejected_as_an_argument():
    """Proof for the header decision: the schemas forbid extra properties."""
    rejected = 0
    for _, request in _all_requests():
        schema = _schema(request.endpoint, request.tool)
        if schema.get("additionalProperties") is False:
            with pytest.raises(ValidationError):
                validate(dict(request.arguments, api_key="fo_fake"), schema)
            rejected += 1
    assert rejected >= 13


def test_all_advertised_schemas_are_valid_json_schema():
    for endpoint, entry in INVENTORY.items():
        for tool in entry["tools"]:
            Draft7Validator.check_schema(tool["inputSchema"])


@pytest.mark.parametrize("scenario_key", sorted(SCENARIOS))
def test_scenario_collects_end_to_end_against_fixtures(scenario_key, signing_material):
    jwks, make_receipt = signing_material
    scenario = SCENARIOS[scenario_key]

    class FixtureClient:
        api_key = None

        def __init__(self, endpoint_key):
            self.endpoint_key = endpoint_key

        def list_tools(self):
            return [dict(t) for t in INVENTORY[self.endpoint_key]["tools"]]

        def call_tool(self, tool, arguments):
            payload = {"tool": tool, "status": "fixture", "observed_at": "2026-07-21T09:00:00Z"}
            text = json.dumps(payload)
            return ToolCallResult(
                data=payload,
                content_text=text,
                receipt=make_receipt(arguments, tool=tool),
                raw_result={},
            )

        def close(self):
            pass

    endpoints = iter([r.endpoint for r in scenario.requests])
    records = collect(
        scenario,
        client_factory=lambda url, key: FixtureClient(next(endpoints)),
        jwks_by_url={"https://feedoracle.io/.well-known/jwks.json": jwks},
    )
    assert len(records) == len(scenario.requests)
    assert all(record.verification["valid"] for record in records)
    assert all(record.content_sha256.startswith("sha256:") for record in records)


def test_fixture_inventory_contains_no_credentials():
    raw = (Path(__file__).resolve().parent / "fixtures" / "tool_inventory.json").read_text()
    assert "api_key" not in raw
    assert "fo_" not in raw
