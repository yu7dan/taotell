from __future__ import annotations

import copy

import pytest

from taotell.mechanism.canonical import sha256_json
from taotell.mechanism.question import create, parse_rule
from taotell.mechanism.resolution import (
    ResolutionError,
    ResolutionTooEarly,
    SnapshotTooEarly,
    evaluate,
    resolve,
)
from taotell.mechanism.store import AlreadyExists, IntegrityError, read_json

from helpers import (
    OPEN_NOW,
    RESOLVE_NOW,
    SNAPSHOT_PATH,
    chain_question,
    new_store,
    price_question,
    real_snapshot,
)

SNAPSHOT, SNAPSHOT_SHA = real_snapshot()


def chain_rule(op: str, threshold: float, field: str = "registered_miners", netuid: int = 64):
    return parse_rule(
        {"kind": "chain_field", "netuid": netuid, "field": field, "op": op, "threshold": threshold}
    )


def test_observed_values_in_the_real_snapshot_are_sane():
    assert SNAPSHOT["date"] == "2026-12-05"
    assert SNAPSHOT["captured_at"] == "2026-12-05T22:48:07Z"
    subnet = SNAPSHOT["subnets"]["64"]
    assert subnet["registered_miners"] == 256
    assert subnet["validators"] == 20
    assert 0 < subnet["top1_of_earning"] <= 1
    assert 0 < subnet["emission_total"] < 1_000_000


@pytest.mark.parametrize(
    "op,threshold,expected",
    [
        (">=", 256, 1),  # equality counts as YES
        (">", 256, 0),
        ("<", 300, 1),
        ("<=", 255, 0),
        ("==", 256, 1),
    ],
)
def test_chain_comparisons_use_the_documented_ops(op, threshold, expected):
    observed, outcome, void, note = evaluate(chain_rule(op, threshold), SNAPSHOT)
    assert observed == 256
    assert void is False and note is None
    assert outcome == expected


def test_void_when_netuid_is_absent_from_snapshot():
    observed, outcome, void, note = evaluate(chain_rule(">=", 1, netuid=999), SNAPSHOT)
    assert void is True and outcome is None and observed is None
    assert "missing from snapshot" in note


def test_void_when_subnet_is_not_registered():
    payload = copy.deepcopy(SNAPSHOT)
    payload["subnets"]["64"]["exists"] = False
    payload["subnets"]["64"]["registered_miners"] = None
    observed, outcome, void, note = evaluate(chain_rule(">=", 1), payload)
    assert void is True and outcome is None
    assert "not registered" in note


def test_void_when_the_field_is_missing():
    payload = copy.deepcopy(SNAPSHOT)
    payload["subnets"]["64"]["validators"] = None
    observed, outcome, void, note = evaluate(chain_rule(">=", 20, field="validators"), payload)
    assert void is True and outcome is None
    assert "field validators is missing" in note


def test_void_when_snapshot_recorded_a_field_error():
    payload = copy.deepcopy(SNAPSHOT)
    payload["subnets"]["64"]["error"] = "Emission length 255 != SubnetworkN 256"
    observed, outcome, void, note = evaluate(chain_rule(">=", 1), payload)
    assert void is True
    assert "field error" in note


def test_price_rule_uses_the_recorded_gateio_close():
    rule = price_question()["resolution_rule"]
    parsed = parse_rule(rule)
    observed, outcome, void, _ = evaluate(parsed, SNAPSHOT)
    assert observed == 143.4
    assert void is False
    assert outcome == 0  # 143.4 < 150.0

    equality = parse_rule({**rule, "op": "==", "threshold": 143.4})
    assert evaluate(equality, SNAPSHOT)[1] == 1
    below = parse_rule({**rule, "op": "<", "threshold": 143.4})
    assert evaluate(below, SNAPSHOT)[1] == 0


def test_price_candle_must_be_closed_and_from_the_right_date():
    rule = parse_rule(price_question()["resolution_rule"])
    open_candle = copy.deepcopy(SNAPSHOT)
    open_candle["prices"]["TAO_USDT"]["window_closed"] = False
    _, outcome, void, note = evaluate(rule, open_candle)
    assert void is True and "still open" in note

    wrong_date = copy.deepcopy(SNAPSHOT)
    wrong_date["prices"]["TAO_USDT"]["date"] = "2026-12-03"
    _, outcome, void, note = evaluate(rule, wrong_date)
    assert void is True and "rule needs 2026-12-04" in note


