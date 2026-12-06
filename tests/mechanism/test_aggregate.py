from __future__ import annotations

from decimal import Decimal

import pytest

from taotell.mechanism.aggregate import (
    calibration,
    cluster_hotkeys,
    consensus,
    decay_factor,
    miner_aggregates,
    validator_weights,
    weighted_median,
    weighted_quantile,
)


def sub(hotkey: str, probability: float, stake: float, valid: bool = True):
    return {"miner_hotkey": hotkey, "probability": probability, "stake": stake, "valid": valid}


def test_weighted_median_basics():
    assert weighted_median([(0.2, Decimal(1)), (0.8, Decimal(1))]) == 0.5
    assert weighted_median([(0.2, Decimal(1)), (0.8, Decimal(3))]) == 0.8
    assert weighted_median([(0.9, Decimal(1))]) == 0.9
    assert weighted_quantile([(0.1, Decimal(1)), (0.2, Decimal(1)), (0.9, Decimal(1))], 0.5) == 0.2


def test_consensus_cap_stops_one_whale_from_owning_the_median():
    small = [sub(f"hk{i:02d}", 0.30, 1.0) for i in range(20)]
    whale = [sub("whale", 0.99, 10_000.0)]
    result = consensus("q", small + whale)
    assert result["n"] == 21
    assert result["stake_mode"] == "capped"
    # Dynamic cap: 3x the median stake (1.0), so the whale holds 3/23 of the weight.
    assert result["stake_cap_tao"] == 3.0
    assert result["weighted_median"] == 0.3
    assert result["median"] == 0.3

    uncapped = consensus("q", small + whale, cap_multiple=1_000_000.0)
    assert uncapped["weighted_median"] == 0.99


def test_consensus_reports_dispersion_next_to_the_median():
    result = consensus("q", [sub("a", 0.2, 1), sub("b", 0.4, 1), sub("c", 0.6, 1), sub("d", 0.8, 1)])
    assert result["p25"] == 0.35
    assert result["p75"] == 0.65
    assert result["iqr"] == pytest.approx(0.3)
    assert result["mean"] == pytest.approx(0.5)
    assert result["min"] == 0.2 and result["max"] == 0.8


def test_consensus_ignores_unrevealed_and_unweighted_when_all_stakes_zero():
    result = consensus(
        "q",
        [sub("a", 0.2, 0.0), sub("b", 0.8, 0.0), {**sub("c", 0.5, 9.0), "valid": False}],
    )
    assert result["n"] == 2
    assert result["stake_mode"] == "unweighted"
    assert result["weighted_median"] == 0.5


def test_empty_consensus_is_explicit():
    result = consensus("q", [])
    assert result["n"] == 0 and result["weighted_median"] is None and result["stake_mode"] == "empty"


def rows_for(hotkey: str, probabilities: list[float], *, resolved_at: str, stake: float = 10.0, outcome: int = 1):
    return [
        {
            "miner_hotkey": hotkey,
            "question_id": f"q-{hotkey}-{resolved_at[:10]}-{index}",
            "probability": probability,
            "outcome": outcome,
            "brier": (probability - outcome) ** 2,
            "score": 1 - (probability - outcome) ** 2,
            "stake": stake,
            "resolved_at": resolved_at,
            "void": False,
        }
        for index, probability in enumerate(probabilities)
    ]


def test_decay_factor_halves_after_one_half_life():
    assert decay_factor("2026-12-05T00:00:00Z", "2026-12-05T00:00:00Z", 30) == 1.0
    assert decay_factor("2026-12-05T00:00:00Z", "2027-01-04T00:00:00Z", 30) == pytest.approx(0.5)
    assert decay_factor("2026-12-05T00:00:00Z", "2026-12-06T00:00:00Z", 30) == pytest.approx(
        0.5 ** (1 / 30)
    )


def test_miner_aggregate_weights_recent_questions_more_and_applies_min_questions():
    old = rows_for("miner-a", [0.9, 0.9], resolved_at="2026-01-01T00:00:00Z")
    new = rows_for("miner-a", [0.5, 0.5], resolved_at="2026-12-04T00:00:00Z")
    aggregates = miner_aggregates(old + new, now="2026-12-05T00:00:00Z", min_questions=5)
    assert len(aggregates) == 1
    item = aggregates[0]
    assert item["n_questions"] == 4
    assert item["eligible"] is False
    # Recent 0.5 forecasts dominate: the old 0.9s are decayed to almost nothing,
    # so the decayed score is near the recent 0.75, below the flat mean.
    assert item["decayed_score"] == pytest.approx(0.75, abs=1e-3)
    assert item["decayed_score"] < item["mean_score"]
    assert len(item["calibration"]) == 10


