"""Brier scoring for one question.

    brier = (probability - outcome)^2
    score = 1 - brier
    weight = min(stake, stake_cap) / sum(min(stake, stake_cap))

Void questions and submissions without a valid reveal produce no Score.
Arithmetic is decimal so any reviewer with a JSON parser reproduces the exact
stored numbers.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from .question import Question

QUANT = Decimal("0.00000001")
WEIGHT_QUANT = Decimal("0.000000001")
DEFAULT_STAKE_CAP_TAO = 100.0


def _dec(value: Any) -> Decimal:
    return Decimal(str(value))


def _q8(value: Decimal) -> Decimal:
    return value.quantize(QUANT, rounding=ROUND_HALF_UP)


def brier(probability: Any, outcome: int) -> Decimal:
    p = _dec(probability)
    o = Decimal(outcome)
    if not (Decimal(0) <= p <= Decimal(1)):
        raise ValueError(f"probability out of range: {probability!r}")
    if outcome not in (0, 1):
        raise ValueError(f"outcome must be 0 or 1, got {outcome!r}")
    return _q8((p - o) ** 2)


def score(probability: Any, outcome: int) -> Decimal:
    return _q8(Decimal(1) - (Decimal(str(probability)) - Decimal(outcome)) ** 2)


def effective_stake(stake: Any, stake_cap: Any) -> Decimal:
    value = _dec(stake)
    if value < 0:
        raise ValueError(f"stake must be non-negative, got {stake!r}")
    cap = _dec(stake_cap)
    if cap <= 0:
        raise ValueError("stake_cap must be positive")
    return min(value, cap)


def compute_question_scores(
    question: Question,
    resolution: dict[str, Any],
    submissions: list[dict[str, Any]],
    *,
    computed_at: str,
    stake_cap_tao: float = DEFAULT_STAKE_CAP_TAO,
) -> dict[str, Any]:
    if resolution["question_id"] != question.id:
        raise ValueError("resolution is for a different question")
    void = bool(resolution["void"])
    outcome = resolution["outcome"]
    if not void and outcome not in (0, 1):
        raise ValueError(f"resolved question needs outcome 0/1, got {outcome!r}")

    base = {
        "schema": 1,
        "question_id": question.id,
        "outcome": outcome,
        "void": void,
        "computed_at": computed_at,
        "params": {
            "stake_cap_tao": float(stake_cap_tao),
            "weight": "min(stake, stake_cap) / sum(min(stake, stake_cap)); equal weights if every stake is 0",
            "brier": "(probability - outcome)^2",
            "score": "1 - brier",
        },
    }
    if void:
        return {
            **base,
            "scores": [],
            "summary": {
                "n_scores": 0,
                "n_invalid_or_unrevealed": len(submissions),
                "total_stake_tao": 0.0,
                "stake_mode": "void",
                "mean_brier": None,
                "mean_score": None,
            },
        }

    eligible = []
    invalid = 0
    for submission in submissions:
        if submission["question_id"] != question.id:
            raise ValueError(f"submission for {submission['question_id']} inside {question.id}")
        if not submission.get("valid") or submission.get("probability") is None:
            invalid += 1
            continue
        eligible.append(submission)

    effective: dict[str, Decimal] = {}
    for submission in eligible:
        effective[submission["miner_hotkey"]] = effective_stake(submission["stake"], stake_cap_tao)
    total_effective = sum(effective.values(), Decimal(0))
    unweighted = total_effective == 0
    capped = any(_dec(s["stake"]) > _dec(stake_cap_tao) for s in eligible)

    rows = []
    for submission in sorted(eligible, key=lambda s: s["miner_hotkey"]):
        probability = submission["probability"]
        brier_value = brier(probability, outcome)
        score_value = score(probability, outcome)
        if unweighted:
            weight = Decimal(1) / Decimal(len(eligible))
        else:
            weight = effective[submission["miner_hotkey"]] / total_effective
        rows.append(
            {
                "question_id": question.id,
                "miner_hotkey": submission["miner_hotkey"],
                "probability": float(_dec(probability).quantize(Decimal("0.01"))),
                "outcome": outcome,
                "brier": float(brier_value),
                "score": float(score_value),
                "stake": round(float(submission["stake"]), 9),
                "weight": float(weight.quantize(WEIGHT_QUANT, rounding=ROUND_HALF_UP)),
                "computed_at": computed_at,
            }
        )

    mean_brier = (
        sum((_dec(row["brier"]) for row in rows), Decimal(0)) / Decimal(len(rows)) if rows else None
    )
    mean_score = (
        sum((_dec(row["score"]) for row in rows), Decimal(0)) / Decimal(len(rows)) if rows else None
    )
    return {
        **base,
        "scores": rows,
        "summary": {
            "n_scores": len(rows),
            "n_invalid_or_unrevealed": invalid,
            "total_stake_tao": round(float(sum((_dec(s["stake"]) for s in eligible), Decimal(0))), 9),
            "stake_mode": "unweighted" if unweighted else ("capped" if capped else "stake"),
            "mean_brier": None if mean_brier is None else float(_q8(mean_brier)),
            "mean_score": None if mean_score is None else float(_q8(mean_score)),
        },
    }
