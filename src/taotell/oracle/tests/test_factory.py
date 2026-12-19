"""Question factory: selection, ladders, reference, resolution."""

from __future__ import annotations

import pytest

from taotell.oracle import factory
from taotell.oracle.rounds import Schedule, parse_iso

GENESIS = parse_iso("2026-12-22T00:00:00Z")
SCHEDULE = Schedule(genesis=GENESIS)
RAO = factory.RAO


def subnet(price_ppm=50_000, emission=1_000_000, registered_at=100, tao=10**15, moving=None):
    alpha = tao * 1_000_000 // price_ppm
    bits = ((moving if moving is not None else price_ppm) << 32) // 1_000_000
    return {
        "tao": tao,
        "alpha": alpha,
        "moving_price_bits": bits,
        "tao_in_emission": emission,
        "registered_at": registered_at,
    }


def section(index, subnets):
    return {
        "chain": "finney",
        "block": 1000 + 1800 * index,
        "hash": f"0x{index:064x}",
        "timestamp_ms": (GENESIS + 21600 * index) * 1000,
        "subnets": {str(n): row for n, row in subnets.items()},
    }


def history(rounds=30, wiggle=(0, 2000, -1500, 500, -800, 1200)):
    sections = []
    for index in range(rounds):
        step = wiggle[index % len(wiggle)]
        sections.append(
            section(
                index,
                {
                    1: subnet(50_000 + step // 10, emission=3_000_000 + step * 100),
                    2: subnet(20_000 + step // 20, emission=2_000_000 + step * 50),
                    3: subnet(9_000, emission=1_000_000),  # constant: scale is clamped to the minimum
                },
            )
        )
    return sections


def test_metric_values_are_integer_storage_arithmetic():
    row = {"tao": 180990310989195, "alpha": 3381061185977735, "moving_price_bits": 229656481, "tao_in_emission": 6876319}
    assert factory.metric_value("pool_price", row) == 180990310989195 * RAO // 3381061185977735
    assert factory.metric_value("moving_price", row) == (229656481 * RAO) >> 32
    assert factory.metric_value("tao_in_emission", row) == 6876319
    assert factory.metric_value("tao_reserve", row) == 180990310989195
    assert factory.metric_value("pool_price", {"tao": 5, "alpha": 0}) is None
    assert factory.metric_value("tao_in_emission", {"tao_in_emission": 0}) is None
    assert factory.metric_value("pool_price", None) is None
    with pytest.raises(ValueError):
        factory.metric_value("nonsense", row)


def test_selection_is_by_emission_then_netuid_and_skips_root_and_empty_pools():
    current = section(0, {0: subnet(emission=10**9), 5: subnet(emission=7), 3: subnet(emission=7), 9: subnet(emission=9), 4: {"tao": 0, "alpha": 0, "tao_in_emission": 99}})
    assert factory.select_subnets(current) == [9, 3, 5]
    assert factory.select_subnets(current, factory.FactoryParams(subnets=2)) == [9, 3]


def test_round_has_a_five_rung_ladder_per_family_in_sheet_order():
    sections = history()
    questions = factory.build_round(SCHEDULE, 29, sections)
    ids = [q.id for q in questions]
    assert ids == sorted(ids, key=lambda i: (i.split("-")[1], ids.index(i)))
    assert len(ids) == len(set(ids))
    first = [q for q in questions if q.netuid == 1 and q.metric == "moving_price"]
    assert [q.rung for q in first] == ["m25", "m08", "z00", "p08", "p25"]
    assert [q.threshold for q in first] == sorted(q.threshold for q in first)
    assert first[2].threshold == first[2].base_value
    assert first[0].id == "r00029-sn001-mp24-m25"
    assert first[0].batch == SCHEDULE.batch_id(29, 24 * 3600)
    # one question per (subnet, family, rung)
    families = {(q.netuid, q.family) for q in questions}
    assert len(questions) == 5 * len(families)


def test_ladder_width_follows_the_subnets_own_volatility():
    questions = factory.build_round(SCHEDULE, 29, history())
    by = {(q.netuid, q.metric, q.horizon, q.rung): q for q in questions}
    wide = by[(1, "tao_in_emission", 6 * 3600, "p25")]
    quiet = by[(3, "pool_price", 24 * 3600, "p25")]
    assert quiet.scale_ppm == factory.DEFAULT_FACTORY.min_scale_ppm
    assert wide.scale_ppm > quiet.scale_ppm
    assert wide.threshold == wide.base_value + wide.base_value * 25 * wide.scale_ppm // (10 * 10**6)


def test_a_subnet_without_history_gets_no_questions():
    sections = history()
    sections[-1]["subnets"]["7"] = subnet(emission=10**9)
    questions = factory.build_round(SCHEDULE, 29, sections)
    assert not [q for q in questions if q.netuid == 7]


def test_a_reregistered_netuid_starts_its_history_again():
    sections = history()
    for item in sections[-3:]:
        item["subnets"]["1"] = subnet(emission=10**9, registered_at=999)
    questions = factory.build_round(SCHEDULE, 29, sections)
    assert not [q for q in questions if q.netuid == 1]


def test_reference_is_the_prior_shrunk_toward_the_base_rate():
    family = "moving_price:86400"
    assert factory.reference_bp(family, "z00", None) == factory.RUNG_PRIOR["z00"]
    rates = {f"{family}:z00": (900, 1000)}
    value = factory.reference_bp(family, "z00", rates)
    assert value == (factory.RUNG_PRIOR["z00"] * 100 + 10000 * 900) // 1100
    assert factory.reference_bp(family, "p25", {f"{family}:p25": (0, 10**6)}) == 300
    assert factory.reference_bp(family, "m25", {f"{family}:m25": (10**6, 10**6)}) == 9700
    questions = factory.build_round(SCHEDULE, 29, history(), rates)
    z = [q for q in questions if q.family == family and q.rung == "z00"]
    assert z and all(q.reference_bp == value for q in z)


def test_resolution_and_void():
    question = next(
        q for q in factory.build_round(SCHEDULE, 29, history()) if q.id == "r00029-sn001-px24-z00"
    )
    above = section(33, {1: subnet(price_ppm=60_000)})
    below = section(33, {1: subnet(price_ppm=40_000)})
    assert factory.resolve(question, above) == 1
    assert factory.resolve(question, below) == 0
    assert factory.resolve(question, section(33, {})) is None
    assert factory.resolve(question, section(33, {1: subnet(registered_at=555)})) is None
    assert factory.resolve(question, section(33, {1: {"tao": 0, "alpha": 0, "registered_at": 100}})) is None
    exact = section(33, {1: {"tao": question.threshold, "alpha": RAO, "registered_at": 100}})
    assert factory.resolve(question, exact) == 1  # at or above


def test_question_round_trips_through_json_and_has_a_title():
    question = factory.build_round(SCHEDULE, 29, history())[0]
    assert factory.Question.from_json(question.to_json()) == question
    assert f"subnet {question.netuid}" in factory.title(question)


def test_family_horizon_must_be_in_the_schedule():
    params = factory.FactoryParams(families=(("pool_price", 12 * 3600),))
    with pytest.raises(ValueError):
        factory.build_round(SCHEDULE, 29, history(), None, params)
    with pytest.raises(ValueError):
        factory.build_round(SCHEDULE, 29, [])
