from __future__ import annotations

import json

import httpx
import pytest

from connectors.feedoracle_mcp import (
    FeedOracleMCP,
    MCPProtocolError,
    MCPToolError,
)


def _response(request: httpx.Request, result: dict):
    payload = json.loads(request.content)
    return httpx.Response(
        200,
        json={"jsonrpc": "2.0", "id": payload["id"], "result": result},
    )


def _is_notification(payload: dict) -> bool:
    """MCP notifications carry no id and expect no result body."""
    return "id" not in payload


def test_complete_content_is_preserved():
    long_value = "x" * 5000

    def handler(request: httpx.Request):
        payload = json.loads(request.content)
        if _is_notification(payload):
            return httpx.Response(202)
        if payload["method"] == "initialize":
            return _response(request, {"protocolVersion": "2025-03-26"})
        return _response(
            request,
            {
                "content": [{"type": "text", "text": json.dumps({"value": long_value})}],
                "isError": False,
            },
        )

    with FeedOracleMCP(
        "https://example.test/mcp", transport=httpx.MockTransport(handler)
    ) as client:
        result = client.call_tool("demo", {})
    assert result.data["value"] == long_value
    assert len(result.content_text) > 5000


def test_json_rpc_error_fails_closed():
    def handler(request: httpx.Request):
        payload = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "jsonrpc": "2.0",
                "id": payload["id"],
                "error": {"code": -32603, "message": "boom"},
            },
        )

    with FeedOracleMCP(
        "https://example.test/mcp", transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(MCPProtocolError):
            client.initialize()


def test_mcp_is_error_fails_closed():
    def handler(request: httpx.Request):
        payload = json.loads(request.content)
        if _is_notification(payload):
            return httpx.Response(202)
        if payload["method"] == "initialize":
            return _response(request, {"protocolVersion": "2025-03-26"})
        return _response(
            request,
            {
                "content": [{"type": "text", "text": "failure"}],
                "isError": True,
            },
        )

    with FeedOracleMCP(
        "https://example.test/mcp", transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(MCPToolError):
            client.call_tool("demo", {})


@pytest.mark.parametrize(
    "endpoint",
    ["http://example.test/mcp", "file:///tmp/mcp", "https://user:pass@example.test/mcp"],
)
def test_unsafe_endpoint_is_rejected(endpoint):
    with pytest.raises(ValueError):
        FeedOracleMCP(endpoint)
