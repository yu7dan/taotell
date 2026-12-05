from __future__ import annotations

import pytest

from taotell.mechanism._xxhash import storage_prefix, twox128, twox64, xxh64
from taotell.mechanism.chain import (
    ChainDataError,
    decode_bool,
    decode_compact_length,
    decode_u16,
    decode_u64,
    decode_vec_bool,
    decode_vec_u64,
    map_key,
)


def test_xxh64_reference_vectors():
    # Published xxHash64 test vectors (seed 0).
    assert xxh64(b"") == 0xEF46DB3751D8E999
    assert xxh64(b"abc") == 0x44BC2CF5AD770999


def test_xxh64_seed_changes_output():
    assert xxh64(b"abc", 0) != xxh64(b"abc", 1)
    assert xxh64(b"abc", 1) != xxh64(b"abc", 2)


def test_twox128_storage_prefix_matches_substrate():
    # Cross-checked against substrate-interface generate_storage_hash on finney:
    # SubtensorModule::SubnetworkN, netuid 42.
    assert storage_prefix("SubtensorModule", "SubnetworkN").hex() == (
        "658faa385070e074c85bf6b568cf0555a1048e9d244171852dfe8db314dc68ca"
    )
    key = map_key("SubnetworkN", (42).to_bytes(2, "little"))
    assert key.hex() == "658faa385070e074c85bf6b568cf0555a1048e9d244171852dfe8db314dc68ca2a00"
    assert twox128(b"") == xxh64(b"", 0).to_bytes(8, "little") + xxh64(b"", 1).to_bytes(8, "little")
    assert len(twox64(b"x")) == 8


def test_decode_scalars_and_compact():
    assert decode_u16(bytes.fromhex("2a00")) == 42
    assert decode_u64(bytes.fromhex("0100000000000000")) == 1
    assert decode_bool(b"\x01") is True and decode_bool(b"\x00") is False
    with pytest.raises(ChainDataError):
        decode_bool(b"\x02")
    with pytest.raises(ChainDataError):
        decode_u16(b"\x01")

    assert decode_compact_length(b"\x04")[0] == 1
    assert decode_compact_length(bytes.fromhex("7906")) == (414, 2)
    assert decode_compact_length(bytes.fromhex("01010000")) == (64, 2)
    assert decode_compact_length(bytes([0x0A, 0, 0, 0])) == (2, 4)
    large = bytes([0x13]) + (2**32).to_bytes(8, "little")
    assert decode_compact_length(large) == (2**32, 9)


def test_decode_vectors_and_truncation():
    # compact 2 bytes: length 414 (0x0679 >> 2)
    vec_bool = bytes.fromhex("7906") + b"\x01\x00" + b"\x00" * 412
    values = decode_vec_bool(vec_bool)
    assert len(values) == 414 and values[0] is True and not any(values[1:])

    emission = b"\x0c" + (7).to_bytes(8, "little") + (9).to_bytes(8, "little") + (11).to_bytes(8, "little")
    assert decode_vec_u64(emission) == [7, 9, 11]
    with pytest.raises(ChainDataError):
        decode_vec_u64(b"\x0c" + (7).to_bytes(8, "little"))
    with pytest.raises(ChainDataError):
        decode_vec_bool(b"\x08\x01")
