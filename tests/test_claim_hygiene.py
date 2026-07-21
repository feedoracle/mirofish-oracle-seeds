"""Claim hygiene: the repository must not reintroduce retired or unprovable claims."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ["README.md", "README-ZH.md", "SECURITY.md", "CHANGELOG.md", ".env.example",
        "examples/README.md", "docs/FOLLOW_UP_RECEIPT_OUTPUT_BINDING.md"]

#: Never acceptable in any form: retired inventory and pricing figures.
HARD_FORBIDDEN = [
    "484 mcp tools", "484 tools", "44 oracle servers", "44 servers",
    "500 free units", "500 free welcome units", "welcome units",
]

#: Forbidden as an assertion, but legitimate inside an explicit denial such as
#: "this is not an official MiroFish service". A plain substring ban would flag
#: our own disclaimers, so each hit is judged in the sentence it appears in.
FORBIDDEN_AS_ASSERTION = [
    "real-time mirofish", "native mcp integration", "official mirofish",
    "verified by mirofish", "endorsed by", "guaranteed", "tamper-proof",
    "every output is signed", "every result signed", "all results verified",
    "all routes payable", "no human needed", "fully autonomous",
    "regulatory verdict", "is compliant", "proves the exact",
]

#: Markers that turn a sentence into a denial, in both documentation languages.
NEGATION_MARKERS = (
    "not ", "never", "no ", "without", "neither", "nor ", "cannot", "can not",
    "does not", "do not", "is not", "are not", "refus", "forbid", "impermissible",
    "must not", "makes no", "out of scope",
    "\u4e0d", "\u975e", "\u65e0", "\u6ca1\u6709", "\u5e76\u975e", "\u4e0d\u4f1a", "\u4e0d\u80fd", "\u4e0d\u505a", "\u4e0d\u6784\u6210", "\u4e0d\u58f0\u79f0",
)

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?\u3002\uff01\uff1f])\s+")
_LIST_MARKER = re.compile(r"^\s*(?:[>*-]|\d+\.)\s*", re.MULTILINE)


def _sentences(text: str) -> list[str]:
    """Split into sentences after unwrapping soft line breaks.

    Markdown wraps prose across lines, so splitting on newlines would separate
    a denial from the claim it denies ("this is not\nan official service") and
    the check would then flag our own disclaimer.
    """
    sentences: list[str] = []
    for block in re.split(r"\n\s*\n", text):
        unwrapped = " ".join(_LIST_MARKER.sub(" ", block).split())
        sentences.extend(
            part.strip() for part in _SENTENCE_SPLIT.split(unwrapped) if part.strip()
        )
    return sentences


def _is_denial(sentence: str) -> bool:
    lowered = sentence.lower()
    return any(marker in lowered for marker in NEGATION_MARKERS)

#: Output-binding phrasings that the upstream output_hash defect forbids.
FORBIDDEN_PATTERNS = [
    r"receipt\s+\w*\s*proves?\s+the\s+(exact\s+)?(returned\s+)?output",
    r"cryptographically\s+binds?\s+the\s+delivered\s+content",
    r"output[-_ ]binding\s+(is\s+)?(guaranteed|proven)",
]


def _text(name: str) -> str:
    return (ROOT / name).read_text(encoding="utf-8")


def test_retired_inventory_and_pricing_figures_are_gone():
    offenders = []
    for name in DOCS:
        lowered = _text(name).lower()
        for phrase in HARD_FORBIDDEN:
            if phrase in lowered:
                offenders.append(f"{name}: {phrase!r}")
    assert not offenders, offenders


def test_no_forbidden_claim_is_ever_asserted():
    """Judged per sentence: a denial may name the claim, an assertion may not."""
    offenders = []
    for name in DOCS:
        for sentence in _sentences(_text(name)):
            lowered = sentence.lower()
            for phrase in FORBIDDEN_AS_ASSERTION:
                if phrase in lowered and not _is_denial(sentence):
                    offenders.append(f"{name}: {phrase!r} asserted in: {sentence[:90]}")
    assert not offenders, offenders


def test_no_output_binding_claims():
    offenders = []
    for name in DOCS:
        for sentence in _sentences(_text(name)):
            lowered = sentence.lower()
            for pattern in FORBIDDEN_PATTERNS:
                if re.search(pattern, lowered) and not _is_denial(sentence):
                    offenders.append(f"{name}: {pattern} in: {sentence[:90]}")
    assert not offenders, offenders


def test_source_files_carry_no_retired_claims():
    offenders = []
    for path in list((ROOT / "seeds").glob("*.py")) + list((ROOT / "connectors").glob("*.py")):
        lowered = path.read_text(encoding="utf-8").lower()
        for phrase in ("484", "44 oracle", "welcome units", "guaranteed", "tamper-proof"):
            if phrase in lowered:
                offenders.append(f"{path.name}: {phrase!r}")
    assert not offenders, offenders


def test_unofficial_notice_is_at_the_top_of_both_readmes():
    for name, marker in (("README.md", "Independent, unofficial third-party adapter"),
                         ("README-ZH.md", "非官方、独立第三方项目")):
        head = _text(name)[:1200]
        assert marker in head, f"{name} lacks a prominent independence notice"


def test_compatibility_claim_is_developed_against_not_ingestion_tested():
    """The full upload path needs external LLM/Zep credentials and was not run."""
    for name, allowed, forbidden in (
        ("README.md", "Developed against MiroFish commit", "ingestion-tested against"),
        ("README-ZH.md", "developed against", "端到端上传测试"),
    ):
        text = _text(name)
        assert allowed in text
        assert forbidden not in text


def test_readmes_declare_the_same_claims():
    english, chinese = _text("README.md"), _text("README-ZH.md")
    parity = [
        ("pinned commit", "4ebb2ed6e9d33e12b6c06e59789ca6a14cd74661", "4ebb2ed6e9d33e12b6c06e59789ca6a14cd74661"),
        ("no runtime MCP", "receive no\n> MCP access", "不会通过本仓库获得任何 MCP 访问权限"),
        ("no compliance verdict", "No compliance verdict", "不构成合规判定"),
        ("output-hash boundary", "does not bind the returned payload", "不能绑定返回的响应内容"),
        ("local hash boundary", "not\nitself signed by the server receipt", "并没有\n被服务端 receipt 签名"),
        ("header auth", "X-API-Key", "X-API-Key"),
        ("free endpoints", "free FeedOracle endpoints", "免费\n  FeedOracle 端点"),
        ("no endorsement", "Shanda Group is claimed", "盛大集团存在任何隶属关系"),
    ]
    missing = []
    for label, en_marker, zh_marker in parity:
        if en_marker not in english:
            missing.append(f"EN missing {label}")
        if zh_marker not in chinese:
            missing.append(f"ZH missing {label}")
    assert not missing, missing


def test_all_five_scenarios_are_documented_in_both_languages():
    from seeds.scenarios import SCENARIOS

    english, chinese = _text("README.md"), _text("README-ZH.md")
    for key in SCENARIOS:
        assert key in english, f"{key} missing from README.md"
        assert key in chinese, f"{key} missing from README-ZH.md"


def test_env_example_holds_no_credential_and_no_free_unit_promise():
    text = _text(".env.example")
    assert not re.search(r"fo_[A-Za-z0-9]{6,}", text), "looks like a real key"
    lowered = text.lower()
    for phrase in ("500", "free units", "welcome"):
        assert phrase not in lowered
    assert "X-API-Key" in text


def test_gitignore_protects_env_files():
    ignore = _text(".gitignore")
    for rule in (".env", ".env.*", "!.env.example"):
        assert rule in ignore.splitlines(), f"missing .gitignore rule {rule}"
