"""Canonical JSON and hashing.

Every artifact in TaoTell carries a sha256 over its canonical JSON form, so a
reviewer can recompute it with any JSON library. The canonical form is:
sorted keys, no insignificant whitespace, UTF-8, no ASCII escaping.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

UTC = timezone.utc


def canonical_json(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canonical_bytes(obj: Any) -> bytes:
    return canonical_json(obj).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_tag(data: bytes) -> str:
    """Hashed value in the repo-wide format: ``sha256:<hex>``."""
    return "sha256:" + sha256_hex(data)


def sha256_json(obj: Any) -> str:
    return sha256_tag(canonical_bytes(obj))


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def parse_utc(value: str) -> datetime:
    """Parse RFC3339 UTC. Naive or non-UTC input is rejected."""
    if not value.endswith("Z"):
        raise ValueError(f"timestamp must be UTC with 'Z': {value!r}")
    dt = datetime.fromisoformat(value[:-1] + "+00:00")
    if dt.tzinfo is None or dt.utcoffset() != timedelta(0):
        raise ValueError(f"timestamp must be UTC: {value!r}")
    return dt.astimezone(UTC)


def format_utc(dt: datetime) -> str:
    """Format an aware datetime as RFC3339 seconds precision with ``Z``."""
    if dt.tzinfo is None:
        raise ValueError("datetime must be timezone-aware")
    dt = dt.astimezone(UTC)
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def now_utc() -> datetime:
    return datetime.now(UTC)


def require_utc_string(field: str, value: Any) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an RFC3339 UTC string")
    return parse_utc(value)
