"""Strict JSON-RPC/MCP client used by the pre-ingestion seed adapter."""

from __future__ import annotations

import copy
import json
import os
import uuid
from dataclasses import dataclass
from typing import Any, Mapping
from urllib.parse import urlparse

import httpx


MCP_PROTOCOL_VERSION = "2025-03-26"
MAX_TOOL_PAGES = 50


class MCPError(RuntimeError):
    """Base error for transport, protocol, and tool failures."""


class MCPTransportError(MCPError):
    pass


class MCPProtocolError(MCPError):
    pass


class MCPToolError(MCPError):
    pass


@dataclass(frozen=True)
class ToolCallResult:
    data: Any
    content_text: str
    receipt: dict[str, Any] | None
    raw_result: dict[str, Any]


def _validate_endpoint(endpoint: str) -> None:
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or not parsed.hostname:
        raise ValueError("MCP endpoint must be an absolute HTTPS URL")
    if parsed.username or parsed.password:
        raise ValueError("Credentials must not be embedded in the MCP URL")


class FeedOracleMCP:
    """A minimal fail-closed MCP client.

    It rejects HTTP failures, malformed JSON-RPC envelopes, JSON-RPC errors,
    and MCP tool results marked ``isError``.
    """

    def __init__(
        self,
        endpoint: str = "https://mcp.feedoracle.io/mcp",
        api_key: str | None = None,
        *,
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        _validate_endpoint(endpoint)
        self.endpoint = endpoint
        self.api_key = api_key or os.getenv("FEEDORACLE_API_KEY")
        self.session_id: str | None = None
        self._initialized = False
        self.client = httpx.Client(
            timeout=timeout,
            transport=transport,
            follow_redirects=False,
            headers={"User-Agent": "mirofish-oracle-seeds/2.0"},
        )

    def __enter__(self) -> "FeedOracleMCP":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _auth_headers(self) -> dict[str, str]:
        """Return the credential header, if a key is configured.

        FeedOracle MCP servers read the credential from the ``X-API-Key``
        request header. It is never a tool argument: the advertised tool
        schemas declare ``additionalProperties: false``, so an ``api_key``
        entry inside ``params.arguments`` is rejected and would additionally
        corrupt the receipt's signed ``input_hash``.
        """
        return {"X-API-Key": self.api_key} if self.api_key else {}

    def _call(self, method: str, params: Mapping[str, Any] | None = None) -> dict[str, Any]:
        request_id = uuid.uuid4().hex
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        headers.update(self._auth_headers())
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        payload = {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": method,
            "params": dict(params or {}),
        }
        try:
            response = self.client.post(self.endpoint, json=payload, headers=headers)
            response.raise_for_status()
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            raise MCPTransportError(f"MCP request failed for {method}: {exc}") from exc

        session_id = response.headers.get("mcp-session-id")
        if session_id:
            self.session_id = session_id

        try:
            body = response.json()
        except (json.JSONDecodeError, ValueError) as exc:
            raise MCPProtocolError(f"MCP response for {method} is not JSON") from exc
        if not isinstance(body, dict) or body.get("jsonrpc") != "2.0":
            raise MCPProtocolError(f"Invalid JSON-RPC envelope for {method}")
        if str(body.get("id")) != request_id:
            raise MCPProtocolError(f"JSON-RPC id mismatch for {method}")
        if "error" in body:
            raise MCPProtocolError(f"JSON-RPC error for {method}: {body['error']}")
        if not isinstance(body.get("result"), dict):
            raise MCPProtocolError(f"Missing JSON-RPC result for {method}")
        return body

    def _notify(self, method: str, params: Mapping[str, Any] | None = None) -> None:
        """Send a JSON-RPC notification (no ``id``, no response body expected)."""
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        headers.update(self._auth_headers())
        if self.session_id:
            headers["Mcp-Session-Id"] = self.session_id
        payload = {"jsonrpc": "2.0", "method": method, "params": dict(params or {})}
        try:
            response = self.client.post(self.endpoint, json=payload, headers=headers)
            response.raise_for_status()
        except (httpx.HTTPError, httpx.InvalidURL) as exc:
            raise MCPTransportError(f"MCP notification {method} failed: {exc}") from exc

    def initialize(self) -> dict[str, Any]:
        body = self._call(
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "mirofish-oracle-seeds", "version": "2.0.0"},
            },
        )
        result = body["result"]
        if not result.get("protocolVersion"):
            raise MCPProtocolError("Initialize response omitted protocolVersion")
        # The MCP lifecycle requires the client to confirm initialization before
        # it issues any other request. This is a notification: no id, no result.
        self._notify("notifications/initialized")
        self._initialized = True
        return result

    def _ensure_initialized(self) -> None:
        if not self._initialized:
            self.initialize()

    def list_tools(self) -> list[dict[str, Any]]:
        """Return every advertised tool, following ``nextCursor`` pagination.

        A tool may only be declared missing after the last page was read, so
        pagination is exhausted before the caller decides anything. Repeated or
        malformed cursors fail closed instead of silently truncating the list.
        """
        self._ensure_initialized()
        collected: list[dict[str, Any]] = []
        names: set[str] = set()
        seen_cursors: set[str] = set()
        cursor: str | None = None
        for _ in range(MAX_TOOL_PAGES):
            params = {"cursor": cursor} if cursor else {}
            result = self._call("tools/list", params)["result"]
            tools = result.get("tools")
            if not isinstance(tools, list) or not all(isinstance(tool, dict) for tool in tools):
                raise MCPProtocolError("tools/list returned an invalid tools collection")
            for tool in tools:
                name = tool.get("name")
                if not isinstance(name, str):
                    raise MCPProtocolError("tools/list returned a tool without a name")
                if name in names:
                    previous = next(t for t in collected if t.get("name") == name)
                    if previous.get("inputSchema") != tool.get("inputSchema"):
                        raise MCPProtocolError(
                            f"tools/list advertised {name!r} twice with conflicting schemas"
                        )
                    continue
                names.add(name)
                collected.append(tool)
            next_cursor = result.get("nextCursor")
            if next_cursor in (None, ""):
                return collected
            if not isinstance(next_cursor, str):
                raise MCPProtocolError("tools/list returned a non-string nextCursor")
            if next_cursor in seen_cursors:
                raise MCPProtocolError("tools/list returned a repeating cursor")
            seen_cursors.add(next_cursor)
            cursor = next_cursor
        raise MCPProtocolError(
            f"tools/list exceeded the safe page limit of {MAX_TOOL_PAGES}"
        )

    def call_tool(self, name: str, arguments: Mapping[str, Any] | None = None) -> ToolCallResult:
        self._ensure_initialized()
        # The arguments go on the wire exactly as declared by the scenario.
        # Credentials travel in the X-API-Key header (see _auth_headers), so the
        # bytes hashed into the receipt's input_hash are the public arguments.
        wire_args = copy.deepcopy(dict(arguments or {}))
        result = self._call(
            "tools/call", {"name": name, "arguments": wire_args}
        )["result"]
        if result.get("isError") is True:
            raise MCPToolError(f"Tool {name!r} returned isError=true")

        blocks = result.get("content")
        if not isinstance(blocks, list) or not blocks:
            raise MCPProtocolError(f"Tool {name!r} returned no MCP content blocks")
        texts = [block.get("text") for block in blocks if block.get("type") == "text"]
        if not texts or not all(isinstance(text, str) for text in texts):
            raise MCPProtocolError(f"Tool {name!r} returned no usable text content")
        content_text = "\n".join(texts)
        try:
            data: Any = json.loads(content_text)
        except json.JSONDecodeError:
            data = content_text

        meta = result.get("_meta") if isinstance(result.get("_meta"), dict) else {}
        receipt = meta.get("grounding_receipt")
        if receipt is not None and not isinstance(receipt, dict):
            raise MCPProtocolError(f"Tool {name!r} returned a malformed grounding receipt")
        return ToolCallResult(
            data=data,
            content_text=content_text,
            receipt=receipt,
            raw_result=result,
        )

    def close(self) -> None:
        self.client.close()


def quick_call(
    endpoint: str,
    tool: str,
    args: Mapping[str, Any] | None = None,
    api_key: str | None = None,
) -> Any:
    """Compatibility helper returning only the parsed tool content."""
    with FeedOracleMCP(endpoint, api_key) as client:
        return client.call_tool(tool, args).data
