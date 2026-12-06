"""Consensus for one question: a stake-weighted median plus the spread.

TODO(merge): delegate to taotell.mechanism.aggregate.consensus — once the
mechanism workstream lands on main, this module must call it with integer basis
points and only convert to display floats at the edge. Until then the formula
below is the local implementation and behaviour is unchanged.

The board publishes one number per question and the question page publishes the
spread next to it, because a median without dispersion hides disagreement.

Formula (the only one this module implements)::

    cap            = max(1.0 TAO, 3 * median(non-zero stakes))
    weight         = min(stake, cap)     # 1 when no stake is known
    consensus      = weighted median of probabilities
    dispersion     = p75 - p25 of the probabilities

Numbers here are display floats. Storage keeps fixed-point integers
(``docs/interfaces.md`` §11.3); the raw record is kept beside every value.
"""

from __future__ import annotations

from collections.abc import Iterable
from statistics import mean as _mean
from statistics import median as _median
from typing import Any

DEFAULT_CAP_MULTIPLE = 3.0
DEFAULT_MIN_CAP_TAO = 1.0


def _round(value: float) -> float:
    return round(value, 6)


def weighted_median(pairs: list[tuple[float, float]]) -> float:
    """Median of ``(value, weight)`` pairs; a tie at exactly half interpolates."""
    ordered = sorted(pairs, key=lambda item: item[0])
    total = sum(weight for _, weight in ordered)
    half = total / 2
    cumulative = 0.0
    for index, (value, weight) in enumerate(ordered):
        cumulative += weight
        if cumulative > half:
            return value
        if cumulative == half and index + 1 < len(ordered):
            return (value + ordered[index + 1][0]) / 2
    return ordered[-1][0]


def quantile(values: list[float], q: float) -> float:
    """Linear-interpolation quantile; ``values`` may be unsorted."""
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = (len(ordered) - 1) * q
    low = int(position)
    high = min(low + 1, len(ordered) - 1)
    fraction = position - low
    return ordered[low] + (ordered[high] - ordered[low]) * fraction


def consensus(
    question_id: str,
    submissions: Iterable[dict[str, Any]],
    *,
    cap_multiple: float = DEFAULT_CAP_MULTIPLE,
    min_cap_tao: float = DEFAULT_MIN_CAP_TAO,
) -> dict[str, Any]:
    """Aggregate revealed forecasts. Submissions without a probability are ignored."""
    valid: list[tuple[float, float | None]] = []
    for submission in submissions:
        probability = submission.get("probability")
        if probability is None or submission.get("valid") is False:
            continue
        valid.append((float(probability), submission.get("stake_tao")))

    empty = {
        "question_id": question_id,
        "n": 0,
        "stake_mode": "empty",
        "weighted_median": None,
        "median": None,
        "mean": None,
        "p25": None,
        "p75": None,
        "iqr": None,
        "min": None,
        "max": None,
        "cap_tao": None,
        "total_stake_tao": 0.0,
    }
    if not valid:
        return empty

    probabilities = [probability for probability, _ in valid]
    known_stakes = [stake for _, stake in valid if stake is not None and stake > 0]
    total_stake = sum(stake for _, stake in valid if stake)

    if known_stakes:
        median_stake = _median(known_stakes)
        cap = max(min_cap_tao, cap_multiple * median_stake)
        weights = [min(stake, cap) if stake is not None else 0.0 for _, stake in valid]
        if sum(weights) <= 0:
            weights = [1.0] * len(valid)
            stake_mode = "unweighted"
            cap = None
        else:
            stake_mode = "capped"
    else:
        weights = [1.0] * len(valid)
        stake_mode = "unweighted"
        cap = None

    pairs = list(zip(probabilities, weights))
    p25 = quantile(probabilities, 0.25)
    p75 = quantile(probabilities, 0.75)
    return {
        "question_id": question_id,
        "n": len(valid),
        "stake_mode": stake_mode,
        "weighted_median": _round(weighted_median(pairs)),
        "median": _round(_median(probabilities)),
        "mean": _round(_mean(probabilities)),
        "p25": _round(p25),
        "p75": _round(p75),
        "iqr": _round(p75 - p25),
        "min": _round(min(probabilities)),
        "max": _round(max(probabilities)),
        "cap_tao": None if cap is None else _round(cap),
        "total_stake_tao": _round(total_stake or 0.0),
    }
