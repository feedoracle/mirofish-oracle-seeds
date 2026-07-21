"""Offline verification helpers for FeedOracle grounding receipts."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Any, Mapping

import httpx
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec


class ReceiptVerificationError(ValueError):
    pass


@dataclass(frozen=True)
class VerificationResult:
    valid: bool
    classical_valid: bool
    pqc_required: bool
    pqc_valid: bool | None
    input_hash_valid: bool
    canonical_sha256: str
    issues: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        result = asdict(self)
        result["issues"] = list(self.issues)
        return result


def canonical_json_bytes(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), default=str
    ).encode("utf-8")


def canonical_receipt_bytes(receipt: Mapping[str, Any]) -> bytes:
    """Return bytes covered by the ES256K/ML-DSA receipt signatures.

    Receipt v0.4 canonicalization removes ``signature.sig``,
    ``signature.signed_at``, and the post-added ``pqc_signature`` block.
    """
    work = copy.deepcopy(dict(receipt))
    signature = work.get("signature")
    if not isinstance(signature, dict):
        raise ReceiptVerificationError("Receipt has no signature object")
    signature.pop("sig", None)
    signature.pop("signed_at", None)
    work["signature"] = signature
    work.pop("pqc_signature", None)
    return canonical_json_bytes(work)


def _b64url_decode(value: str) -> bytes:
    try:
        return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
    except Exception as exc:
        raise ReceiptVerificationError("Invalid base64url value") from exc


def _find_jwk(jwks: Mapping[str, Any], kid: str) -> Mapping[str, Any]:
    for key in jwks.get("keys", []):
        if isinstance(key, dict) and key.get("kid") == kid:
            return key
    raise ReceiptVerificationError(f"Signing key {kid!r} not found in JWKS")


def fetch_jwks(url: str, *, timeout: float = 15.0) -> dict[str, Any]:
    if url != "https://feedoracle.io/.well-known/jwks.json":
        raise ReceiptVerificationError("Refusing an untrusted JWKS URL")
    try:
        response = httpx.get(url, timeout=timeout, follow_redirects=False)
        response.raise_for_status()
        jwks = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise ReceiptVerificationError(f"Unable to fetch JWKS: {exc}") from exc
    if not isinstance(jwks, dict) or not isinstance(jwks.get("keys"), list):
        raise ReceiptVerificationError("JWKS document is malformed")
    return jwks


def _receipt_requires_pqc(receipt: Mapping[str, Any]) -> bool:
    try:
        major, minor = str(receipt.get("receipt_version", "0.1")).split(".")[:2]
        return int(major) > 0 or int(minor) >= 4
    except (TypeError, ValueError):
        return False


def _verify_classical(
    receipt: Mapping[str, Any], jwks: Mapping[str, Any], canonical: bytes
) -> bool:
    signature = receipt.get("signature")
    if not isinstance(signature, dict):
        raise ReceiptVerificationError("Receipt has no signature object")
    if signature.get("alg") != "ES256K":
        raise ReceiptVerificationError("Only ES256K receipt signatures are accepted")
    kid = signature.get("kid")
    encoded_signature = signature.get("sig")
    if not isinstance(kid, str) or not isinstance(encoded_signature, str):
        raise ReceiptVerificationError("Receipt signature is missing kid or sig")
    jwk = _find_jwk(jwks, kid)
    if jwk.get("kty") != "EC" or jwk.get("crv") != "secp256k1":
        raise ReceiptVerificationError("JWKS key is not EC/secp256k1")
    try:
        x = int.from_bytes(_b64url_decode(str(jwk["x"])), "big")
        y = int.from_bytes(_b64url_decode(str(jwk["y"])), "big")
        public_key = ec.EllipticCurvePublicNumbers(x, y, ec.SECP256K1()).public_key()
        public_key.verify(
            _b64url_decode(encoded_signature), canonical, ec.ECDSA(hashes.SHA256())
        )
        return True
    except InvalidSignature:
        return False
    except (KeyError, TypeError, ValueError) as exc:
        raise ReceiptVerificationError("Invalid ES256K key or signature encoding") from exc


def _verify_pqc(
    receipt: Mapping[str, Any], jwks: Mapping[str, Any], canonical: bytes
) -> bool | None:
    pqc = receipt.get("pqc_signature")
    if pqc is None:
        return None
    if not isinstance(pqc, dict) or pqc.get("alg") != "ML-DSA-65":
        return False
    try:
        from pqcrypto.sign import ml_dsa_65
    except ImportError:
        return False
    try:
        jwk = _find_jwk(jwks, str(pqc.get("kid")))
        if jwk.get("kty") != "ML-DSA":
            return False
        return bool(
            ml_dsa_65.verify(
                _b64url_decode(str(jwk["x"])),
                canonical,
                _b64url_decode(str(pqc["sig"])),
            )
        )
    except Exception:
        return False


def verify_receipt(
    receipt: Mapping[str, Any],
    arguments: Mapping[str, Any],
    jwks: Mapping[str, Any],
) -> VerificationResult:
    issues: list[str] = []
    canonical = canonical_receipt_bytes(receipt)
    try:
        classical_valid = _verify_classical(receipt, jwks, canonical)
    except ReceiptVerificationError as exc:
        classical_valid = False
        issues.append(str(exc))
    if not classical_valid and not issues:
        issues.append("ES256K signature does not match the canonical receipt")

    expected_input_hash = "sha256:" + hashlib.sha256(
        canonical_json_bytes(dict(arguments))
    ).hexdigest()
    input_hash_valid = receipt.get("input_hash") == expected_input_hash
    if not input_hash_valid:
        issues.append("Receipt input_hash does not match the tool arguments")

    pqc_required = _receipt_requires_pqc(receipt)
    pqc_valid = _verify_pqc(receipt, jwks, canonical)
    if pqc_required and pqc_valid is not True:
        issues.append("Receipt v0.4+ requires a valid ML-DSA-65 signature")
    elif pqc_valid is False:
        issues.append("Present ML-DSA-65 signature is invalid or cannot be verified")

    valid = classical_valid and input_hash_valid and (
        pqc_valid is True if pqc_required else pqc_valid is not False
    )
    return VerificationResult(
        valid=valid,
        classical_valid=classical_valid,
        pqc_required=pqc_required,
        pqc_valid=pqc_valid,
        input_hash_valid=input_hash_valid,
        canonical_sha256="sha256:" + hashlib.sha256(canonical).hexdigest(),
        issues=tuple(issues),
    )
