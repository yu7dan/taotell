from __future__ import annotations

from decimal import Decimal

from taotell.mechanism.scoring import (
    brier,
    brier_bp,
    compute_question_scores,
    score,
    score_bp,
)
from taotell.subnet.canonical import parse_utc
from taotell.subnet.scoring import ScoreRow, aggregate_weights, to_u16


def test_brier_bp_is_integer_round_half_up():
    assert brier_bp(7200, 1) == 784
    assert score_bp(7200, 1) == 9216
    assert brier_bp(7200, 0) == 5184
    assert score_bp(7200, 0) == 4816
    assert brier_bp(0, 0) == 0
    assert brier_bp(10000, 1) == 0


def test_decimal_helpers_are_views_of_the_same_integers():
    assert brier("0.72", 1) == Decimal("0.0784")
    assert score("0.72", 1) == Decimal("0.9216")


def test_question_scores_are_integer_rows():
    question = {"id": "q-20261205"}
    resolution = {
        "question_id": "q-20261205",
        "id": "sha256:x",
        "chain_id": "mainnet",
        "void": False,
        "outcome": 1,
    }
    payload = compute_question_scores(
        question,
        resolution,
        [
            {"miner_hotkey": "A", "probability_bp": 7200, "stake_rao": 10},
            {"miner_hotkey": "B", "probability_bp": 3000, "stake_rao": 5},
        ],
        computed_at="2026-12-05T23:50:00Z",
    )
    rows = {row["miner_hotkey"]: row for row in payload["scores"]}
    assert rows["A"]["brier_bp"] == 784
    assert rows["B"]["brier_bp"] == 4900
    assert rows["A"]["weight_bp"] == 6667
    assert rows["B"]["weight_bp"] == 3333
    assert all(isinstance(row["score_bp"], int) for row in payload["scores"])


def test_mechanism_score_rows_carry_the_question_domain():
    """A Score record names the network it belongs to (contract v2 §6/§11)."""
    payload = compute_question_scores(
        {"id": "q-20261205"},
        {
            "question_id": "q-20261205",
            "id": "sha256:x",
            "chain_id": "mainnet",
            "void": False,
            "outcome": 1,
        },
        [{"miner_hotkey": "A", "probability_bp": 7200, "stake_rao": 10}],
        computed_at="2026-12-05T23:50:00Z",
    )
    assert [row["chain_id"] for row in payload["scores"]] == ["mainnet"]


def test_void_produces_no_scores():
    payload = compute_question_scores(
        {"id": "q-20261205"},
        {"question_id": "q-20261205", "chain_id": "mainnet", "void": True, "outcome": None},
        [{"miner_hotkey": "A", "probability_bp": 7200, "stake_rao": 1}],
        computed_at="2026-12-05T23:50:00Z",
    )
    assert payload["scores"] == []


def test_aggregate_weights_use_14_day_half_life_and_u16_encoding():
    now = parse_utc("2026-12-31T00:00:00Z")
    rows = [
        ScoreRow(
            question_id=f"q-{index}",
            miner_hotkey="A",
            coldkey="cold-a",
            score_bp=9000,
            finalized_at=parse_utc("2026-12-30T00:00:00Z"),
            stake_rao=100 * 10**9,
        )
        for index in range(5)
    ]
    result = aggregate_weights(rows, now)
    assert result.eligible == ["A"]
    assert result.weights_bp["A"] == 10000
    assert result.u16["A"] == to_u16(10000) == 65535


def test_50_50_noise_miner_earns_zero_weight():
    now = parse_utc("2026-12-31T00:00:00Z")
    rows = [
        ScoreRow(
            question_id=f"q-{index}",
            miner_hotkey="noise",
            coldkey="cold-noise",
            score_bp=7500,
            finalized_at=parse_utc("2026-12-30T00:00:00Z"),
            stake_rao=100 * 10**9,
        )
        for index in range(5)
    ]
    result = aggregate_weights(rows, now)
    assert result.weights_bp == {}
    assert result.not_ranked == ["noise"]
    assert result.burn_bp == 10000
