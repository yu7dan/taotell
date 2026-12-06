"""Consensus view and weight re-exports.

Weights are the frozen contract v2 formula in :mod:`taotell.subnet.scoring`.
This module keeps only a small deterministic consensus helper for the board.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from taotell.subnet.scoring import (  # noqa: F401 - re-exported for callers
    MIN_FINALIZED_QUESTIONS,
    ScoreRow,
    WeightResult,
    aggregate_weights,
    normalize_bp,
    to_u16,
)


def consensus(
    question_id: str,
    submissions: list[dict[str, Any]],
    *,
    stake_cap_tao: float | None = None,
) -> dict[str, Any]:
    """Stake-weighted median of revealed probabilities, integer bp only."""
    rows = [
        row
        for row in submissions
        if row.get("probability_bp") is not None and row.get("miner_hotkey")
    ]
    if not rows:
        return {"question_id": question_id, "n": 0, "median_bp": None, "mean_bp": None}
    cap_rao = None if stake_cap_tao is None else int(Decimal(str(stake_cap_tao)) * 10**9)
    weighted = []
    for row in rows:
        stake = int(row.get("stake_rao", 0))
        if cap_rao is not None:
            stake = min(stake, cap_rao)
        weighted.append((int(row["probability_bp"]), stake))
    weighted.sort()
    total = sum(stake for _, stake in weighted)
    if total == 0:
        median = weighted[len(weighted) // 2][0]
    else:
        running = 0
        median = weighted[-1][0]
        for probability, stake in weighted:
            running += stake
            if running * 2 >= total:
                median = probability
                break
    mean = int(
        (Decimal(sum(probability * stake for probability, stake in weighted)) / Decimal(total)).quantize(
            Decimal(1), rounding=ROUND_HALF_UP
        )
    ) if total else int(sum(probability for probability, _ in weighted) / len(weighted))
    return {
        "question_id": question_id,
        "n": len(weighted),
        "median_bp": median,
        "mean_bp": mean,
        "total_stake_rao": total,
    }
