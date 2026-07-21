#!/usr/bin/env python3
"""Generate a verified pre-ingestion Markdown seed and provenance sidecar."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import tempfile
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from jsonschema import ValidationError, validate

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from connectors.feedoracle_mcp import FeedOracleMCP, MCPError, ToolCallResult
from connectors.oracle_registry import get_endpoint
from connectors.receipt_verifier import fetch_jwks, verify_receipt
from seeds.narrative import MAX_NARRATIVE_CHARS, render_section
from seeds.scenarios import SCENARIOS, Scenario


MIROFISH_COMMIT = "4ebb2ed6e9d33e12b6c06e59789ca6a14cd74661"
ADAPTER_VERSION = "2.0.0"


@dataclass(frozen=True)
class CollectedRecord:
    endpoint_key: str
    endpoint_url: str
    tool: str
    arguments: dict[str, Any]
    data: Any
    content_sha256: str
    receipt: dict[str, Any]
    verification: dict[str, Any]


ClientFactory = Callable[[str, str | None], FeedOracleMCP]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _format_time(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _schema_by_name(tools: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {
        str(tool["name"]): tool
        for tool in tools
        if isinstance(tool.get("name"), str)
    }


def collect(
    scenario: Scenario,
    *,
    api_key: str | None = None,
    client_factory: ClientFactory | None = None,
    jwks_by_url: dict[str, dict[str, Any]] | None = None,
) -> list[CollectedRecord]:
    """Collect every requested tool result or raise without writing an artifact."""
    factory = client_factory or (lambda url, key: FeedOracleMCP(url, key))
    supplied_jwks = jwks_by_url or {}
    clients: dict[str, FeedOracleMCP] = {}
    schemas: dict[str, dict[str, dict[str, Any]]] = {}
    records: list[CollectedRecord] = []
    try:
        for request in scenario.requests:
            endpoint = get_endpoint(request.endpoint)
            if request.endpoint not in clients:
                client = factory(endpoint.url, api_key)
                clients[request.endpoint] = client
                schemas[request.endpoint] = _schema_by_name(client.list_tools())
            client = clients[request.endpoint]
            tool_schema = schemas[request.endpoint].get(request.tool)
            if not tool_schema:
                raise MCPError(
                    f"Required tool {request.tool!r} is not advertised by {endpoint.url}"
                )
            try:
                validate(request.arguments, tool_schema.get("inputSchema", {"type": "object"}))
            except ValidationError as exc:
                raise MCPError(
                    f"Arguments for {request.tool!r} do not match its live schema: {exc.message}"
                ) from exc

            result: ToolCallResult = client.call_tool(request.tool, request.arguments)
            if result.receipt is None:
                raise MCPError(f"Tool {request.tool!r} returned no grounding receipt")
            jwks = supplied_jwks.get(endpoint.jwks_url)
            if jwks is None:
                jwks = fetch_jwks(endpoint.jwks_url)
                supplied_jwks[endpoint.jwks_url] = jwks
            # Credentials travel in a header, so the signed input_hash covers
            # exactly the public arguments. One verification, no retry.
            verification = verify_receipt(result.receipt, request.arguments, jwks)
            if not verification.valid:
                raise MCPError(
                    f"Receipt verification failed for {request.tool!r}: "
                    + "; ".join(verification.issues)
                )
            records.append(
                CollectedRecord(
                    endpoint_key=request.endpoint,
                    endpoint_url=endpoint.url,
                    tool=request.tool,
                    arguments=dict(request.arguments),
                    data=result.data,
                    content_sha256="sha256:"
                    + hashlib.sha256(result.content_text.encode("utf-8")).hexdigest(),
                    receipt=result.receipt,
                    verification=verification.to_dict(),
                )
            )
    finally:
        for client in clients.values():
            client.close()
    return records


def build_manifest(
    scenario_key: str,
    scenario: Scenario,
    records: list[CollectedRecord],
    generated_at: datetime,
) -> dict[str, Any]:
    return {
        "schema": "mirofish.pre_ingestion_seed.provenance.v1",
        "adapter_version": ADAPTER_VERSION,
        "generated_at": _format_time(generated_at),
        "mirofish": {
            "repository": "https://github.com/666ghj/MiroFish",
            "tested_commit": MIROFISH_COMMIT,
            "integration_type": "manual_pre_ingestion_markdown_upload",
            "runtime_mcp_access": False,
        },
        "scenario": {
            "key": scenario_key,
            "title": scenario.title,
            "hypothesis": scenario.hypothesis,
            "simulation_requirement": scenario.simulation_requirement,
        },
        "records": [asdict(record) for record in records],
    }


def render_markdown(manifest: dict[str, Any]) -> str:
    scenario = manifest["scenario"]
    lines = [
        f"# MiroFish pre-ingestion seed: {scenario['title']}",
        "",
        "> Unofficial adapter output. Data was collected before ingestion. MiroFish runtime agents",
        "> do not receive MCP access from this file. A valid receipt proves receipt integrity; it",
        "> does not turn evidence indicators into legal, financial, or regulatory conclusions.",
        "",
        "## Compatibility and provenance",
        "",
        f"- Adapter version: `{manifest['adapter_version']}`",
        f"- Generated: `{manifest['generated_at']}`",
        f"- Tested MiroFish commit: `{manifest['mirofish']['tested_commit']}`",
        "- Flow: FeedOracle MCP call → local verification → Markdown seed → manual MiroFish upload",
        "- Runtime MCP access: **No**",
        "",
        "## Hypothesis",
        "",
        scenario["hypothesis"],
        "",
        "## Simulation requirement",
        "",
        scenario["simulation_requirement"],
        "",
        "## Ingestion narrative",
        "",
        "Each paragraph below is a self-contained statement generated from the collected",
        "response by fixed templates. No value is inferred, summarised or rounded. The",
        "complete raw responses follow in the audit appendix.",
        "",
    ]
    lines.extend(render_section(manifest["records"]))
    lines.extend(
        [
            "## Raw audit appendix",
            "",
            "Complete, unmodified responses with receipts and verification results. The",
            "adapter content hash covers the payload the adapter stored; it is computed",
            "locally and is not itself signed by the server receipt.",
            "",
        ]
    )
    for index, record in enumerate(manifest["records"], 1):
        verification = record["verification"]
        lines.extend(
            [
                f"### {index}. `{record['tool']}`",
                "",
                f"- Endpoint: `{record['endpoint_url']}`",
                f"- Receipt call ID: `{record['receipt'].get('call_id', 'unknown')}`",
                f"- Receipt observed at: `{record['receipt'].get('observed_at', 'unknown')}`",
                f"- ES256K valid: `{str(verification['classical_valid']).lower()}`",
                f"- ML-DSA-65 valid: `{str(verification['pqc_valid']).lower()}`",
                f"- Input hash valid: `{str(verification['input_hash_valid']).lower()}`",
                f"- Adapter content hash: `{record['content_sha256']}`",
                "",
                "Arguments:",
                "",
                "```json",
                json.dumps(record["arguments"], indent=2, sort_keys=True, ensure_ascii=False),
                "```",
                "",
                "Result:",
                "",
                "```json",
                json.dumps(record["data"], indent=2, sort_keys=True, ensure_ascii=False, default=str),
                "```",
                "",
            ]
        )
    lines.extend(
        [
            "## Interpretation boundary",
            "",
            "The records above are source observations. The hypothesis and every event produced by",
            "the simulation remain simulated. Human review is required for regulated, legal, or",
            "irreversible decisions.",
            "",
        ]
    )
    return "\n".join(lines)


def _atomic_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except Exception:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass
        raise


def generate(
    scenario_key: str,
    *,
    output: Path,
    api_key: str | None = None,
    generated_at: datetime | None = None,
) -> tuple[Path, Path]:
    try:
        scenario = SCENARIOS[scenario_key]
    except KeyError as exc:
        raise ValueError(f"Unknown scenario: {scenario_key}") from exc
    records = collect(scenario, api_key=api_key)
    manifest = build_manifest(scenario_key, scenario, records, generated_at or _utc_now())
    markdown = render_markdown(manifest)
    sidecar = output.with_suffix(".provenance.json")
    _atomic_write(output, markdown)
    _atomic_write(
        sidecar,
        json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False, default=str) + "\n",
    )
    return output, sidecar


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Generate a verified, unofficial pre-ingestion seed for MiroFish."
    )
    parser.add_argument("--scenario", "-s", choices=sorted(SCENARIOS))
    parser.add_argument("--output", "-o", type=Path)
    parser.add_argument("--api-key", help="Prefer FEEDORACLE_API_KEY to avoid shell history")
    parser.add_argument("--list", "-l", action="store_true")
    args = parser.parse_args(argv)
    if args.list or not args.scenario:
        for key, scenario in sorted(SCENARIOS.items()):
            print(f"{key:30s} {scenario.title}")
        return 0
    output = args.output or Path("output") / f"seed_{args.scenario}.md"
    try:
        markdown, sidecar = generate(
            args.scenario, output=output, api_key=args.api_key
        )
    except (MCPError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Wrote verified seed: {markdown}")
    print(f"Wrote provenance:    {sidecar}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
