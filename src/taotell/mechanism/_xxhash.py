"""xxhash64 and substrate's twox128, pure Python.

Substrate storage keys are ``twox128(pallet) ++ twox128(item) ++ key_bytes``.
``twox128(x)`` is ``xxh64(x, seed=0) ++ xxh64(x, seed=1)``, each little-endian.
Only the hashing primitive is implemented; no external dependency is needed to
read chain state, which keeps the settlement path reproducible on a bare
Python 3.11 install.
"""

from __future__ import annotations

MASK64 = (1 << 64) - 1

_PRIME1 = 11400714785074694791
_PRIME2 = 14029467366897019727
_PRIME3 = 1609587929392839161
_PRIME4 = 9650029242287828579
_PRIME5 = 2870177450012600261


def _rotl(value: int, bits: int) -> int:
    return ((value << bits) | (value >> (64 - bits))) & MASK64


def _round(acc: int, lane: int) -> int:
    acc = (acc + lane * _PRIME2) & MASK64
    acc = _rotl(acc, 31)
    return (acc * _PRIME1) & MASK64


def _merge(acc: int, value: int) -> int:
    acc ^= _round(0, value)
    return (acc * _PRIME1 + _PRIME4) & MASK64


def xxh64(data: bytes, seed: int = 0) -> int:
    """Reference xxHash64 (little-endian input, 64-bit output)."""
    length = len(data)
    pos = 0
    if length >= 32:
        v1 = (seed + _PRIME1 + _PRIME2) & MASK64
        v2 = (seed + _PRIME2) & MASK64
        v3 = seed & MASK64
        v4 = (seed - _PRIME1) & MASK64
        while pos + 32 <= length:
            v1 = _round(v1, int.from_bytes(data[pos : pos + 8], "little"))
            v2 = _round(v2, int.from_bytes(data[pos + 8 : pos + 16], "little"))
            v3 = _round(v3, int.from_bytes(data[pos + 16 : pos + 24], "little"))
            v4 = _round(v4, int.from_bytes(data[pos + 24 : pos + 32], "little"))
            pos += 32
        acc = (_rotl(v1, 1) + _rotl(v2, 7) + _rotl(v3, 12) + _rotl(v4, 18)) & MASK64
        acc = _merge(acc, v1)
        acc = _merge(acc, v2)
        acc = _merge(acc, v3)
        acc = _merge(acc, v4)
    else:
        acc = (seed + _PRIME5) & MASK64

    acc = (acc + length) & MASK64
    while pos + 8 <= length:
        lane = _round(0, int.from_bytes(data[pos : pos + 8], "little"))
        acc ^= lane
        acc = (_rotl(acc, 27) * _PRIME1 + _PRIME4) & MASK64
        pos += 8
    if pos + 4 <= length:
        acc ^= (int.from_bytes(data[pos : pos + 4], "little") * _PRIME1) & MASK64
        acc = (_rotl(acc, 23) * _PRIME2 + _PRIME3) & MASK64
        pos += 4
    while pos < length:
        acc ^= (data[pos] * _PRIME5) & MASK64
        acc = (_rotl(acc, 11) * _PRIME1) & MASK64
        pos += 1

    acc ^= acc >> 33
    acc = (acc * _PRIME2) & MASK64
    acc ^= acc >> 29
    acc = (acc * _PRIME3) & MASK64
    acc ^= acc >> 32
    return acc


def twox128(data: bytes) -> bytes:
    return xxh64(data, 0).to_bytes(8, "little") + xxh64(data, 1).to_bytes(8, "little")


def twox64(data: bytes) -> bytes:
    return xxh64(data, 0).to_bytes(8, "little")


def blake2_128_concat(data: bytes) -> bytes:
    import hashlib

    return hashlib.blake2b(data, digest_size=16).digest() + data


def storage_prefix(pallet: str, item: str) -> bytes:
    return twox128(pallet.encode()) + twox128(item.encode())
