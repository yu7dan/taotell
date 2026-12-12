from __future__ import annotations

import copy
from datetime import timedelta
from pathlib import Path

import pytest

from taotell.mechanism.canonical import parse_utc
from taotell.mechanism.questions_v2 import (
    FORMULAS,
    QuestionSchemaError,
    check_against_baseline,
    check_question,
    load_question_files,
    settle,
    validate_question,
)
from taotell.mechanism.store import read_json, unseal

REPO_ROOT = Path(__file__).resolve().parents[2]
QUESTIONS_DIR = REPO_ROOT / "data" / "questions"
BASELINE_PATH = REPO_ROOT / "data" / "baselines" / "mainnet" / "9659014.json"

QUESTIONS = load_question_files(QUESTIONS_DIR)
BASELINE = unseal(read_json(BASELINE_PATH))

EXPECTED_CHAIN_OUTCOMES = {
    "sn42-uids-450-20261224": 0,  # 414 < 450
    "sn58-uids-600-20261224": 0,  # 546 < 600
    "sn129-uids-250-20261224": 0,  # 209 < 250
    "sn34-top1-emission-5000-20261224": 1,  # 4571 bp <= 5000
    "sn11-top1-emission-4500-20261224": 0,  # 4296 bp < 4500
    "sn18-top1-emission-4000-20261224": 1,  # 3375 bp <= 4000
    "sn64-validators-21-20261224": 0,  # 20 permits
    "sn22-emission-295-20261224": 0,  # 294.529544828 TAO
    "sn42-uids-700-20261231": 0,  # 414 < 700, cap 2500
    "sn58-uids-800-20261231": 0,  # 546 < 800, cap 1024
    "sn64-validators-25-20261231": 0,  # 20 permits
    "sn11-validators-10-20261231": 0,  # 8 permits
    "sn18-emission-1500tao-20261231": 0,  # 1476.008 TAO < 1500
    "sn34-emission-295p5tao-20261231": 0,  # 295.2016 TAO < 295.5
    "sn42-top1-emission-2500-20261231": 0,  # 2313 bp < 2500
    "sn18-top1-incentive-5500-20261231": 1,  # 5895 bp >= 5500
}


def by_id(question_id: str) -> dict:
    for question in QUESTIONS:
        if question["id"] == question_id:
            return question
    raise KeyError(question_id)


def test_thirty_questions_load_and_validate():
    expected_ids = {
        "sn42-uids-450-20261224",
        "sn58-uids-600-20261224",
        "sn129-uids-250-20261224",
        "sn34-top1-emission-5000-20261224",
        "sn11-top1-emission-4500-20261224",
        "sn18-top1-emission-4000-20261224",
        "sn64-validators-21-20261224",
        "sn22-emission-295-20261224",
        "taousdt-close-150-20261225",
        "btcusdt-close-45000-20261225",
        "sn42-uids-700-20261231",
        "sn58-uids-800-20261231",
        "sn64-validators-25-20261231",
        "sn11-validators-10-20261231",
        "sn18-emission-1500tao-20261231",
        "sn34-emission-295p5tao-20261231",
        "sn42-top1-emission-2500-20261231",
        "sn18-top1-incentive-5500-20261231",
        "taousdt-close-160-20270101",
        "btcusdt-close-48000-20270101",
        "sn674-uids-8-20261209",
        "sn674-emission-300-20261209",
        "sn674-validators-2-20261210",
        "sn674-top1-emission-4500-20261210",
        "sn674-top1-emission-8700-20261214",
        "sn674-uids-8-20261214",
        "sn674-validators-7-20261215",
        "sn674-emission-295p2-20261215",
        "sn674-top1-emission-8900-20261216",
        "sn674-uids-7-20261216",
    }
    assert {question["id"] for question in QUESTIONS} == expected_ids
    for path in sorted(QUESTIONS_DIR.glob("*.json")):
        raw = __import__("json").loads(path.read_text(encoding="utf-8"))
        if "sha256" in raw:  # sealed operator question from a signed demo run
            continue
        assert path.stem in expected_ids, path.name
    assert all(question["schema"] == 2 for question in QUESTIONS)
    assert all(question["status"] == "draft" for question in QUESTIONS)
    # The official registry is 30 files: twenty tournament questions in two
    # waves plus a ten-question daily series (9-10 Dec, then 14-16 Dec after the
    # round resumed); live/demo runs live in data/demo.
    assert len(list(QUESTIONS_DIR.glob("*.json"))) == 30
    daily = [question for question in QUESTIONS if question.get("series") == "daily"]
    tournament = [question for question in QUESTIONS if question.get("series") != "daily"]
    assert len(daily) == 10 and len(tournament) == 20
    # Omitting the field means tournament: the twenty files written before it
    # existed are untouched and still load as tournament questions.
    for path in sorted(QUESTIONS_DIR.glob("*.json")):
        raw = __import__("json").loads(path.read_text(encoding="utf-8"))
        if "sha256" in raw or raw.get("series") == "daily":
            continue
        assert "series" not in raw, path.name


