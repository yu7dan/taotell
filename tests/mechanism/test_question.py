from __future__ import annotations

import pytest

from taotell.mechanism.question import (
    ChainFieldRule,
    FrozenQuestionError,
    InvalidTransition,
    PriceCloseRule,
    Question,
    QuestionError,
    create,
    parse_rule,
    persist,
)

from helpers import OPEN_NOW, chain_question, new_store, price_question


def test_chain_question_round_trips():
    question = Question.from_dict(chain_question())
    payload = question.to_dict()
    assert payload["resolution_rule"] == {
        "kind": "chain_field",
        "netuid": 64,
        "field": "registered_miners",
        "op": ">=",
        "threshold": 250,
    }
    assert isinstance(payload["resolution_rule"]["threshold"], int)
    assert Question.from_dict(payload).to_dict() == payload


def test_price_question_rule_round_trips():
    question = Question.from_dict(price_question())
    rule = question.resolution_rule
    assert isinstance(rule, PriceCloseRule)
    assert question.to_dict()["resolution_rule"]["date"] == "2026-12-04"


def test_id_must_end_with_resolve_date():
    for bad in ("no-date", "Topic-Slug-20261205", "x-2026120", "x--y-20261205"):
        with pytest.raises(QuestionError):
            Question.from_dict(chain_question(id=bad))


def test_time_order_is_enforced():
    with pytest.raises(QuestionError):
        Question.from_dict(chain_question(closes_at="2026-12-05T20:00:00Z"))
    with pytest.raises(QuestionError):
        Question.from_dict(chain_question(resolves_at="2026-12-05T22:00:00Z"))


def test_rule_validation_rejects_unknown_field_and_op():
    bad_field = chain_question()
    bad_field["resolution_rule"]["field"] = "total_issuance"
    with pytest.raises(QuestionError):
        Question.from_dict(bad_field)

    bad_op = chain_question()
    bad_op["resolution_rule"]["op"] = "~="
    with pytest.raises(QuestionError):
        Question.from_dict(bad_op)

    float_threshold = chain_question()
    float_threshold["resolution_rule"]["threshold"] = 250.5
    with pytest.raises(QuestionError):
        Question.from_dict(float_threshold)


@pytest.mark.parametrize(
    "field,threshold",
    [
        ("registered_miners", -1),
        ("validators", -5),
        ("emission_total", 0),
        ("top1_of_earning", 1.5),
        ("top1_of_earning", -0.1),
    ],
)
def test_chain_thresholds_are_sane(field, threshold):
    raw = chain_question()
    raw["resolution_rule"] = {
        "kind": "chain_field",
        "netuid": 64,
        "field": field,
        "op": ">=",
        "threshold": threshold,
    }
    with pytest.raises(QuestionError):
        Question.from_dict(raw)


def test_price_threshold_must_be_positive():
    raw = price_question()
    raw["resolution_rule"]["threshold"] = 0
    with pytest.raises(QuestionError):
        Question.from_dict(raw)


def test_price_rule_requires_previous_day_and_gateio():
    wrong_exchange = price_question()
    wrong_exchange["resolution_rule"]["exchange"] = "binance"
    with pytest.raises(QuestionError):
        Question.from_dict(wrong_exchange)

    wrong_date = price_question()
    wrong_date["resolution_rule"]["date"] = "2026-12-03"
    with pytest.raises(QuestionError):
        Question.from_dict(wrong_date)

    wrong_category = price_question(category="subnet-growth")
    with pytest.raises(QuestionError):
        Question.from_dict(wrong_category)


def test_unknown_rule_kind_is_rejected():
    with pytest.raises(QuestionError):
        parse_rule({"kind": "manual", "note": "trust me"})


def test_status_transitions_follow_the_state_machine():
    question = Question.from_dict(chain_question(status="open"))
    question.transition("locked", OPEN_NOW)
    question.transition("resolving", OPEN_NOW)
    question.transition("resolved", OPEN_NOW)
    question.transition("archived", OPEN_NOW)
    with pytest.raises(InvalidTransition):
        question.transition("open", OPEN_NOW)


def test_frozen_fields_cannot_change_after_open(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    assert question.status == "open"  # created after opens_at

    tampered = Question.from_dict({**question.to_dict(), "title": "a different question"})
    with pytest.raises(FrozenQuestionError):
        persist(store, tampered)

    renewed = Question.from_dict(question.to_dict())
    renewed.transition("locked", OPEN_NOW)
    persist(store, renewed)  # status change is allowed
    assert store.load_question(question.id)["status"] == "locked"


def test_create_refuses_question_that_already_closed(tmp_path):
    store = new_store(tmp_path)
    with pytest.raises(QuestionError):
        create(store, chain_question(), now="2026-12-05T22:40:01Z")


def test_chain_field_rule_is_typed():
    rule = parse_rule(
        {"kind": "chain_field", "netuid": 22, "field": "emission_total", "op": "<=", "threshold": 295.0}
    )
    assert isinstance(rule, ChainFieldRule)
    assert rule.to_dict()["threshold"] == 295.0