def test_void_rows_are_excluded_from_aggregates():
    rows = rows_for("miner-a", [0.5], resolved_at="2026-12-04T00:00:00Z")
    rows.append({**rows[0], "question_id": "void-q", "void": True})
    aggregates = miner_aggregates(rows, now="2026-12-05T00:00:00Z")
    assert aggregates[0]["n_questions"] == 1


def aggregate(hotkey: str, n: int, score_value: float, stake: float):
    return {
        "miner_hotkey": hotkey,
        "n_questions": n,
        "eligible": n >= 5,
        "decayed_score": score_value,
        "decayed_brier": 1 - score_value,
        "mean_score": score_value,
        "mean_brier": 1 - score_value,
        "total_decay_weight": float(n),
        "stake": stake,
        "last_resolved_at": "2026-12-04T00:00:00Z",
        "calibration": [],
    }


def test_validator_weights_normalize_and_respect_maturity():
    aggregates = [
        aggregate("good", 10, 0.90, 10.0),
        aggregate("rookie", 1, 0.90, 10.0),
        aggregate("bad", 10, 0.20, 10.0),
    ]
    result = validator_weights(aggregates, min_questions=5)
    weights = result["weights"]
    assert sum(weights.values()) == pytest.approx(1.0, abs=1e-6)
    # A long, mediocre record outranks one lucky question: maturity is a ramp.
    assert weights["good"] > weights["bad"] > weights["rookie"]
    assert result["params"]["stake_reference"] == 10.0


def test_validator_weights_stake_multiplier_is_bounded_and_zero_stake_is_excluded():
    aggregates = [
        aggregate("small-a", 10, 0.80, 1.0),
        aggregate("small-b", 10, 0.80, 1.0),
        aggregate("whale", 10, 0.80, 10_000.0),
        aggregate("zero", 10, 0.80, 0.0),
    ]
    result = validator_weights(aggregates, stake_cap_tao=100.0)
    detail = result["detail"]
    assert result["params"]["stake_reference"] == 1.0  # median of effective [1, 1, 100]
    assert detail["whale"]["stake_multiplier"] == 2.0  # sqrt(100/1) clipped at the ceiling
    assert detail["small-a"]["stake_multiplier"] == 1.0
    assert result["weights"]["zero"] == 0.0
    assert result["weights"]["whale"] == pytest.approx(2.0 * result["weights"]["small-a"], abs=1e-6)
    assert sum(result["weights"].values()) == pytest.approx(1.0, abs=1e-6)


def test_sybil_cluster_is_capped_at_its_strongest_member():
    aggregates = [aggregate(f"clone{i}", 10, 0.80, 10.0) for i in range(3)]
    aggregates.append(aggregate("honest", 10, 0.40, 10.0))
    baseline = validator_weights(aggregates)
    clustered = validator_weights(aggregates, clusters=[["clone0", "clone1", "clone2"]])
    assert len(clustered["cluster_adjustments"]) == 1
    assert sum(clustered["weights"].values()) == pytest.approx(1.0, abs=1e-6)
    clones_before = sum(baseline["weights"][f"clone{i}"] for i in range(3))
    clones_after = sum(clustered["weights"][f"clone{i}"] for i in range(3))
    assert clones_after < clones_before
    assert clustered["weights"]["honest"] > baseline["weights"]["honest"]
    # The cluster's total is capped at its strongest member's raw weight.
    assert clustered["cluster_adjustments"][0]["cluster_weight_after"] == pytest.approx(0.8)


def test_cluster_detection_groups_identical_predictors_only():
    rows = []
    for index in range(6):
        rows.append(
            {"miner_hotkey": "clone1", "question_id": f"q{index}", "probability": 0.5, "outcome": 1, "void": False}
        )
        rows.append(
            {"miner_hotkey": "clone2", "question_id": f"q{index}", "probability": 0.5, "outcome": 1, "void": False}
        )
        rows.append(
            {"miner_hotkey": "independent", "question_id": f"q{index}", "probability": 0.9 - 0.1 * index, "outcome": 1, "void": False}
        )
    clusters = cluster_hotkeys(rows)
    assert clusters == [["clone1", "clone2"]]


def test_calibration_buckets_are_data_driven():
    rows = [
        {"probability": 0.05, "outcome": 0},
        {"probability": 0.05, "outcome": 1},
        {"probability": 0.95, "outcome": 1},
    ]
    buckets = calibration(rows)
    assert buckets[0]["n"] == 2 and buckets[0]["observed_rate"] == 0.5
    assert buckets[9]["n"] == 1 and buckets[9]["observed_rate"] == 1.0
    assert sum(bucket["n"] for bucket in buckets) == 3