def test_series_accepts_only_tournament_and_daily():
    base = copy.deepcopy(by_id("sn42-uids-450-20261224"))
    base.pop("series", None)
    assert check_question(base) == []
    assert check_question({**base, "series": "tournament"}) == []
    assert check_question({**base, "series": "daily"}) == []
    errors = check_question({**base, "series": "weekly"})
    assert any(error.startswith("question.series") for error in errors), errors


def test_no_floats_in_questions_or_baseline():
    def walk(value):
        if isinstance(value, float):
            raise TypeError(f"float in artifact: {value!r}")
        if isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    for question in QUESTIONS:
        walk(question)
    walk(BASELINE)


def test_time_order_and_unobservability():
    for question in QUESTIONS:
        opens = parse_utc(question["opens_at"])
        closes = parse_utc(question["closes_at"])
        reveal_ends = parse_utc(question["reveal_ends_at"])
        resolves = parse_utc(question["resolves_at"])
        assert opens < closes < reveal_ends < resolves, question["id"]
        anchor = question["resolution_anchor"]
        if question["resolution_source"]["kind"] == "chain":
            assert anchor["kind"] == "block_time"
            assert parse_utc(anchor["at"]) == resolves
            # The outcome exists at the first block at/after resolves_at, so it
            # cannot be observed before reveal_ends_at.
            assert resolves > reveal_ends
        else:
            candle_open = parse_utc(anchor["candle_open"])
            assert candle_open >= reveal_ends, question["id"]
            assert resolves >= candle_open + timedelta(days=1), question["id"]


def test_q2_threshold_fits_the_uid_cap():
    question = by_id("sn58-uids-600-20261224")
    subnet = BASELINE["netuids"]["58"]
    assert question["resolution_rule"]["threshold"] == 600
    assert question["resolution_rule"]["threshold"] <= subnet["max_uids"]
    assert subnet["registered_uids"] == 546
    assert subnet["max_uids"] == 1024
    assert question["resolution_source"]["netuid"] == 58


def test_wave2_growth_question_has_headroom_below_the_uid_cap():
    question = by_id("sn42-uids-700-20261231")
    subnet = BASELINE["netuids"]["42"]
    threshold = question["resolution_rule"]["threshold"]
    assert subnet["registered_uids"] == 414
    assert subnet["max_uids"] == 2500
    assert subnet["registered_uids"] < threshold < subnet["max_uids"]


def test_q7_is_a_validator_permit_true_count():
    question = by_id("sn64-validators-21-20261224")
    assert question["resolution_source"]["item"] == "ValidatorPermit"
    assert question["resolution_rule"]["kind"] == "formula"
    assert question["resolution_rule"]["name"] == "validator_permit_true_count"
    assert question["resolution_rule"]["unit"] == "uids"
    baseline = BASELINE["netuids"]["64"]
    assert baseline["validators"] == 20  # count of ValidatorPermit == true
    assert baseline["uid_counts"]["permits"] == baseline["registered_uids"]


def test_chain_questions_settle_from_the_pinned_block():
    for question_id, expected in EXPECTED_CHAIN_OUTCOMES.items():
        result = settle(by_id(question_id), BASELINE)
        assert result["void"] is False, question_id
        assert result["outcome"] == expected, question_id
        assert isinstance(result["observed_value"], int)


def test_chain_settlement_uses_the_documented_units():
    assert settle(by_id("sn42-uids-450-20261224"), BASELINE)["observed_value"] == 414
    assert settle(by_id("sn34-top1-emission-5000-20261224"), BASELINE)["observed_value"] == 4571
    assert (
        settle(by_id("sn22-emission-295-20261224"), BASELINE)["observed_value"] == 294_529_544_828
    )
    assert settle(by_id("sn64-validators-21-20261224"), BASELINE)["observed_value"] == 20


def test_price_questions_void_until_their_candle_exists():
    for question_id in (
        "taousdt-close-150-20261225",
        "btcusdt-close-45000-20261225",
        "taousdt-close-160-20270101",
        "btcusdt-close-48000-20270101",
    ):
        result = settle(by_id(question_id), BASELINE)
        assert result["void"] is True
        assert result["void_reason"] == "exchange_candle_missing"
        assert result["outcome"] is None


def test_price_comparison_on_a_matching_closed_candle():
    question = by_id("taousdt-close-150-20261225")
    candle_open = question["resolution_anchor"]["candle_open"]
    threshold = question["resolution_rule"]["threshold"]
    state = {
        "prices": {
            "TAO_USDT": {
                "candle_open": candle_open,
                "window_closed": True,
                "close_e8": threshold,
            }
        }
    }
    assert settle(question, state)["outcome"] == 1  # equality counts as YES
    state["prices"]["TAO_USDT"]["close_e8"] = threshold - 1
    assert settle(question, state)["outcome"] == 0
    state["prices"]["TAO_USDT"]["window_closed"] = False
    result = settle(question, state)
    assert result["void"] is True and result["void_reason"] == "exchange_candle_not_closed"


