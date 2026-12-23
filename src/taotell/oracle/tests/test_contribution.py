"""Contribution scoring: integer exactness, the gate, and the pay rule."""

from __future__ import annotations

import itertools
import random

import pytest

from taotell.oracle.contribution import (
    BP,
    COEF_ONE,
    DEFAULT_PARAMS,
    Params,
    Resolved,
    brier_units,
    compute_epoch,
    floor_div,
    monotone,
    normalize,
    oracle_forecast_bp,
    to_u16,
)
from taotell.oracle.lab import DAY_BLOCKS, honest_population, make_world


def test_floor_div_floors_negative_operands():
    assert floor_div(7, 2) == 3
    assert floor_div(-7, 2) == -4
    assert floor_div(-8, 2) == -4
    assert floor_div(0, 5) == 0
    for numerator in range(-50, 50):
        for denominator in (1, 2, 3, 7):
            assert floor_div(numerator, denominator) == numerator // denominator
    with pytest.raises(ValueError):
        floor_div(1, 0)


def test_normalize_sums_exactly_and_is_order_independent():
    raw = {"a": 1, "b": 1, "c": 1}
    assert sum(normalize(raw, BP).values()) == BP
    assert normalize(raw, BP) == normalize(dict(reversed(list(raw.items()))), BP)
    assert normalize({"a": 0, "b": 0}, BP) == {"a": 0, "b": 0}
    assert normalize({"a": 3, "b": 1}, 100) == {"a": 75, "b": 25}


def test_brier_units_is_exact():
    assert brier_units(5000, 1) == 25_000_000
    assert brier_units(5000, 0) == 25_000_000
    assert brier_units(10000, 1) == 0
    assert brier_units(50, 1) == 9950 * 9950


def test_empty_window_burns_everything():
    result = compute_epoch([], {})
    assert result.burn_bp == BP and result.weights_bp == {}


def test_reference_copy_and_coin_earn_nothing():
    world = make_world(11)
    sheets = {
        "copy": dict(world.reference),
        "coin": {q: 5000 for q in world.ids},
    }
    result = compute_epoch(world.resolved, sheets)
    assert result.weights_bp == {}
    assert result.burn_bp == BP
    assert result.miners["copy"].skill_sum == 0
    assert not result.miners["copy"].eligible
    assert not result.miners["coin"].eligible


def test_informed_miner_is_paid_and_oracle_beats_reference():
    world = make_world(11)
    sheets, seniority = honest_population(world)
    result = compute_epoch(world.resolved, sheets, seniority)
    assert "5Honest_best_123" in result.weights_bp
    assert "5Honest_baseline_only" not in result.weights_bp
    assert result.oracle_loss < result.reference_loss
    assert result.skill_bp > 0
    assert sum(result.weights_bp.values()) + result.burn_bp == BP
    best = result.miners["5Honest_best_123"]
    assert 0 < best.coefficient <= COEF_ONE
    assert best.pay > 0


def test_result_does_not_depend_on_input_order():
    world = make_world(5)
    sheets, seniority = honest_population(world)
    forward = compute_epoch(world.resolved, sheets, seniority)
    shuffled_questions = list(world.resolved)
    random.Random(1).shuffle(shuffled_questions)
    shuffled_sheets = dict(reversed(list(sheets.items())))
    backward = compute_epoch(shuffled_questions, shuffled_sheets, seniority)
    assert forward.weights_bp == backward.weights_bp
    assert forward.oracle_loss == backward.oracle_loss
    assert forward.coefficients() == backward.coefficients()


def test_min_batches_keeps_a_short_window_unpaid():
    world = make_world(3, batches=DEFAULT_PARAMS.min_batches - 1, per_batch=40)
    sheets, seniority = honest_population(world)
    result = compute_epoch(world.resolved, sheets, seniority)
    assert result.weights_bp == {}
    assert "batches" in result.miners["5Honest_best_123"].reason


def test_identical_sheets_are_one_sheet_and_the_senior_identity_keeps_it():
    world = make_world(7)
    sheets, seniority = honest_population(world)
    alone = compute_epoch(world.resolved, sheets, seniority)
    for index in range(20):
        sheets[f"5Clone{index:02d}"] = dict(sheets["5Honest_best_123"])
        seniority[f"5Clone{index:02d}"] = DAY_BLOCKS
    crowded = compute_epoch(world.resolved, sheets, seniority)
    assert crowded.weights_bp == alone.weights_bp
    assert crowded.miners["5Clone00"].reason == "duplicate of 5Honest_best_123"


