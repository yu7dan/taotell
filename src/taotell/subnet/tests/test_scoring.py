from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from taotell.subnet.scoring import (
    MIN_FINALIZED_QUESTIONS,
    ScoreRow,
    aggregate_weights,
    brier_bp,
    cap_per_coldkey,
    decayed_score_bp,
    normalize_bp,
    raw_weight_bp,
    score_bp,
    to_u16,
)

NOW = datetime(2026, 12, 13, tzinfo=UTC)


def row(hotkey: str, score: int, days_ago: float = 0.0, stake: int = 10 * 10**9,
        coldkey: str | None = None, question: str = "q1") -> ScoreRow:
    return ScoreRow(
        question_id=question,
        miner_hotkey=hotkey,
        coldkey=coldkey or hotkey,
        score_bp=score,
        finalized_at=NOW - timedelta(days=days_ago),
        stake_rao=stake,
    )


def test_brier_and_score_contract_example() -> None:
    # contract §6 example: probability 0.72 (7200 bp) against outcome 1 -> 784 / 9216
    assert brier_bp(7200, 1) == 784
    assert score_bp(7200, 1) == 9216


@pytest.mark.parametrize(
    "probability_bp,outcome,expected",
    [(0, 0, 0), (10000, 1, 0), (0, 1, 10000), (10000, 0, 10000), (5000, 1, 2500)],
)
def test_brier_extremes(probability_bp: int, outcome: int, expected: int) -> None:
    assert brier_bp(probability_bp, outcome) == expected


def test_brier_rejects_bad_outcome() -> None:
    with pytest.raises(ValueError):
        brier_bp(5000, 2)


def test_decay_halves_every_fourteen_days() -> None:
    fresh = decayed_score_bp([row("a", 8000)], NOW)
    old = decayed_score_bp([row("a", 8000, days_ago=14)], NOW)
    assert fresh == old == 8000
    mixed = decayed_score_bp([row("a", 10000, days_ago=14), row("a", 5000)], NOW)
    # older row carries half the weight: (10000*0.5 + 5000*1) / 1.5 = 6666.67
    assert mixed == 6667


def test_raw_weight_uses_integer_sqrt() -> None:
    assert raw_weight_bp(7000, 100 * 10**9) == 2000 * 10  # (2000) * isqrt(100)
    assert raw_weight_bp(7000, 10**9) == 2000
    assert raw_weight_bp(4000, 10**9) == 0


def test_normalize_sums_to_total() -> None:
    normalized = normalize_bp({"a": 1, "b": 1, "c": 1})
    assert sum(normalized.values()) == 10000
    assert normalized == {"a": 3334, "b": 3333, "c": 3333}


def test_normalize_all_zero() -> None:
    assert normalize_bp({"a": 0, "b": 0}) == {"a": 0, "b": 0}


def test_coldkey_cap_redistributes() -> None:
    weights = {"a1": 3000, "a2": 1000, "b": 2000, "c": 1000, "d": 1000, "e": 1000, "f": 1000}
    coldkeys = {hotkey: hotkey for hotkey in weights} | {"a1": "cold-a", "a2": "cold-a"}
    capped = cap_per_coldkey(weights, coldkeys, cap_bp=2000)
    assert sum(capped.values()) == 10000
    assert capped["a1"] + capped["a2"] <= 2000
    assert capped["b"] > weights["b"] or capped["c"] > weights["c"]


def test_coldkey_cap_is_hard_when_every_group_is_capped() -> None:
    # two coldkeys cannot hold 10000 bp under a 2000 bp cap: the cap wins and
    # the vector sums to less than 10000 instead of silently exceeding it.
    capped = cap_per_coldkey({"a": 6000, "b": 4000}, {"a": "cold-a", "b": "cold-b"}, cap_bp=2000)
    assert capped == {"a": 2000, "b": 2000}


def test_coldkey_cap_never_exceeds_limit_with_five_coldkeys() -> None:
    weights = {"a": 3000, "b": 2000, "c": 2000, "d": 1500, "e": 1500}
    coldkeys = {hotkey: hotkey for hotkey in weights}
    capped = cap_per_coldkey(weights, coldkeys, cap_bp=2000)
    assert max(capped.values()) <= 2000
    assert sum(capped.values()) == 10000


def test_coldkey_cap_requires_every_coldkey() -> None:
    with pytest.raises(ValueError):
        cap_per_coldkey({"a": 1000, "b": 1000}, {"a": "cold-a"}, cap_bp=2000)


def test_u16_encoding() -> None:
    assert to_u16(0) == 0
    assert to_u16(10000) == 65535
    assert to_u16(5000) == 32768
    assert to_u16(310) == 2032


def test_aggregate_marks_not_ranked_below_five_questions() -> None:
    rows = [row("a", 9000, question=f"q{index}") for index in range(MIN_FINALIZED_QUESTIONS - 1)]
    result = aggregate_weights(rows, NOW)
    assert result.not_ranked == ["a"]
    assert result.weights_bp == {}


def test_aggregate_weights_eligible_miner_is_capped() -> None:
    rows = [row("a", 9000, question=f"q{index}") for index in range(MIN_FINALIZED_QUESTIONS)]
    result = aggregate_weights(rows, NOW)
    assert result.eligible == ["a"]
    # one coldkey can hold at most 2000 bp of the 10000 bp budget
    assert result.weights_bp == {"a": 2000}
    assert result.u16 == {"a": 13107}


def test_aggregate_equal_weights_when_raw_is_zero() -> None:
    rows = [
        row("a", 5000, question=f"q{index}")
        for index in range(MIN_FINALIZED_QUESTIONS)
    ] + [
        row("b", 5000, question=f"q{index}")
        for index in range(MIN_FINALIZED_QUESTIONS)
    ]
    result = aggregate_weights(rows, NOW)
    assert result.eligible == ["a", "b"]
    assert result.weights_bp == {"a": 2000, "b": 2000}  # hard 2000 bp per coldkey


def test_aggregate_prefers_higher_score_and_stake() -> None:
    scores = {"good": 9900, "m2": 9500, "m3": 9000, "m4": 8500, "m5": 8000, "meh": 7500}
    rows = [
        row(hotkey, score, question=f"q{index}", stake=100 * 10**9)
        for hotkey, score in scores.items()
        for index in range(MIN_FINALIZED_QUESTIONS)
    ]
    result = aggregate_weights(rows, NOW)
    assert result.weights_bp["good"] > result.weights_bp["meh"]
    assert sum(result.weights_bp.values()) == 10000
