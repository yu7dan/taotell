from __future__ import annotations

import unicodedata

import pytest

from taotell.subnet.canonical import (
    CanonicalError,
    canonical_json,
    digest,
    format_utc,
    parse_utc,
    sha256_hex,
)


def test_canonical_json_sorts_keys_and_keeps_unicode() -> None:
    value = {"b": 1, "a": ["x", {"d": 2, "c": 3}], "note": "cafe\u0301"}
    assert canonical_json(value) == '{"a":["x",{"c":3,"d":2}],"b":1,"note":"caf\u00e9"}'


def test_canonical_json_normalizes_nfc() -> None:
    decomposed = unicodedata.normalize("NFD", "café")
    assert canonical_json({"t": decomposed}) == canonical_json({"t": "café"})


def test_canonical_json_rejects_floats() -> None:
    with pytest.raises(CanonicalError):
        canonical_json({"probability": 0.72})


def test_canonical_json_rejects_non_string_keys() -> None:
    with pytest.raises(CanonicalError):
        canonical_json({1: "x"})


def test_digest_is_stable() -> None:
    first = digest({"b": 2, "a": 1})
    second = digest({"a": 1, "b": 2})
    assert first == second
    assert first.startswith("sha256:")
    assert len(first) == len("sha256:") + 64
    assert first == sha256_hex(b'{"a":1,"b":2}')


def test_utc_round_trip() -> None:
    text = "2026-12-12T12:30:00Z"
    moment = parse_utc(text)
    assert format_utc(moment) == text


@pytest.mark.parametrize(
    "bad",
    ["2026-12-12T12:30:00+00:00", "2026-12-12 12:30:00Z", "2026-12-12T12:30:00"],
)
def test_parse_utc_requires_z_suffix(bad: str) -> None:
    with pytest.raises(ValueError):
        parse_utc(bad)
