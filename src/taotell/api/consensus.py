"""Board consensus: a thin adapter over the mechanism's integer consensus.

The formula has exactly one implementation, in
:mod:`taotell.mechanism.aggregate` (median with a per-miner stake cap,
nearest-rank percentiles, unweighted below five meaningful stakes). This module
only moves shapes:

* :func:`consensus_bp` turns dataset submissions into the mechanism's rows
  (``probability_bp`` / ``stake_rao`` / ``eligible``) and returns integer basis
  points untouched;
* :func:`display_consensus` converts those integers to display floats at the
  rendering boundary, where a reader needs ``0.72`` rather than ``7200``.

The duplicate implementation this module used to carry was a review finding;
there is now one formula and the board cannot disagree with the mechanism.
"""

from __future__ import annotations

from typing import Any

from taotell.mechanism.aggregate import consensus as mechanism_consensus

BASIS_POINTS = 10_000.0
RAO_PER_TAO = 1_000_000_000.0


def consensus_bp(
    question_id: str,
    submissions: list[dict[str, Any]],
    *,
    stake_cap_tao: float | None = None,
) -> dict[str, Any]:
    """Integer-bp consensus for one question, straight from the mechanism.

    ``submissions`` are the dataset's normalized rows; rows without a revealed
    ``probability_bp`` are dropped, and rows flagged ``valid=false`` or
    ``eligible=false`` (for example by the next-round cooldown) are excluded
    before any consensus statistic, exactly as the mechanism requires.
    """
    rows = [
        {
            "miner_hotkey": submission["miner_hotkey"],
            "probability_bp": submission["probability_bp"],
            "stake_rao": submission.get("stake_rao") or 0,
            "eligible": (
                submission.get("valid", True) is not False
                and submission.get("eligible", True) is not False
            ),
        }
        for submission in submissions
        if submission.get("probability_bp") is not None and submission.get("miner_hotkey")
    ]
    return mechanism_consensus(question_id, rows, stake_cap_tao=stake_cap_tao)


def _fraction(basis_points: Any) -> float | None:
    if basis_points is None:
        return None
    return round(float(basis_points) / BASIS_POINTS, 6)


def _tao(rao: Any) -> float | None:
    if rao is None:
        return None
    return round(float(rao) / RAO_PER_TAO, 9)


def display_consensus(aggregate_bp: dict[str, Any]) -> dict[str, Any]:
    """The mechanism's integer view, converted once for display."""
    p25 = aggregate_bp.get("p25_bp")
    p75 = aggregate_bp.get("p75_bp")
    cap = aggregate_bp.get("cap_tao")
    return {
        "question_id": aggregate_bp.get("question_id"),
        "n": int(aggregate_bp.get("n") or 0),
        "median": _fraction(aggregate_bp.get("median_bp")),
        "mean": _fraction(aggregate_bp.get("mean_bp")),
        "p25": _fraction(p25),
        "p75": _fraction(p75),
        "iqr": None if p25 is None or p75 is None else round((int(p75) - int(p25)) / BASIS_POINTS, 6),
        "cap_tao": None if cap is None else float(cap),
        "total_stake_tao": _tao(aggregate_bp.get("total_stake_rao")) or 0.0,
        "stake_mode": str(aggregate_bp.get("stake_mode") or "unweighted"),
    }
