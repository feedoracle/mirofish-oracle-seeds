"""Repository-level guarantees: optional dependency, links, licence, hygiene."""

from __future__ import annotations

import builtins
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_pqc_dependency_missing_is_handled_without_crashing(signing_material, monkeypatch):
    """Matrix point 16: a v0.3 receipt still verifies when pqcrypto is absent."""
    from connectors import receipt_verifier

    real_import = builtins.__import__

    def blocked(name, *args, **kwargs):
        if name.startswith("pqcrypto"):
            raise ImportError("pqcrypto not installed")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", blocked)
    jwks, make_receipt = signing_material
    arguments = {"token_symbol": "USDT"}

    classic = receipt_verifier.verify_receipt(make_receipt(arguments), arguments, jwks)
    assert classic.valid is True
    assert classic.pqc_valid is None

    hybrid_required = make_receipt(arguments, receipt_version="0.4")
    hybrid_required["pqc_signature"] = {"alg": "ML-DSA-65", "kid": "x", "sig": "AA"}
    degraded = receipt_verifier.verify_receipt(hybrid_required, arguments, jwks)
    assert degraded.valid is False, "a v0.4 receipt must not pass unverified"
    assert degraded.pqc_valid is False


def test_unknown_kid_fails_closed(signing_material):
    from connectors.receipt_verifier import verify_receipt

    jwks, make_receipt = signing_material
    arguments = {"token_symbol": "USDT"}
    receipt = make_receipt(arguments)
    receipt["signature"]["kid"] = "not-in-jwks"
    result = verify_receipt(receipt, arguments, jwks)
    assert result.valid is False
    assert any("not found in JWKS" in issue for issue in result.issues)


def test_untrusted_jwks_url_is_refused():
    from connectors.receipt_verifier import ReceiptVerificationError, fetch_jwks

    with pytest.raises(ReceiptVerificationError):
        fetch_jwks("https://attacker.test/.well-known/jwks.json")


def test_license_is_the_full_mit_text():
    text = (ROOT / "LICENSE").read_text(encoding="utf-8")
    for marker in (
        "MIT License",
        "Permission is hereby granted, free of charge",
        "THE SOFTWARE IS PROVIDED \"AS IS\"",
        "WITHOUT WARRANTY OF ANY KIND",
    ):
        assert marker in text, f"LICENSE lacks {marker!r}; GitHub would not detect MIT"


def test_relative_documentation_links_resolve():
    offenders = []
    for name in ("README.md", "README-ZH.md", "SECURITY.md", "CHANGELOG.md",
                 "examples/README.md", "docs/FOLLOW_UP_RECEIPT_OUTPUT_BINDING.md"):
        path = ROOT / name
        for target in re.findall(r"\]\(([^)#]+)\)", path.read_text(encoding="utf-8")):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            resolved = (path.parent / target).resolve()
            if not resolved.exists():
                offenders.append(f"{name} -> {target}")
    assert not offenders, offenders


def test_no_credential_like_string_is_tracked():
    import subprocess

    tracked = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True
    ).stdout.split()
    pattern = re.compile(r"(fo_[A-Za-z0-9]{12,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|BEGIN [A-Z ]*PRIVATE KEY)")
    offenders = []
    for name in tracked:
        path = ROOT / name
        if not path.is_file():
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if pattern.search(content):
            offenders.append(name)
    assert not offenders, offenders


def test_no_internal_infrastructure_is_published():
    """Shipped code and docs must not name internal hosts or ports.

    Files under tests/ are exempt: they carry such literals on purpose, as
    negative fixtures for the redaction tests. A blanket substring ban would
    flag exactly the check that proves the value is never rendered.
    """
    import subprocess

    tracked = subprocess.run(
        ["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True
    ).stdout.split()
    forbidden = re.compile(r"(127\.0\.0\.1|localhost|:13209|:6515|:7220|:8420|10\.\d+\.\d+\.\d+|192\.168\.)")
    offenders = []
    for name in tracked:
        path = ROOT / name
        if not path.is_file() or path.suffix in {".png", ".jpg"}:
            continue
        if name.startswith("tests/"):
            continue
        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for match in forbidden.finditer(content):
            offenders.append(f"{name}: {match.group(0)}")
    assert not offenders, offenders
