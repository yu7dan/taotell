"""Compatibility surface over :mod:`taotell.subnet.canonical`.

The mechanism layer never re-implements encoding. Everything that is hashed
or signed is produced by the contract v2 primitives in ``subnet.canonical``:
UTF-8, NFC-normalized strings, sorted keys, no insignificant whitespace, and
no floats.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any
from datetime import timezone

from taotell.subnet.canonical import (  # noqa: F401 - re-exported on purpose
    HASH_PREFIX,
    SCHEMA,
    CanonicalError,
    canonical_json,
    digest,
    format_utc,
    parse_utc,
    sha256_hex,
    utc_now,
)

UTC = timezone.utc


def canonical_bytes(value: Any) -> bytes:
    return canonical_json(value).encode("utf-8")


def sha256_tag(data: bytes) -> str:
    """Hashed bytes in the repo-wide ``sha256:<hex>`` format."""
    return sha256_hex(data)


def sha256_json(value: Any) -> str:
    return digest(value)


def sha256_file(path: str | Path) -> str:
    hasher = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            hasher.update(chunk)
    return HASH_PREFIX + hasher.hexdigest()


def now_utc():
    """Current aware UTC datetime (all storage formatting adds the string)."""
    from datetime import datetime

    return datetime.now(UTC)


def require_utc_string(field: str, value: Any):
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an RFC3339 UTC string")
    return parse_utc(value)