def test_self_cloning_does_not_change_the_total():
    world = make_world(7)
    base, seniority = honest_population(world)
    model = world.sheet((0, 1, 4), 0.03, "attacker")
    one = dict(base)
    one["5S_000"] = model
    single = compute_epoch(world.resolved, one, {**seniority, "5S_000": 30 * DAY_BLOCKS})
    many = dict(base)
    ages = dict(seniority)
    for index in range(10):
        many[f"5S_{index:03d}"] = dict(model)
        ages[f"5S_{index:03d}"] = 30 * DAY_BLOCKS if index == 0 else DAY_BLOCKS
    cloned = compute_epoch(world.resolved, many, ages)
    total = sum(v for h, v in cloned.weights_bp.items() if h.startswith("5S_"))
    assert total == single.weights_bp["5S_000"]


def test_abstention_counts_as_the_reference():
    world = make_world(9)
    sheets, seniority = honest_population(world)
    full = sheets["5Honest_best_123"]
    padded = dict(sheets)
    padded["5Honest_best_123"] = {
        q: v for q, v in full.items() if v != world.reference[q]
    }
    # dropping answers equal to the reference changes nothing but the count
    a = compute_epoch(world.resolved, sheets, seniority)
    b = compute_epoch(world.resolved, padded, seniority)
    assert a.miners["5Honest_best_123"].skill_sum == b.miners["5Honest_best_123"].skill_sum
    assert a.weights_bp == b.weights_bp


def test_payout_scales_with_oracle_skill():
    world = make_world(11)
    sheets, seniority = honest_population(world)
    generous = compute_epoch(world.resolved, sheets, seniority, Params(full_payout_skill_bp=100))
    strict = compute_epoch(world.resolved, sheets, seniority, Params(full_payout_skill_bp=9000))
    assert generous.burn_bp == 0
    assert 0 < strict.miners_total_bp < BP
    assert strict.miners_total_bp == strict.skill_bp * BP // 9000 or abs(
        strict.miners_total_bp - strict.skill_bp * BP // 9000
    ) <= 1


def test_rejects_malformed_input():
    question = Resolved("q1", "b1", 5000, 1)
    with pytest.raises(ValueError):
        compute_epoch([question, question], {})
    with pytest.raises(ValueError):
        compute_epoch([Resolved("q1", "b1", 5000, 2)], {})
    with pytest.raises(ValueError):
        compute_epoch([question], {"m": {"q1": 10001}})


def test_oracle_forecast_moves_from_the_reference_by_the_fitted_coefficients():
    half = COEF_ONE // 2
    assert oracle_forecast_bp(4000, {"a": 6000}, {"a": half}) == 5000
    assert oracle_forecast_bp(4000, {}, {"a": half}) == 4000
    assert oracle_forecast_bp(4000, {"a": 6000, "b": 2000}, {"a": half, "b": half}) == 4000
    assert oracle_forecast_bp(200, {"a": 50}, {"a": COEF_ONE}) == 100  # clamped
    assert oracle_forecast_bp(9000, {"a": 9950}, {"a": COEF_ONE}) == 9900


def test_to_u16_routes_the_burn():
    assert to_u16({"m": 4000}, "burn", 6000) == {"m": 26214, "burn": 39321}
    assert to_u16({}, "burn", BP) == {"burn": 65535}
    assert to_u16({"m": BP}, None, 0) == {"m": 65535}


