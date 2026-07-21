"""MCP lifecycle: initialize -> notifications/initialized -> tools/*, and pagination."""

from __future__ import annotations

import json

import httpx
import pytest

from connectors.feedoracle_mcp import (
    MAX_TOOL_PAGES,
    FeedOracleMCP,
    MCPProtocolError,
)


def _client(handler):
    return FeedOracleMCP("https://example.test/mcp", transport=httpx.MockTransport(handler))


def _ok(request: httpx.Request, result: dict) -> httpx.Response:
    payload = json.loads(request.content)
    return httpx.Response(200, json={"jsonrpc": "2.0", "id": payload["id"], "result": result})


def test_initialize_then_initialized_then_tools_list():
    order: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        order.append(payload["method"])
        if payload["method"] == "notifications/initialized":
            assert "id" not in payload, "a notification must not carry an id"
            return httpx.Response(202)
        if payload["method"] == "initialize":
            return _ok(request, {"protocolVersion": "2025-03-26"})
        return _ok(request, {"tools": []})

    with _client(handler) as client:
        client.list_tools()
    assert order == ["initialize", "notifications/initialized", "tools/list"]
    assert order.count("notifications/initialized") == 1


def test_initialized_is_sent_once_for_many_calls():
    order: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        order.append(payload["method"])
        if payload["method"] == "notifications/initialized":
            return httpx.Response(202)
        if payload["method"] == "initialize":
            return _ok(request, {"protocolVersion": "2025-03-26"})
        if payload["method"] == "tools/list":
            return _ok(request, {"tools": [{"name": "demo"}]})
        return _ok(request, {"content": [{"type": "text", "text": "{}"}]})

    with _client(handler) as client:
        client.list_tools()
        client.call_tool("demo", {})
        client.list_tools()
    assert order.count("initialize") == 1
    assert order.count("notifications/initialized") == 1


def test_failed_initialize_fails_closed_before_any_tool_call():
    order: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        order.append(payload["method"])
        return _ok(request, {})  # no protocolVersion

    with _client(handler) as client:
        with pytest.raises(MCPProtocolError):
            client.list_tools()
    assert order == ["initialize"]


def _paged_handler(pages):
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if payload["method"] == "notifications/initialized":
            return httpx.Response(202)
        if payload["method"] == "initialize":
            return _ok(request, {"protocolVersion": "2025-03-26"})
        cursor = payload.get("params", {}).get("cursor")
        return _ok(request, pages[cursor])

    return handler


def test_single_page():
    pages = {None: {"tools": [{"name": "a"}, {"name": "b"}]}}
    with _client(_paged_handler(pages)) as client:
        assert [t["name"] for t in client.list_tools()] == ["a", "b"]


def test_tool_only_on_last_page_is_found():
    pages = {
        None: {"tools": [{"name": "a"}], "nextCursor": "c1"},
        "c1": {"tools": [{"name": "b"}], "nextCursor": "c2"},
        "c2": {"tools": [{"name": "target"}], "nextCursor": ""},
    }
    with _client(_paged_handler(pages)) as client:
        assert "target" in [t["name"] for t in client.list_tools()]


def test_empty_next_cursor_terminates():
    pages = {None: {"tools": [{"name": "a"}], "nextCursor": ""}}
    with _client(_paged_handler(pages)) as client:
        assert len(client.list_tools()) == 1


def test_repeating_cursor_fails_closed():
    pages = {
        None: {"tools": [{"name": "a"}], "nextCursor": "loop"},
        "loop": {"tools": [{"name": "b"}], "nextCursor": "loop"},
    }
    with _client(_paged_handler(pages)) as client:
        with pytest.raises(MCPProtocolError, match="repeating cursor"):
            client.list_tools()


def test_runaway_pagination_hits_safe_page_limit():
    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        if payload["method"] == "notifications/initialized":
            return httpx.Response(202)
        if payload["method"] == "initialize":
            return _ok(request, {"protocolVersion": "2025-03-26"})
        cursor = payload.get("params", {}).get("cursor") or "0"
        nxt = str(int(cursor) + 1)
        return _ok(request, {"tools": [{"name": f"t{cursor}"}], "nextCursor": nxt})

    with _client(handler) as client:
        with pytest.raises(MCPProtocolError, match="safe page limit"):
            client.list_tools()
    assert MAX_TOOL_PAGES == 50


def test_malformed_page_fails_closed():
    pages = {None: {"tools": "not-a-list"}}
    with _client(_paged_handler(pages)) as client:
        with pytest.raises(MCPProtocolError):
            client.list_tools()


def test_non_string_cursor_fails_closed():
    pages = {None: {"tools": [{"name": "a"}], "nextCursor": 42}}
    with _client(_paged_handler(pages)) as client:
        with pytest.raises(MCPProtocolError, match="non-string nextCursor"):
            client.list_tools()


def test_duplicate_tool_same_schema_is_deduplicated():
    schema = {"type": "object", "properties": {"x": {"type": "string"}}}
    pages = {
        None: {"tools": [{"name": "a", "inputSchema": schema}], "nextCursor": "c1"},
        "c1": {"tools": [{"name": "a", "inputSchema": schema}], "nextCursor": ""},
    }
    with _client(_paged_handler(pages)) as client:
        tools = client.list_tools()
    assert [t["name"] for t in tools] == ["a"]


def test_duplicate_tool_conflicting_schema_fails_closed():
    pages = {
        None: {"tools": [{"name": "a", "inputSchema": {"type": "object"}}], "nextCursor": "c1"},
        "c1": {"tools": [{"name": "a", "inputSchema": {"type": "string"}}], "nextCursor": ""},
    }
    with _client(_paged_handler(pages)) as client:
        with pytest.raises(MCPProtocolError, match="conflicting schemas"):
            client.list_tools()