def test_void_paths_from_a_mutated_real_baseline():
    missing = copy.deepcopy(BASELINE)
    missing["netuids"].pop("42")
    result = settle(by_id("sn42-uids-450-20261224"), missing)
    assert result["void"] is True and result["void_reason"] == "netuid_missing"

    deregistered = copy.deepcopy(BASELINE)
    deregistered["netuids"]["42"]["exists"] = False
    assert settle(by_id("sn42-uids-450-20261224"), deregistered)["void_reason"] == "netuid_missing"

    missing_field = copy.deepcopy(BASELINE)
    missing_field["netuids"]["42"]["registered_uids"] = None
    assert (
        settle(by_id("sn42-uids-450-20261224"), missing_field)["void_reason"] == "storage_item_missing"
    )

    no_incentive = copy.deepcopy(BASELINE)
    no_incentive["netuids"]["34"]["emission_sum_rao"] = 0
    no_incentive["netuids"]["34"]["emission_top1_share_bp"] = None
    assert (
        settle(by_id("sn34-top1-emission-5000-20261224"), no_incentive)["void_reason"]
        == "undefined_share"
    )


def test_baseline_cross_check_catches_an_impossible_threshold():
    question = copy.deepcopy(by_id("sn58-uids-600-20261224"))
    question["resolution_rule"]["threshold"] = 2000
    assert check_question(question) == []  # schema alone cannot know the cap
    problems = check_against_baseline(question, BASELINE)
    assert problems and "MaxAllowedUids 1024" in problems[0]


@pytest.mark.parametrize(
    "mutate,message",
    [
        (lambda q: q["resolution_rule"].__setitem__("threshold", 450.0), "no floats"),
        (lambda q: q["resolution_rule"].__setitem__("op", "=="), "== is not allowed"),
        (
            lambda q: q["resolution_anchor"].__setitem__("selection", "latest"),
            "first_block_at_or_after",
        ),
        (lambda q: q.__setitem__("closes_at", q["resolves_at"]), "opens_at < closes_at"),
        (
            lambda q: q["resolution_source"].__setitem__("item", "registers"),
            "unknown 'registers'",
        ),
    ],
)
def test_schema_rejects_bad_questions(mutate, message):
    question = copy.deepcopy(by_id("sn42-uids-450-20261224"))
    mutate(question)
    errors = check_question(question)
    assert any(message in error for error in errors), errors
    with pytest.raises(QuestionSchemaError):
        validate_question(question)


def test_schema_rejects_a_chain_threshold_on_a_derived_unit():
    question = copy.deepcopy(by_id("sn34-top1-emission-5000-20261224"))
    question["resolution_rule"] = {
        "kind": "threshold",
        "unit": "bp",
        "op": ">=",
        "threshold": 8000,
    }
    errors = check_question(question)
    assert any("named formula" in error for error in errors), errors


def test_schema_rejects_a_price_candle_before_reveal_ends():
    question = copy.deepcopy(by_id("taousdt-close-150-20261225"))
    question["resolution_source"]["candle_open"] = "2026-12-23T00:00:00Z"
    question["resolution_anchor"]["candle_open"] = "2026-12-23T00:00:00Z"
    errors = check_question(question)
    assert any("partially observable" in error for error in errors), errors


def test_every_registry_question_declares_a_record_domain():
    """``chain_id`` is a frozen field: chain questions inherit the source chain,
    the four venue questions declare the registry's network explicitly."""
    price_ids = {
        question["id"] for question in QUESTIONS if question["resolution_source"]["kind"] == "exchange"
    }
    assert len(price_ids) == 4
    for question in QUESTIONS:
        assert check_question(question) == []
        if question["id"] in price_ids:
            assert question["chain_id"] == "mainnet"
            assert "chain_id" not in question["resolution_source"]
        else:
            assert question.get("chain_id") in (None, question["resolution_source"]["chain_id"])


def test_schema_rejects_an_exchange_question_without_a_chain_id():
    """A venue question must declare its record domain (contract v2 §1)."""
    price = copy.deepcopy(by_id("taousdt-close-150-20261225"))
    price.pop("chain_id")
    errors = check_question(price)
    assert any("exchange questions must declare" in error for error in errors), errors
    with pytest.raises(QuestionSchemaError):
        validate_question(price)


def test_schema_rejects_an_unknown_or_mismatched_chain_id():
    price = copy.deepcopy(by_id("taousdt-close-150-20261225"))
    price["chain_id"] = "gateio"
    errors = check_question(price)
    assert any("question.chain_id: unknown" in error for error in errors), errors

    chain = copy.deepcopy(by_id("sn42-uids-450-20261224"))
    chain["chain_id"] = "test"
    errors = check_question(chain)
    assert any("must equal resolution_source.chain_id" in error for error in errors), errors


def test_formula_registry_matches_the_question_files():
    used = {question["resolution_rule"]["name"] for question in QUESTIONS if question["resolution_rule"]["kind"] == "formula"}
    assert used == {
        "emission_top1_share_bp",
        "incentive_top1_share_bp",
        "validator_permit_true_count",
        "emission_sum_rao",
    }
    assert used <= set(FORMULAS)