def test_resolve_writes_the_contract_resolution(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    resolution = resolve(store, question, SNAPSHOT_PATH, now=RESOLVE_NOW)
    assert resolution["outcome"] == 1  # 256 >= 250
    assert resolution["observed"] == 256
    assert resolution["void"] is False and resolution["note"] is None
    assert resolution["source"]["sha256"] == SNAPSHOT_SHA
    assert resolution["source"]["captured_at"] == SNAPSHOT["captured_at"]
    assert resolution["supersedes"] is None
    assert store.load_question(question.id)["status"] == "resolved"

    sealed = read_json(store.resolution_path(question.id))
    payload = {key: value for key, value in sealed.items() if key != "sha256"}
    assert sealed["sha256"] == sha256_json(payload)
    assert set(payload) == {
        "question_id",
        "resolved_at",
        "source",
        "observed",
        "outcome",
        "void",
        "note",
        "supersedes",
    }


def test_resolve_voids_a_missing_netuid(tmp_path):
    store = new_store(tmp_path)
    raw = chain_question()
    raw["resolution_rule"]["netuid"] = 999
    question = create(store, raw, now=OPEN_NOW)
    resolution = resolve(store, question, SNAPSHOT_PATH, now=RESOLVE_NOW)
    assert resolution["void"] is True
    assert resolution["outcome"] is None
    assert "missing from snapshot" in resolution["note"]
    assert store.load_question(question.id)["status"] == "void"


def test_resolve_refuses_before_resolves_at(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    with pytest.raises(ResolutionTooEarly):
        resolve(store, question, SNAPSHOT_PATH, now="2026-12-05T22:47:59Z")


def test_snapshot_captured_before_resolves_at_is_rejected(tmp_path):
    store = new_store(tmp_path)
    raw = chain_question(resolves_at="2026-12-05T23:00:00Z", closes_at="2026-12-05T22:40:00Z")
    question = create(store, raw, now=OPEN_NOW)
    with pytest.raises(SnapshotTooEarly):
        resolve(store, question, SNAPSHOT_PATH, now="2026-12-05T23:01:00Z")


def test_snapshot_more_than_two_hours_late_is_void(tmp_path):
    store = new_store(tmp_path)
    raw = chain_question(
        opens_at="2026-12-05T20:00:00Z",
        closes_at="2026-12-05T20:30:00Z",
        resolves_at="2026-12-05T20:40:00Z",
    )
    question = create(store, raw, now="2026-12-05T20:10:00Z")
    resolution = resolve(store, question, SNAPSHOT_PATH, now="2026-12-05T22:49:00Z")
    assert resolution["void"] is True and resolution["outcome"] is None
    assert "more than 2h" in resolution["note"]


def test_tampered_snapshot_is_rejected(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    raw = read_json(SNAPSHOT_PATH)
    raw["subnets"]["64"]["registered_miners"] = 999
    tampered = tmp_path / "tampered.json"
    tampered.write_text(__import__("json").dumps(raw), encoding="utf-8")
    with pytest.raises(IntegrityError):
        resolve(store, question, tampered, now=RESOLVE_NOW)


def test_second_resolution_requires_supersede(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    first = resolve(store, question, SNAPSHOT_PATH, now=RESOLVE_NOW)
    with pytest.raises(AlreadyExists):
        resolve(store, question, SNAPSHOT_PATH, now="2026-12-05T22:50:00Z")

    corrected = resolve(
        store, question, SNAPSHOT_PATH, now="2026-12-05T22:51:00Z", supersede=True
    )
    assert corrected["supersedes"] == first["sha256"]
    history = store.resolution_history_path(question.id, first["sha256"])
    assert history.exists()


def test_resolution_refuses_a_late_snapshot_for_a_resolved_question(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    resolve(store, question, SNAPSHOT_PATH, now=RESOLVE_NOW)
    question.status = "archived"
    with pytest.raises(ResolutionError):
        resolve(store, question, SNAPSHOT_PATH, now="2026-12-05T22:52:00Z", supersede=True)
