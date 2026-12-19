"""Integer scoring (contract v2 §6), delegated to ``taotell.subnet.scoring``.

There is exactly one Brier implementation in this repository:

    brier_bp = ((probability_bp - outcome * 10000)^2 + 5000) // 10000
    score_bp = 10000 - brier_bp

The decimal helpers below are display conveniences over the same integers.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from taotell.subnet.scoring import (  # noqa: F401 - re-exported
    BP_DENOMINATOR,
    MIN_DECAYED_SCORE_BP,
    MIN_FINALIZED_QUESTIONS,
    NO_INFORMATION_SCORE_BP,
    ScoreRow,
    WeightResult,
    aggregate_weights,
    brier_bp,
    decayed_score_bp,
    effective_stake_rao,
    normalize_bp,
    raw_weight_bp,
    score_bp,
    to_u16,
)


def brier(probability: Any, outcome: int) -> Decimal:
    """Decimal view of ``brier_bp`` for display only (8 dp, exact from bp)."""
    return Decimal(brier_bp(_probability_bp(probability), outcome)) / Decimal(10000)


def score(probability: Any, outcome: int) -> Decimal:
    return Decimal(score_bp(_probability_bp(probability), outcome)) / Decimal(10000)


def _probability_bp(value: Any) -> int:
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 10000:
        return value
    return int(Decimal(str(value)) * 10000)


def compute_question_scores(
    question: dict[str, Any],
    resolution: dict[str, Any],
    submissions: list[dict[str, Any]],
    *,
    computed_at: str,
) -> dict[str, Any]:
    """Score every revealed submission of one finalized question."""
    if resolution["question_id"] != question["id"]:
        raise ValueError("resolution is for a different question")
    void = bool(resolution["void"])
    outcome = resolution["outcome"]
    if not void and outcome not in (0, 1):
        raise ValueError(f"resolved question needs outcome 0/1, got {outcome!r}")

    base = {
        "schema": 2,
        "question_id": question["id"],
        "resolution_id": resolution.get("id"),
        "outcome": outcome,
        "void": void,
        "computed_at": computed_at,
    }
    if void:
        return {**base, "scores": [], "summary": {"n_scores": 0, "n_unrevealed": len(submissions)}}

    rows = []
    for submission in submissions:
        probability_bp = int(submission["probability_bp"])
        rows.append(
            {
                "type": "score",
                "schema": 2,
                "question_id": question["id"],
                "chain_id": resolution["chain_id"],
                "miner_hotkey": submission["miner_hotkey"],
                "probability_bp": probability_bp,
                "outcome": int(outcome),
                "brier_bp": brier_bp(probability_bp, int(outcome)),
                "score_bp": score_bp(probability_bp, int(outcome)),
                "stake_rao": str(int(submission.get("stake_rao", 0))),
                "computed_at": computed_at,
                "resolution_id": resolution.get("id"),
            }
        )
    rows.sort(key=lambda row: row["miner_hotkey"])

    stake_weights = normalize_bp({row["miner_hotkey"]: int(row["stake_rao"]) for row in rows})
    if not any(stake_weights.values()):
        stake_weights = normalize_bp({row["miner_hotkey"]: 1 for row in rows})
    for row in rows:
        row["weight_bp"] = stake_weights[row["miner_hotkey"]]

    return {
        **base,
        "scores": rows,
        "summary": {
            "n_scores": len(rows),
            "n_unrevealed": 0,
            "mean_brier_bp": sum(row["brier_bp"] for row in rows) // len(rows) if rows else None,
            "mean_score_bp": sum(row["score_bp"] for row in rows) // len(rows) if rows else None,
        },
    }
