"""The credential must travel in the X-API-Key header and nowhere else.

Server reference: FeedOracle MCP servers read ``request.headers["X-API-Key"]``.
Tool schemas declare ``additionalProperties: false``, so an ``api_key`` entry in
``params.arguments`` is both rejected and corrupts the signed ``input_hash``.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
import pytest

from connectors.feedoracle_mcp import FeedOracleMCP, MCPTransportError
from seeds.generate_seed import build_manifest, render_markdown
from seeds.scenarios import SCENARIOS

FAKE_KEY = "fo_fake_key_for_tests_only"


def _recording_transport(seen: list[httpx.Request]):
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        payload = json.loads(request.content)
        if "id" not in payload:  # notification
            return httpx.Response(202)
        if payload["method"] == "initialize":
            result = {"protocolVersion": "2025-03-26"}
        elif payload["method"] == "tools/list":
            result = {"tools": [{"name": "demo", "inputSchema": {"type": "object"}}]}
        else:
            result = {"content": [{"type": "text", "text": "{}"}], "isError": False}
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": payload["id"], "result": result})

    return httpx.MockTransport(handler)


def test_key_is_sent_as_header_and_never_as_argument():
    seen: list[httpx.Request] = []
    with FeedOracleMCP(
        "https://example.test/mcp", api_key=FAKE_KEY, transport=_recording_transport(seen)
    ) as client:
        client.call_tool("demo", {"token_symbol": "USDT"})

    assert seen, "no request captured"
    for request in seen:
        assert request.headers.get("X-API-Key") == FAKE_KEY
        body = json.loads(request.content)
        assert FAKE_KEY not in request.content.decode("utf-8")
        if body["method"] == "tools/call":
            assert body["params"]["arguments"] == {"token_symbol": "USDT"}
            assert "api_key" not in body["params"]["arguments"]


def test_no_auth_header_without_key(monkeypatch):
    monkeypatch.delenv("FEEDORACLE_API_KEY", raising=False)
    seen: list[httpx.Request] = []
    with FeedOracleMCP(
        "https://example.test/mcp", transport=_recording_transport(seen)
    ) as client:
        client.call_tool("demo", {})
    assert seen
    for request in seen:
        assert "X-API-Key" not in request.headers


def test_key_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("FEEDORACLE_API_KEY", FAKE_KEY)
    seen: list[httpx.Request] = []
    with FeedOracleMCP(
        "https://example.test/mcp", transport=_recording_transport(seen)
    ) as client:
        client.initialize()
    assert seen[0].headers.get("X-API-Key") == FAKE_KEY


def test_key_never_appears_in_error_messages():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="upstream failure")

    with FeedOracleMCP(
        "https://example.test/mcp", api_key=FAKE_KEY, transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(MCPTransportError) as excinfo:
            client.initialize()
    assert FAKE_KEY not in str(excinfo.value)
    assert FAKE_KEY not in repr(excinfo.value)


def test_key_never_appears_in_rendered_artifacts(signing_material):
    _, make_receipt = signing_material
    from seeds.generate_seed import CollectedRecord

    arguments = {"token_symbol": "USDT"}
    record = CollectedRecord(
        endpoint_key="feedoracle_core",
        endpoint_url="https://mcp.feedoracle.io/mcp",
        tool="mica_status",
        arguments=arguments,
        data={"status": "fixture"},
        content_sha256="sha256:" + "1" * 64,
        receipt=make_receipt(arguments, tool="mica_status"),
        verification={
            "valid": True, "classical_valid": True, "pqc_required": False,
            "pqc_valid": None, "input_hash_valid": True,
            "canonical_sha256": "sha256:" + "3" * 64, "issues": [],
        },
    )
    manifest = build_manifest(
        "usdt_mica_market_stress",
        SCENARIOS["usdt_mica_market_stress"],
        [record],
        datetime(2026, 7, 21, 12, 0, tzinfo=timezone.utc),
    )
    assert FAKE_KEY not in json.dumps(manifest, default=str)
    assert FAKE_KEY not in render_markdown(manifest)
    assert "api_key" not in json.dumps(manifest, default=str)
