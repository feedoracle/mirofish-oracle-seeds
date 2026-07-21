"""The ingestion narrative must survive MiroFish chunking and stay honest."""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from mirofish_chunker import split_text_into_chunks

from seeds.generate_seed import CollectedRecord, build_manifest, render_markdown
from seeds.narrative import MAX_NARRATIVE_CHARS, render_paragraph, render_section
from seeds.scenarios import SCENARIOS

FIXTURE_DATA = {
    "token_symbol": "RLUSD",
    "mica_status": "register_entry_pending",
    "reason_code": "TOKEN_REGISTER_CONFIRMATION_PENDING",
    "peg_deviation_bps": 3.5,
    "reserve_quality": None,
    "listed": False,
    "coverage": "unknown",
    "issuer": "Ripple",
    "as_of": "2026-07-21T08:50:01Z",
    "nested": {"jurisdiction": "EU", "confidence": 0.82},
}


def _paragraph(data=None, arguments=None, tool="mica_status"):
    return render_paragraph(
        1, tool, "feedoracle_core", arguments or {"token_symbol": "RLUSD"},
        FIXTURE_DATA if data is None else data, {"observed_at": "2026-07-21T09:00:00Z"},
    )


def test_paragraph_is_within_budget_and_ends_with_a_period():
    paragraph = _paragraph()
    assert len(paragraph) <= MAX_NARRATIVE_CHARS
    assert paragraph.endswith(".")


def test_paragraph_is_deterministic():
    assert _paragraph() == _paragraph()


def test_numbers_are_copied_verbatim():
    paragraph = _paragraph()
    assert "3.5" in paragraph
    assert "0.82" in paragraph


def test_null_false_and_unknown_are_distinguished():
    paragraph = render_paragraph(
        1, "t", "feedoracle_core", {"token_symbol": "X"},
        {"a_null": None, "b_false": False, "c_unknown": "unknown"}, None,
    )
    assert "not reported: a_null" in paragraph
    assert "b_false false" in paragraph
    assert "c_unknown unknown" in paragraph


def test_missing_key_is_not_invented():
    paragraph = render_paragraph(1, "t", "feedoracle_core", {"token_symbol": "X"}, {"only": "value"}, None)
    assert "absent_field" not in paragraph
    assert "only value" in paragraph


def test_missing_timestamp_is_stated():
    paragraph = render_paragraph(1, "t", "feedoracle_core", {"token_symbol": "X"}, {"a": 1}, None)
    assert "reports no observation timestamp" in paragraph


def test_no_compliance_verdict_wording():
    paragraph = _paragraph()
    lowered = paragraph.lower()
    for forbidden in ("is compliant", "proves", "verified by", "guaranteed", "certified"):
        assert forbidden not in lowered
    assert "not a compliance verdict" in lowered


def test_paragraph_is_one_sentence_without_internal_chunk_separators():
    """The atomicity guarantee: MiroFish prefers '.\n' and '\n\n' over '. ',
    so a paragraph free of the later markers can only be cut at its own edges."""
    from seeds.narrative import CHUNK_SPLIT_MARKERS

    for data in (FIXTURE_DATA, {"a": 1}, {}, {"only": None}):
        paragraph = _paragraph(data)
        assert paragraph.endswith(".")
        interior = paragraph[:-1]
        for marker in CHUNK_SPLIT_MARKERS:
            assert marker not in interior, f"{marker!r} would allow a mid-record split"


def test_values_containing_separators_are_omitted():
    paragraph = render_paragraph(
        1, "t", "feedoracle_core", {"token_symbol": "X"},
        {"prose": "First sentence. Second sentence", "cjk": "\u8bf4\u660e\u3002\u7ee7\u7eed", "ok": "plain"}, None,
    )
    assert "Second sentence" not in paragraph
    assert "\u7ee7\u7eed" not in paragraph
    assert "ok plain" in paragraph


def test_secrets_and_internal_fields_are_never_rendered():
    paragraph = render_paragraph(
        1, "t", "feedoracle_core", {"token_symbol": "X"},
        {"api_key": "fo_secret", "internal_host": "10.0.0.5", "port": 13209, "ok": "yes"}, None,
    )
    for leak in ("fo_secret", "10.0.0.5", "13209"):
        assert leak not in paragraph
    assert "ok yes" in paragraph


def test_long_values_are_omitted_not_truncated():
    long_value = "L" * 300
    paragraph = render_paragraph(1, "t", "feedoracle_core", {"token_symbol": "X"},
                                 {"blob": long_value, "short": "keep"}, None)
    assert "L" * 100 not in paragraph
    assert "LLL" not in paragraph
    assert "short keep" in paragraph