def test_pays_sum_to_the_error_the_oracle_removes():
    world = make_world(11)
    sheets, seniority = honest_population(world)
    result = compute_epoch(world.resolved, sheets, seniority)
    paid = sum(report.pay for report in result.miners.values())
    removed = result.reference_loss - result.oracle_loss
    assert removed > 0
    assert abs(paid // (COEF_ONE * COEF_ONE) - removed) <= 1
    assert [result.miners[h].rank for h in result.ranking] == list(range(1, len(result.ranking) + 1))


def test_nothing_ranked_below_a_miner_can_reduce_its_pay():
    world = make_world(7)
    sheets, seniority = honest_population(world)
    alone = compute_epoch(world.resolved, sheets, seniority)
    best = "5Honest_best_123"
    rng = random.Random(3)
    crowded, ages = dict(sheets), dict(seniority)
    for index in range(30):  # late registrants with the best miner's sheet, +-1%
        crowded[f"5Copy{index:02d}"] = {
            q: min(9950, max(50, v + rng.choice((-100, -50, 0, 50, 100)))) for q, v in sheets[best].items()
        }
        ages[f"5Copy{index:02d}"] = DAY_BLOCKS
    result = compute_epoch(world.resolved, crowded, ages)
    assert result.miners[best].pay == alone.miners[best].pay
    assert result.miners[best].rank <= alone.miners[best].rank
    copies = sum(v for h, v in result.weights_bp.items() if h.startswith("5Copy"))
    assert copies <= 100  # under 1% between thirty identities
    assert result.weights_bp[best] >= alone.weights_bp[best] - 100


def test_a_newcomer_overtakes_only_with_a_margin_and_significance():
    world = make_world(5)
    incumbent = world.sheet((0, 1, 2), 0.03, "incumbent")
    # a hotkey registered 4 days ago can only have answered the last 16 of the 40 batches
    tail = set(world.ids[len(world.ids) - 16 * world.per_batch :])
    seniority = {"5Old": 60 * DAY_BLOCKS, "5New": 16 * 1800}  # 1800 blocks = 6 h = one batch

    def recent(sheet):
        return {q: v for q, v in sheet.items() if q in tail}

    # the same information, re-derived with its own noise: not better, stays below
    same = compute_epoch(
        world.resolved, {"5Old": incumbent, "5New": recent(world.sheet((0, 1, 2), 0.03, "again"))}, seniority
    )
    assert same.ranking[0] == "5Old"
    assert same.weights_bp["5Old"] > 5 * same.weights_bp.get("5New", 0)
    # strictly more information: better by far more than 5%, and significantly
    better = compute_epoch(
        world.resolved,
        {"5Old": incumbent, "5New": recent(world.sheet((0, 1, 2, 3, 4), 0.03, "more"))},
        seniority,
    )
    assert better.ranking == ["5New", "5Old"]
    assert better.weights_bp["5New"] > better.weights_bp.get("5Old", 0)


def test_ranking_normalises_by_the_batches_a_hotkey_could_have_answered():
    world = make_world(7)
    incumbent = world.sheet((0, 1, 2), 0.03, "incumbent")
    tail = set(world.ids[len(world.ids) - 16 * world.per_batch :])
    better = {q: v for q, v in world.sheet((0, 1, 2, 3, 4), 0.03, "more").items() if q in tail}
    # the same sheet from a 4-day-old hotkey: it existed only for those batches
    newcomer = compute_epoch(
        world.resolved,
        {"5Old": incumbent, "5New": better},
        {"5Old": 60 * DAY_BLOCKS, "5New": 16 * 1800},
    )
    assert newcomer.ranking == ["5New", "5Old"]
    # the same sheet from an old hotkey that sat out the first 24 batches: charged for them
    abstainer = compute_epoch(
        world.resolved,
        {"5Old": incumbent, "5Old2": better},
        {"5Old": 60 * DAY_BLOCKS, "5Old2": 60 * DAY_BLOCKS},
    )
    assert abstainer.ranking == ["5Old", "5Old2"]
    assert abstainer.weights_bp["5Old2"] < newcomer.weights_bp.get("5Old", 0)
    assert abstainer.miners["5Old2"].weight_bp < abstainer.weights_bp["5Old"]


def test_rank_margin_blocks_a_lucky_near_copy():
    world = make_world(9)
    original = world.sheet((0, 1, 2), 0.03, "original")
    rng = random.Random(1)
    sheets = {"5Original": original}
    seniority = {"5Original": 30 * DAY_BLOCKS}
    for index in range(60):
        sheets[f"5Near{index:02d}"] = {
            q: min(9950, max(50, v + rng.choice((-50, 0, 50)))) for q, v in original.items()
        }
        seniority[f"5Near{index:02d}"] = DAY_BLOCKS
    result = compute_epoch(world.resolved, sheets, seniority)
    assert result.ranking[0] == "5Original"
    assert result.weights_bp["5Original"] >= 9800 - result.burn_bp


def test_monotone_projects_a_ladder_onto_non_increasing_values():
    assert monotone([9000, 7000, 5000, 3000, 1000]) == [9000, 7000, 5000, 3000, 1000]
    assert monotone([8700, 6700, 6800, 7600, 6100]) == [8700, 7033, 7033, 7033, 6100]
    assert monotone([1000, 2000, 3000]) == [2000, 2000, 2000]
    assert monotone([5000]) == [5000] and monotone([]) == []
    for values in ([3, 9, 1, 8, 2], [100, 100, 101], [0, 10000, 0, 10000]):
        out = monotone(values)
        assert all(a >= b for a, b in itertools.pairwise(out))
        assert abs(sum(out) - sum(values)) < len(values)  # pooling keeps the mean, up to flooring
