"""Canonical encoding, digests and UTC timestamps (contract v2 §0).

Everything that is hashed or signed in this package goes through
:func:`canonical_json`, so a record produced by one process can be
re-verified byte for byte by another.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import UTC, datetime
from typing import Any

SCHEMA = 2
HASH_PREFIX = "sha256:"

_RFC3339_UTC = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,9})?Z$"
)


class CanonicalError(ValueError):
    """A value cannot be encoded canonically (float, non-string key, ...)."""


def _normalize(value: Any, path: str) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return unicodedata.normalize("NFC", value)
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        raise CanonicalError(f"floats are not allowed at {path}; use fixed point integers")
    if isinstance(value, (list, tuple)):
        return [_normalize(item, f"{path}[{index}]") for index, item in enumerate(value)]
    if isinstance(value, dict):
        normalized: dict[str, Any] = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise CanonicalError(f"non-string key at {path}: {key!r}")
            normalized[unicodedata.normalize("NFC", key)] = _normalize(item, f"{path}.{key}")
        return normalized
    raise CanonicalError(f"unsupported type at {path}: {type(value).__name__}")


def canonical_json(value: Any) -> str:
    """UTF-8 canonical JSON: NFC strings, sorted keys, no insignificant space."""
    return json.dumps(
        _normalize(value, "$"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    )


def sha256_hex(data: bytes) -> str:
    """``sha256:<hex>`` of raw bytes."""
    return HASH_PREFIX + hashlib.sha256(data).hexdigest()


def digest(value: Any) -> str:
    """``sha256:<hex>`` of the canonical JSON encoding of ``value``."""
    return sha256_hex(canonical_json(value).encode("utf-8"))


def utc_now() -> str:
    """Current UTC time as RFC3339 with a ``Z`` suffix and second precision."""
    return format_utc(datetime.now(UTC))


def format_utc(moment: datetime) -> str:
    if moment.tzinfo is None:
        raise ValueError("naive datetimes are not accepted; attach timezone.utc")
    moment = moment.astimezone(UTC)
    text = moment.strftime("%Y-%m-%dT%H:%M:%S")
    if moment.microsecond:
        text += f".{moment.microsecond:06d}".rstrip("0")
    return text + "Z"


def parse_utc(text: str) -> datetime:
    """Parse an RFC3339 UTC timestamp; rejects offsets and naive values."""
    if not isinstance(text, str) or not _RFC3339_UTC.match(text):
        raise ValueError(f"not an RFC3339 UTC timestamp with Z suffix: {text!r}")
    return datetime.fromisoformat(text).astimezone(UTC)