def test_cjk_and_long_urls_stay_within_budget():
    data = {
        "note_cjk": "稳定币合规状态说明" * 3,
        "url": "https://example.test/" + "p" * 200,
        "n": 12345678901234567890,
    }
    paragraph = render_paragraph(1, "t", "feedoracle_core", {"token_symbol": "X"}, data, None)
    assert len(paragraph) <= MAX_NARRATIVE_CHARS
    assert "12345678901234567890" in paragraph


def test_many_fields_still_fit_by_dropping_not_cutting():
    data = {f"field_{i:02d}": f"value_{i:02d}" for i in range(60)}
    paragraph = render_paragraph(1, "t", "feedoracle_core", {"token_symbol": "X"}, data, None)
    assert len(paragraph) <= MAX_NARRATIVE_CHARS
    assert paragraph.endswith("not a compliance verdict.")
    assert "value_0" in paragraph  # kept fields are complete


def _records(signing_material, count=5):
    _, make_receipt = signing_material
    out = []
    for i in range(count):
        arguments = {"token_symbol": f"TK{i}"}
        out.append(
            CollectedRecord(
                endpoint_key="feedoracle_core",
                endpoint_url="https://mcp.feedoracle.io/mcp",
                tool=f"tool_{i}",
                arguments=arguments,
                data=dict(FIXTURE_DATA, token_symbol=f"TK{i}", payload="P" * 4000),
                content_sha256="sha256:" + f"{i}" * 64,
                receipt=make_receipt(arguments, tool=f"tool_{i}"),
                verification={
                    "valid": True, "classical_valid": True, "pqc_required": False,
                    "pqc_valid": None, "input_hash_valid": True,
                    "canonical_sha256": "sha256:" + "3" * 64, "issues": [],
                },
            )
        )
    return out


def _seed(signing_material):
    manifest = build_manifest(
        "usdt_mica_market_stress",
        SCENARIOS["usdt_mica_market_stress"],
        _records(signing_material),
        datetime(2026, 7, 21, 12, 0, tzinfo=timezone.utc),
    )
    return manifest, render_markdown(manifest)


def test_every_narrative_paragraph_survives_mirofish_chunking(signing_material):
    manifest, seed = _seed(signing_material)
    chunks = split_text_into_chunks(seed)
    paragraphs = [p for p in render_section(manifest["records"]) if p.strip()]
    assert paragraphs, "no narrative rendered"
    for paragraph in paragraphs:
        assert any(paragraph in chunk for chunk in chunks), (
            "paragraph was split across chunks: " + paragraph[:80]
        )


def test_seed_has_both_sections_and_narrative_precedes_json(signing_material):
    _, seed = _seed(signing_material)
    assert "## Ingestion narrative" in seed
    assert "## Raw audit appendix" in seed
    assert seed.index("## Ingestion narrative") < seed.index("## Raw audit appendix")


def test_raw_appendix_keeps_every_byte(signing_material):
    manifest, seed = _seed(signing_material)
    for record in manifest["records"]:
        assert "P" * 4000 in seed
        assert json.dumps(record["arguments"], indent=2, sort_keys=True, ensure_ascii=False) in seed


def test_seed_is_byte_identical_for_identical_input(signing_material):
    _, first = _seed(signing_material)
    _, second = _seed(signing_material)
    assert first == second


def test_local_hash_boundary_is_stated(signing_material):
    _, seed = _seed(signing_material)
    assert "is not itself signed by the server receipt" in seed


def test_budget_is_derived_from_the_upstream_chunk_geometry():
    from seeds.narrative import (
        MAX_NARRATIVE_CHARS,
        MIROFISH_CHUNK_OVERLAP,
        MIROFISH_CHUNK_SIZE,
    )

    hard_edge = MIROFISH_CHUNK_SIZE - MIROFISH_CHUNK_OVERLAP - len("\n\n")
    assert MAX_NARRATIVE_CHARS <= hard_edge
    assert MAX_NARRATIVE_CHARS <= 450  # operator requirement


def test_no_chunk_cut_falls_inside_a_record(signing_material):
    """Cuts happen at chunk *ends*; chunk starts only replay the 50-char overlap.

    So the property that matters is: no chunk ends in the middle of a record.
    """
    manifest, seed = _seed(signing_material)
    chunks = split_text_into_chunks(seed)
    paragraphs = [p for p in render_section(manifest["records"]) if p.strip()]
    spans = [(seed.index(p), seed.index(p) + len(p)) for p in paragraphs]
    cursor = 0
    for chunk in chunks:
        start = seed.find(chunk, max(0, cursor - 80))
        end = start + len(chunk)
        for begin, finish in spans:
            assert not (begin < end < finish), (
                f"a chunk ends inside a record at offset {end}"
            )
        cursor = end
