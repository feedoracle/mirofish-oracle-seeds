"""Deterministic narrative rendering for MiroFish ingestion.

MiroFish splits an uploaded seed into ~500-character chunks and prefers
sentence boundaries (``file_parser.split_text_into_chunks``). Pretty-printed
JSON offers no such boundary, so a JSON-only seed is cut mid-structure and the
resulting chunks carry little meaning.

Every record therefore gets one self-contained prose paragraph placed *before*
the raw JSON. The paragraph is produced by fixed templates from values that are
copied verbatim out of the response. There is no summarisation model, no
inference, and no compliance judgement: if a value is absent, that absence is
stated instead of filled in.
"""

from __future__ import annotations

import json
from typing import Any, Iterable

#: MiroFish chunk geometry (backend/app/config.py:42-44 at commit 4ebb2ed).
MIROFISH_CHUNK_SIZE = 500
MIROFISH_CHUNK_OVERLAP = 50

#: Hard budget per paragraph, derived rather than guessed.
#:
#: Because of the overlap, a chunk window can start up to
#: MIROFISH_CHUNK_OVERLAP characters *before* a paragraph begins. For the
#: paragraph's closing boundary to still fall inside that window, the paragraph
#: plus the overlap plus its "\n\n" terminator must stay below the chunk size.
#: 500 - 50 - 2 = 448 is the hard edge; 400 keeps a deliberate margin so future
#: wording changes cannot silently cross it. The suite proves the property
#: against a verbatim copy of the upstream splitter.
MAX_NARRATIVE_CHARS = 400

#: Longer values are omitted rather than cut, so no statement is ever truncated.
MAX_VALUE_CHARS = 64

#: MiroFish's splitter tries these separators in this exact order and breaks at
#: the last occurrence of the first type it finds. '.\n' and '\n\n' only ever
#: occur at our paragraph boundaries, so a paragraph that contains none of the
#: later markers internally can never be split: the splitter always prefers a
#: paragraph boundary. Every paragraph is therefore a single sentence, and any
#: value carrying one of these markers is omitted rather than inlined.
CHUNK_SPLIT_MARKERS = ("\u3002", "\uff01", "\uff1f", ".\n", "!\n", "?\n", "\n\n", ". ", "! ", "? ")

#: Keys that carry the observation time, in priority order.
_TIME_KEYS = (
    "observed_at", "as_of", "timestamp", "updated_at", "last_updated",
    "generated_at", "checked_at", "date",
)

#: Field names worth reporting first. Everything else keeps document order.
_PRIORITY_KEYS = (
    "status", "mica_status", "dora_status", "verdict", "decision", "state",
    "deviation_bps", "deviation", "peg_deviation", "peg_status",
    "score", "readiness_score", "coverage", "level", "rating", "grade",
    "reserve_quality", "reserve_status", "register_status", "issuer",
    "jurisdiction", "country", "authorisation", "authorization",
    "confidence", "count", "total", "value", "amount", "currency",
    "reason", "reason_code", "note",
)

#: Never place these anywhere near a seed, regardless of what a server returns.
_FORBIDDEN_KEY_PARTS = (
    "api_key", "apikey", "token_secret", "secret", "password", "passwd",
    "authorization", "auth_header", "private", "credential", "cookie",
    "session_id", "internal_host", "internal_url", "upstream", "port",
)

#: Short, stable labels. Endpoint URLs are not repeated in prose.
SOURCE_LABELS = {
    "feedoracle_core": "the FeedOracle compliance evidence endpoint",
    "dora_ampel": "the FeedOracle DORA evidence endpoint",
    "mica_ampel": "the FeedOracle MiCA evidence endpoint",
}

#: How a scenario argument names the subject of a record.
_SUBJECT_KEYS = ("token_symbol", "entity_id", "protocol", "dora_article", "symbol")


def _is_forbidden(path: tuple[str, ...]) -> bool:
    joined = ".".join(path).lower()
    return any(part in joined for part in _FORBIDDEN_KEY_PARTS)


def _format_scalar(value: Any) -> str | None:
    """Render a scalar exactly as it appears, distinguishing null/false/unknown."""
    if value is None:
        return "null (not reported)"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return json.dumps(value)
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return "empty string"
        if len(text) > MAX_VALUE_CHARS or "\n" in text:
            return None  # omitted whole, never cut
        if any(marker in text for marker in CHUNK_SPLIT_MARKERS):
            return None  # would hand the chunker a split point inside a record
        return text
    return None


