from __future__ import annotations

import base64
import hashlib
from copy import deepcopy
from typing import Any

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from connectors.receipt_verifier import canonical_json_bytes, canonical_receipt_bytes


def b64url(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


@pytest.fixture()
def signing_material():
    private_key = ec.derive_private_key(1, ec.SECP256K1())
    numbers = private_key.public_key().public_numbers()
    size = (private_key.curve.key_size + 7) // 8
    jwks = {
        "keys": [
            {
                "kty": "EC",
                "crv": "secp256k1",
                "alg": "ES256K",
                "use": "sig",
                "kid": "test-es256k-1",
                "x": b64url(numbers.x.to_bytes(size, "big")),
                "y": b64url(numbers.y.to_bytes(size, "big")),
            }
        ]
    }

    def make_receipt(
        arguments: dict[str, Any],
        *,
        tool: str = "test_tool",
        receipt_version: str = "0.3",
        hybrid: bool = False,
    ) -> dict[str, Any]:
        receipt: dict[str, Any] = {
            "receipt_version": receipt_version,
            "call_id": "r_test_0001",
            "tool": tool,
            "server_url": "https://mcp.feedoracle.io/mcp",
            "server_did": "did:web:feedoracle.io",
            "observed_at": "2026-07-21T12:00:00Z",
            "input_hash": "sha256:"
            + hashlib.sha256(canonical_json_bytes(arguments)).hexdigest(),
            "output_hash": "sha256:" + "2" * 64,
            "verdict": "executed",
            "anchor": {"ledger_id": "test", "entry_id": "entry-1", "prev_hash": ""},
            "signature": {
                "alg": "ES256K",
                "kid": "test-es256k-1",
                "jwks_url": "https://feedoracle.io/.well-known/jwks.json",
            },
        }
        signature = private_key.sign(
            canonical_receipt_bytes(receipt), ec.ECDSA(hashes.SHA256())
        )
        receipt["signature"]["sig"] = b64url(signature)
        receipt["signature"]["signed_at"] = "2026-07-21T12:00:01Z"
        if hybrid:
            from pqcrypto.sign import ml_dsa_65

            public_key, secret_key = ml_dsa_65.generate_keypair()
            receipt["pqc_signature"] = {
                "alg": "ML-DSA-65",
                "kid": "test-mldsa65-1",
                "sig": b64url(ml_dsa_65.sign(secret_key, canonical_receipt_bytes(receipt))),
                "signed_at": "2026-07-21T12:00:01Z",
            }
            jwks["keys"].append(
                {
                    "kty": "ML-DSA",
                    "alg": "ML-DSA-65",
                    "use": "sig",
                    "kid": "test-mldsa65-1",
                    "x": b64url(public_key),
                }
            )
        return receipt

    return jwks, make_receipt
