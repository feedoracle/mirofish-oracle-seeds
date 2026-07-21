from __future__ import annotations

from copy import deepcopy

from connectors.receipt_verifier import verify_receipt


def test_valid_receipt(signing_material):
    jwks, make_receipt = signing_material
    arguments = {"token_symbol": "USDT"}
    result = verify_receipt(make_receipt(arguments), arguments, jwks)
    assert result.valid is True
    assert result.classical_valid is True
    assert result.input_hash_valid is True
    assert result.pqc_required is False


def test_receipt_tampering_fails(signing_material):
    jwks, make_receipt = signing_material
    arguments = {"token_symbol": "USDT"}
    receipt = make_receipt(arguments)
    receipt["tool"] = "different_tool"
    result = verify_receipt(receipt, arguments, jwks)
    assert result.valid is False
    assert result.classical_valid is False


def test_argument_tampering_fails_even_with_valid_signature(signing_material):
    jwks, make_receipt = signing_material
    receipt = make_receipt({"token_symbol": "USDT"})
    result = verify_receipt(receipt, {"token_symbol": "USDC"}, jwks)
    assert result.valid is False
    assert result.classical_valid is True
    assert result.input_hash_valid is False


def test_v04_without_pqc_fails_closed(signing_material):
    jwks, make_receipt = signing_material
    arguments = {"token_symbol": "USDT"}
    receipt = make_receipt(arguments, receipt_version="0.4")
    result = verify_receipt(receipt, arguments, jwks)
    assert result.valid is False
    assert result.classical_valid is True
    assert result.pqc_required is True
    assert result.pqc_valid is None


def test_valid_hybrid_v04_receipt(signing_material):
    jwks, make_receipt = signing_material
    arguments = {"token_symbol": "USDT"}
    receipt = make_receipt(arguments, receipt_version="0.4", hybrid=True)
    result = verify_receipt(receipt, arguments, jwks)
    assert result.valid is True
    assert result.classical_valid is True
    assert result.pqc_required is True
    assert result.pqc_valid is True
