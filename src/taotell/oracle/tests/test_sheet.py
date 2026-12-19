"""Sheet wire format."""

from __future__ import annotations

import pytest

from taotell.oracle.sheet import (
    HEADER_BYTES,
    MAX_QUESTIONS,
    SheetError,
    decode,
    encode,
    value_from_bp,
)

KEY = bytes(range(32))
OTHER = bytes(range(1, 33))


def test_round_trip():
    payload = encode(7, KEY, [0, 1, 100, 199])
    assert len(payload) == HEADER_BYTES + 4
    sheet = decode(payload, round_index=7, hotkey_public_key=KEY, questions=4)
    assert sheet.values == (0, 1, 100, 199)
    assert sheet.answers_bp(["a", "b", "c", "d"]) == {"b": 50, "c": 5000, "d": 9950}


def test_a_full_round_fits_the_commitment_limit():
    assert len(encode(1, KEY, [100] * MAX_QUESTIONS)) <= 500


def test_value_from_bp_rounds_and_clamps():
    assert value_from_bp(5000) == 100
    assert value_from_bp(5024) == 100
    assert value_from_bp(5025) == 101
    assert value_from_bp(0) == 1
    assert value_from_bp(10000) == 199


def test_replayed_ciphertext_is_void_for_another_hotkey():
    payload = encode(7, KEY, [100, 120])
    with pytest.raises(SheetError, match="different hotkey"):
        decode(payload, round_index=7, hotkey_public_key=OTHER)


def test_wrong_round_and_wrong_length_are_void():
    payload = encode(7, KEY, [100, 120])
    with pytest.raises(SheetError, match="round"):
        decode(payload, round_index=8)
    with pytest.raises(SheetError, match="answers"):
        decode(payload, questions=3)


@pytest.mark.parametrize(
    "payload",
    [
        b"",
        b"XX" + bytes(60),
        b"TT\x02" + bytes(60),
        encode(1, KEY, [100, 100])[:-1],
        encode(1, KEY, [100, 100]) + b"\x01",
        encode(1, KEY, [100, 100])[:-1] + b"\xc8",
    ],
)
def test_malformed_payloads_are_rejected(payload):
    with pytest.raises(SheetError):
        decode(payload)


def test_encode_rejects_bad_input():
    with pytest.raises(SheetError):
        encode(1, KEY, [])
    with pytest.raises(SheetError):
        encode(1, KEY, [200])
    with pytest.raises(SheetError):
        encode(1, b"short", [100])
    with pytest.raises(SheetError):
        encode(1, KEY, [100] * (MAX_QUESTIONS + 1))
    with pytest.raises(SheetError):
        encode(-1, KEY, [100])
