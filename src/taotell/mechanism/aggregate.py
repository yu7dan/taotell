"""Consensus view and weight re-exports.

Weights are the frozen contract v2 formula in :mod:`taotell.subnet.scoring`.
This module keeps the board's consensus rule, which is frozen as:

* fewer than five submissions with a meaningful stake (>= 1 TAO) ->
  unweighted statistics;
* otherwise stake-weighted, with one miner's weight capped at
  ``max(1 TAO, 3 * median(meaningful stakes))``.

Everything is integer basis points. ``cap_tao`` is a decimal string for
display; it is never used in a signed record.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_CEILING, ROUND_HALF_UP
from typing import Any

from taotell.subnet.scoring import (  # noqa: F401 - re-exported for callers
    MIN_FINALIZED_QUESTIONS,
    ScoreRow,
    WeightResult,
    aggregate_weights,
    normalize_bp,
    to_u16,
)

RAO_PER_TAO = 10**9
MIN_CONSENSUS_N = 5
MIN_CAP_RAO = 1 * RAO_PER_TAO
# A stake below 1 TAO is dust: it cannot buy a meaningful say in consensus.
MIN_MEANINGFUL_STAKE_RAO = 1 * RAO_PER_TAO


def _round_half_up(value: Decimal) -> int:
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _median(values: list[int]) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return _round_half_up((Decimal(ordered[middle - 1]) + Decimal(ordered[middle])) / 2)


def _percentile(values: list[int], numerator: int, denominator: int) -> int | None:
    """Nearest-rank percentile for unweighted values (numerator/denominator)."""
    if not values:
        return None
    ordered = sorted(values)
    rank = int(
        (Decimal(len(ordered)) * Decimal(numerator) / Decimal(denominator)).quantize(
            Decimal(1), rounding=ROUND_CEILING
        )
    )
    return ordered[min(max(rank, 1), len(ordered)) - 1]


def _weighted_percentile(weighted: list[tuple[int, int]], numerator: int, denominator: int) -> int | None:
    if not weighted:
        return None
    total = sum(weight for _, weight in weighted)
    if total <= 0:
        return _percentile([value for value, _ in weighted], numerator, denominator)
    target = Decimal(total) * Decimal(numerator) / Decimal(denominator)
    running = 0
    for value, weight in weighted:
        running += weight
        if Decimal(running) >= target:
            return value
    return weighted[-1][0]


def _weighted_mean(weighted: list[tuple[int, int]]) -> int | None:
    total = sum(weight for _, weight in weighted)
    if not weighted:
        return None
    if total <= 0:
        return _round_half_up(Decimal(sum(value for value, _ in weighted)) / Decimal(len(weighted)))
    return _round_half_up(Decimal(sum(value * weight for value, weight in weighted)) / Decimal(total))


def _cap_rao(stakes: list[int]) -> int:
    nonzero = [stake for stake in stakes if stake > 0]
    median = _median(nonzero) or 0
    return max(MIN_CAP_RAO, 3 * median)


def _tao_string(rao: int | None) -> str | None:
    if rao is None:
        return None
    whole, fraction = divmod(int(rao), RAO_PER_TAO)
    if fraction == 0:
        return str(whole)
    return f"{whole}.{fraction:09d}".rstrip("0")


def consensus(
    question_id: str,
    submissions: list[dict[str, Any]],
    *,
    stake_cap_tao: float | None = None,
) -> dict[str, Any]:
    """Return integer consensus statistics for one question.

    ``stake_cap_tao`` overrides the automatic cap (tests and replay only).
    Rows with ``eligible == False`` are excluded before any statistic.
    """
    rows = [
        row
        for row in submissions
        if row.get("probability_bp") is not None
        and row.get("miner_hotkey")
        and row.get("eligible", True)
    ]
    if not rows:
        return {
            "question_id": question_id,
            "n": 0,
            "median_bp": None,
            "mean_bp": None,
            "p25_bp": None,
            "p75_bp": None,
            "stake_mode": "unweighted",
            "cap_tao": None,
            "total_stake_rao": 0,
        }

    probabilities = [int(row["probability_bp"]) for row in rows]
    stakes = [int(row.get("stake_rao", 0)) for row in rows]
    meaningful_stakes = [stake if stake >= MIN_MEANINGFUL_STAKE_RAO else 0 for stake in stakes]
    nonzero_stake_n = sum(1 for stake in meaningful_stakes if stake > 0)
    explicit_cap = None if stake_cap_tao is None else int(Decimal(str(stake_cap_tao)) * RAO_PER_TAO)
    unweighted = nonzero_stake_n < MIN_CONSENSUS_N

    if unweighted:
        return {
            "question_id": question_id,
            "n": len(rows),
            "median_bp": _median(probabilities),
            "mean_bp": _round_half_up(Decimal(sum(probabilities)) / Decimal(len(probabilities))),
            "p25_bp": _percentile(probabilities, 1, 4),
            "p75_bp": _percentile(probabilities, 3, 4),
            "stake_mode": "unweighted",
            "cap_tao": None,
            "total_stake_rao": 0,
        }

    cap = explicit_cap if explicit_cap is not None else _cap_rao(meaningful_stakes)
    weighted = sorted(
        (probability, min(stake, cap))
        for probability, stake in zip(probabilities, meaningful_stakes, strict=True)
    )
    effective_total = sum(weight for _, weight in weighted)
    return {
        "question_id": question_id,
        "n": len(rows),
        "median_bp": _weighted_percentile(weighted, 1, 2),
        "mean_bp": _weighted_mean(weighted),
        "p25_bp": _weighted_percentile(weighted, 1, 4),
        "p75_bp": _weighted_percentile(weighted, 3, 4),
        "stake_mode": "stake",
        "cap_tao": _tao_string(cap),
        "total_stake_rao": effective_total,
    }
