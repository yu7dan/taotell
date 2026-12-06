from __future__ import annotations

import json

import pytest

from taotell.mechanism.canonical import (
    canonical_json,
    format_utc,
    now_utc,
    parse_utc,
    sha256_file,
    sha256_json,
    sha256_tag,
)


def test_canonical_json_is_stable_and_key_sorted():
    left = {"b": 1, "a": [1, 2, {"z": "café", "y": None}]}
    right = {"a": [1, 2, {"y": None, "z": "café"}], "b": 1}
    assert canonical_json(left) == canonical_json(right)
    assert canonical_json(left) == '{"a":[1,2,{"y":null,"z":"café"}],"b":1}'


def test_sha256_is_prefixed_and_deterministic():
    digest = sha256_json({"x": 1})
    assert digest.startswith("sha256:") and len(digest) == 7 + 64
    assert digest == sha256_json({"x": 1})
    assert sha256_tag(b"abc").startswith("sha256:")
    assert sha256_tag(b"abc") != sha256_tag(b"abd")


def test_parse_utc_accepts_z_and_rejects_other_shapes():
    assert parse_utc("2026-12-13T00:00:00Z").isoformat() == "2026-12-13T00:00:00+00:00"
    for bad in ("2026-12-13T00:00:00", "2026-12-13T00:00:00+08:00", "2026-12-13"):
        with pytest.raises(ValueError):
            parse_utc(bad)


def test_format_utc_round_trips_seconds_precision():
    moment = parse_utc("2026-12-13T00:00:12Z")
    assert format_utc(moment) == "2026-12-13T00:00:12Z"
    assert format_utc(moment.replace(microsecond=123456)) == "2026-12-13T00:00:12.123456Z"
    assert format_utc(now_utc()).endswith("Z")


def test_format_utc_rejects_naive_datetime():
    from datetime import datetime

    with pytest.raises(ValueError):
        format_utc(datetime(2026, 12, 13))


def test_sha256_file_matches_in_memory(tmp_path):
    path = tmp_path / "artifact.json"
    content = json.dumps({"hello": "world"}, sort_keys=True).encode()
    path.write_bytes(content)
    assert sha256_file(path) == sha256_tag(content)
