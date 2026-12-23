"""Extending the recorded mainnet dataset: deterministic targets, no re-fetches."""

from __future__ import annotations

import asyncio
import gzip
import json
from pathlib import Path

from taotell.oracle import history


def _section(block: int, moment: int) -> dict:
    return {
        "chain": "finney",
        "block": block,
        "hash": f"0x{block:064x}",
        "timestamp_ms": moment * 1000,
        "subnets": {"1": {"tao": 1000}},
    }


def test_targets_step_six_hours_from_the_edge():
    sections = [_section(100, 1_000_000), _section(1900, 1_021_600)]
    assert history.targets(sections, 2) == [1_000_000 - 21_600, 1_000_000 - 43_200]
    assert history.targets(sections, 2, forward=True) == [1_021_600 + 21_600, 1_021_600 + 43_200]
    try:
        history.targets([], 1)
    except ValueError:
        pass
    else:
        raise AssertionError("an empty dataset has no edge")


def test_extend_merges_in_order_and_skips_known_blocks():
    sections = [_section(100, 1_000_000), _section(1900, 1_021_600)]
    asked: list[int] = []

    async def fake_fetch(target: int) -> dict:
        asked.append(target)
        step = (1_000_000 - target) // 21_600
        return _section(100 - 1800 * step, target + 6)  # anchored a few seconds after the target

    merged = asyncio.run(history.extend(sections, 2, fetch_one=fake_fetch))
    assert asked == [1_000_000 - 21_600, 1_000_000 - 43_200]
    assert [item["block"] for item in merged] == [-3500, -1700, 100, 1900]
    # a section whose block is already recorded is not appended a second time
    async def fake_existing(target: int) -> dict:
        return _section(100, target)

    again = asyncio.run(history.extend(merged, 1, fetch_one=fake_existing))
    assert [item["block"] for item in again] == [-3500, -1700, 100, 1900]


def test_save_and_load_round_trip_is_byte_stable(tmp_path: Path):
    sections = [_section(100, 1_000_000), _section(1900, 1_021_600)]
    document = history.document_for(sections)
    path = tmp_path / "sections.json.gz"
    history.save(path, document)
    first = path.read_bytes()
    history.save(path, history.load(path))
    assert path.read_bytes() == first
    loaded = history.load(path)
    assert loaded["step_blocks"] == 1800
    assert loaded["sections"] == sections
    assert history.summary(loaded)["sections"] == 2
    with gzip.open(path, "rb") as handle:
        assert json.loads(handle.read())["chain"] == "finney"
