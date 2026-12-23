"""Collect mainnet sections for the backtest, one 6-hour step at a time.

The backtest replays recorded finney state sections (see ``backtest.py``).
This module extends a recorded dataset with older (or newer) sections read
from the archive node through the same pinned reads the live validator uses:
every section is anchored to the first block at or after a whole 6-hour step
past the edge of the dataset, so a rerun on the same step produces the same
bytes and a contributor can check any section with one archive query.

Nothing here touches a live season. The dataset is a file; the caller decides
where to write it.
"""

from __future__ import annotations

import gzip
import itertools
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from taotell.oracle import data

STEP_SECONDS = 6 * 3600


def load(path: Path) -> dict:
    with gzip.open(path, "rb") as handle:
        return json.loads(handle.read())


def save(path: Path, document: dict) -> None:
    payload = gzip.compress(
        json.dumps(document, sort_keys=True, separators=(",", ":")).encode("utf-8"), mtime=0
    )
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(payload)
    temporary.replace(path)


def targets(sections: list[dict], count: int, forward: bool = False) -> list[int]:
    """Unix times of the ``count`` sections to fetch beyond the dataset edge."""
    if not sections:
        raise ValueError("the dataset has no sections to extend from")
    edge = (max if forward else min)(int(section["timestamp_ms"]) // 1000 for section in sections)
    sign = 1 if forward else -1
    return [edge + sign * STEP_SECONDS * (step + 1) for step in range(count)]


async def fetch(target_unix: int, *, pace: float = data.ARCHIVE_PACE_SECONDS) -> dict:
    """One finney section anchored at the first block at or after ``target_unix``."""
    client = await data.connect(data.ARCHIVE_ENDPOINTS["finney"])
    try:
        pinned = await data.anchor(client, target_unix, chain="finney", pace=pace)
        return await data.section(client, pinned, pace=pace)
    finally:
        await client.close()


async def extend(
    sections: list[dict],
    count: int,
    *,
    forward: bool = False,
    fetch_one: Callable[[int], Awaitable[dict]] = fetch,
    progress: Callable[[dict], None] | None = None,
) -> list[dict]:
    """Fetch ``count`` sections past the edge; return the merged, ordered list.

    A section whose block is already in the dataset is never fetched twice, so
    extending an already-extended dataset is a no-op.
    """
    known = {int(section["block"]) for section in sections}
    merged = list(sections)
    for target_unix in targets(sections, count, forward=forward):
        section = await fetch_one(target_unix)
        if int(section["block"]) in known:
            continue
        known.add(int(section["block"]))
        merged.append(section)
        if progress is not None:
            progress(section)
    merged.sort(key=lambda section: int(section["block"]))
    return merged


def document_for(sections: list[dict], source: str | None = None) -> dict:
    """The dataset envelope the backtest reads: chain, step, and the sections."""
    steps = [
        int(later["block"]) - int(earlier["block"])
        for earlier, later in itertools.pairwise(sections)
    ]
    step = sorted(steps)[len(steps) // 2] if steps else None
    return {
        "chain": "finney",
        "source": source
        or f"{data.ARCHIVE_ENDPOINTS['finney']}, state_queryStorageAt at each block",
        "step_blocks": step,
        "sections": sections,
    }


def summary(document: dict) -> dict[str, Any]:
    sections = document["sections"]
    return {
        "sections": len(sections),
        "first_block": int(sections[0]["block"]),
        "last_block": int(sections[-1]["block"]),
        "first_timestamp_ms": int(sections[0]["timestamp_ms"]),
        "last_timestamp_ms": int(sections[-1]["timestamp_ms"]),
    }