def _walk_scalars(value: Any, path: tuple[str, ...] = ()) -> Iterable[tuple[tuple[str, ...], Any]]:
    """Yield scalar leaves in deterministic order (sorted keys, list order)."""
    if isinstance(value, dict):
        for key in sorted(value, key=str):
            yield from _walk_scalars(value[key], path + (str(key),))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _walk_scalars(item, path + (f"[{index}]",))
    else:
        yield path, value


def _field_rank(path: tuple[str, ...]) -> tuple[int, int, str]:
    """Rank a field: exact priority name first, then a priority name contained
    in it (``peg_deviation_bps`` ranks with ``deviation``), then everything else.
    Ties break by depth and path so the order is stable."""
    leaf = path[-1].lower() if path else ""
    position = len(_PRIORITY_KEYS)
    exactness = 1
    for index, key in enumerate(_PRIORITY_KEYS):
        if leaf == key:
            position, exactness = index, 0
            break
        if position == len(_PRIORITY_KEYS) and key in leaf:
            position = index
    return position, exactness, len(path), ".".join(path)


def observation_time(data: Any, receipt: dict[str, Any] | None = None) -> str | None:
    """Prefer a timestamp from the payload, fall back to the receipt."""
    if isinstance(data, dict):
        for key in _TIME_KEYS:
            candidate = data.get(key)
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
    for path, value in _walk_scalars(data):
        if path and path[-1].lower() in _TIME_KEYS and isinstance(value, str) and value.strip():
            return value.strip()
    if receipt:
        observed = receipt.get("observed_at")
        if isinstance(observed, str) and observed.strip():
            return observed.strip()
    return None


def subject_of(arguments: dict[str, Any]) -> str:
    for key in _SUBJECT_KEYS:
        value = arguments.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    if not arguments:
        return "the endpoint default scope"
    first = sorted(arguments)[0]
    rendered = _format_scalar(arguments[first])
    return f"{first} {rendered}" if rendered else first


def render_paragraph(
    index: int,
    tool: str,
    endpoint_key: str,
    arguments: dict[str, Any],
    data: Any,
    receipt: dict[str, Any] | None = None,
) -> str:
    """Build one self-contained paragraph of at most ``MAX_NARRATIVE_CHARS``."""
    source = SOURCE_LABELS.get(endpoint_key, "a configured FeedOracle endpoint")
    subject = subject_of(arguments)
    observed = observation_time(data, receipt)

    head = (
        f"Record {index} \u2014 the {tool} check on {subject}, "
        f"collected from {source}"
    )
    time_clause = (
        f"; observation time {observed}"
        if observed
        else "; the response reports no observation timestamp"
    )
    closing = "; values are copied verbatim from the response and are not a compliance verdict."

    candidates: list[tuple[tuple[int, int, str], str, str]] = []
    nulls: list[str] = []
    if isinstance(data, (dict, list)):
        for path, value in _walk_scalars(data):
            if _is_forbidden(path):
                continue
            leaf = path[-1] if path else "value"
            if leaf.lower() in _TIME_KEYS:
                continue
            rendered = _format_scalar(value)
            if rendered is None:
                continue
            if value is None:
                nulls.append(leaf)
                continue
            candidates.append((_field_rank(path), leaf, rendered))
    elif isinstance(data, str):
        rendered = _format_scalar(data)
        if rendered:
            candidates.append(((0, 0, "text"), "text", rendered))

    candidates.sort(key=lambda item: item[0])
    nulls = sorted(dict.fromkeys(nulls))

    def assemble(pairs: list[tuple[str, str]], null_names: list[str]) -> str:
        if pairs:
            body = "; reported values: " + "; ".join(f"{k} {v}" for k, v in pairs)
        else:
            body = "; the response contains no short scalar value to quote"
        if null_names:
            body += "; not reported: " + ", ".join(null_names[:3])
        return head + body + time_clause + closing

    chosen = [(leaf, rendered) for _, leaf, rendered in candidates]
    while True:
        paragraph = assemble(chosen, nulls)
        if len(paragraph) <= MAX_NARRATIVE_CHARS:
            return paragraph
        if chosen:
            chosen.pop()  # drop the lowest-ranked field, never cut a value
            continue
        if nulls:
            nulls = nulls[:-1]
            continue
        # Head alone is over budget only for pathological tool/subject names.
        return (
            f"Record {index} \u2014 a {tool} check was collected from {source}"
            + time_clause
            + closing
        )


def render_section(records: list[dict[str, Any]]) -> list[str]:
    """Render the ingestion narrative, one paragraph per record."""
    lines: list[str] = []
    for index, record in enumerate(records, 1):
        lines.append(
            render_paragraph(
                index,
                record["tool"],
                record["endpoint_key"],
                record["arguments"],
                record["data"],
                record.get("receipt"),
            )
        )
        lines.append("")
    return lines
