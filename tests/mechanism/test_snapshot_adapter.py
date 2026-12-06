from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from taotell.mechanism.questions_v2 import (
    observed_from_snapshot,
    settle,
    settle_from_snapshot,
    state_from_snapshot,
    validate_question,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
NETUID = 18
REGISTERED = 257
MAX_UIDS = 257
PERMITS = 9
EMISSION_SUM = 1_476_008_230_302
EMISSION_TOP1 = 498_107_054_237
EMISSION_SHARE_BP = 3375
INCENTIVE_SUM = 65_515
INCENTIVE_TOP1 = 38_624
INCENTIVE_SHARE_BP = 5895


def _vector(total: int, top: int, length: int) -> list[int]:
    rest = total - top
    each, remainder = divmod(rest, length - 1)
    values = [top] + [each] * (length - 1)
    values[1] += remainder
    assert max(values) == top
    return values


EMISSION = _vector(EMISSION_SUM, EMISSION_TOP1, REGISTERED)
INCENTIVE = _vector(INCENTIVE_SUM, INCENTIVE_TOP1, REGISTERED)
PERMIT_VECTOR = [index < PERMITS for index in range(REGISTERED)]


def _document(*, include_queries: bool = True, include_incentive: bool = True) -> dict[str, Any]:
    queries: dict[str, Any] = {
        "SubnetworkN": [NETUID, REGISTERED],
        "MaxAllowedUids": [NETUID, MAX_UIDS],
    }
    if include_queries:
        queries["ValidatorPermit"] = [NETUID, PERMIT_VECTOR]
        queries["Emission"] = [NETUID, EMISSION]
    if include_incentive:
        queries["Incentive"] = [NETUID, INCENTIVE]
    return {
        "schema": 2,
        "chain_id": "mainnet",
        "anchor": {
            "block_number": 9659014,
            "block_hash": "0x" + "1" * 64,
            "timestamp": "2026-12-05T23:17:45Z",
        },
        "captured_at": "2026-12-05T23:17:45Z",
        "queries": queries,
        "metagraph": [
            {
                "uid": index,
                "validator_permit": PERMIT_VECTOR[index],
                "emission_rao": EMISSION[index],
            }
            for index in range(REGISTERED)
        ],
    }


def _question(qid: str, item: str, rule: dict[str, Any], *, netuid: int = NETUID) -> dict[str, Any]:
    share = rule.get("name") in ("emission_top1_share_bp", "incentive_top1_share_bp")
    void = [
        {"kind": "netuid_missing", "netuid": netuid, "at": "anchor"},
        {"kind": "storage_item_missing", "item": item, "netuid": netuid, "at": "anchor"},
    ]
    if share:
        void.append({"kind": "undefined_share", "item": item, "netuid": netuid, "at": "anchor"})
    return validate_question(
        {
            "id": qid,
            "schema": 2,
            "title": f"snapshot adapter test {qid}",
            "category": "subnet-growth",
            "opens_at": "2026-12-24T00:00:00Z",
            "closes_at": "2026-12-30T12:00:00Z",
            "reveal_ends_at": "2026-12-30T18:00:00Z",
            "resolves_at": "2026-12-31T00:00:00Z",
            "resolution_source": {
                "kind": "chain",
                "chain_id": "mainnet",
                "pallet": "SubtensorModule",
                "item": item,
                "netuid": netuid,
            },
            "resolution_anchor": {
                "kind": "block_time",
                "chain_id": "mainnet",
                "at": "2026-12-31T00:00:00Z",
                "selection": "first_block_at_or_after",
            },
            "resolution_rule": rule,
            "void_conditions": void,
            "status": "draft",
        }
    )


def _baseline_state() -> dict[str, Any]:
    return {
        "netuids": {
            str(NETUID): {
                "netuid": NETUID,
                "exists": True,
                "errors": [],
                "registered_uids": REGISTERED,
                "max_uids": MAX_UIDS,
                "validator_permits": PERMIT_VECTOR,
                "validators": PERMITS,
                "emission_sum_rao": EMISSION_SUM,
                "emission_top1_rao": EMISSION_TOP1,
                "emission_top1_uid": 0,
                "emission_top1_share_bp": EMISSION_SHARE_BP,
                #_incentive
                "incentive_sum": INCENTIVE_SUM,
                "incentive_top1_rao": INCENTIVE_TOP1,
                "incentive_top1_uid": 0,
                "incentive_top1_share_bp": INCENTIVE_SHARE_BP,
            }
        },
        "prices": {},
    }


def _four_questions() -> list[dict[str, Any]]:
    return [
        _question("sn18-adapter-growth-20261231", "SubnetworkN", {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 250}),
        _question(
            "sn18-adapter-permits-20261231",
            "ValidatorPermit",
            {"kind": "formula", "name": "validator_permit_true_count", "args": {}, "unit": "uids", "op": ">=", "threshold": 10},
        ),
        _question(
            "sn18-adapter-emission-20261231",
            "Emission",
            {"kind": "formula", "name": "emission_sum_rao", "args": {}, "unit": "rao", "op": ">=", "threshold": 1_500_000_000_000},
        ),
        _question(
            "sn18-adapter-top1-20261231",
            "Emission",
            {"kind": "formula", "name": "emission_top1_share_bp", "args": {}, "unit": "bp", "op": ">=", "threshold": 3400},
        ),
        _question(
            "sn18-adapter-incentive-20261231",
            "Incentive",
            {"kind": "formula", "name": "incentive_top1_share_bp", "args": {}, "unit": "bp", "op": ">=", "threshold": 5500},
        ),
    ]


def test_state_from_snapshot_has_fixed_point_fields():
    state = state_from_snapshot(_document())
    subnet = state["netuids"][str(NETUID)]
    assert subnet["exists"] is True
    assert subnet["registered_uids"] == REGISTERED
    assert subnet["max_uids"] == MAX_UIDS
    assert subnet["validators"] == PERMITS
    assert len(subnet["validator_permits"]) == REGISTERED
    assert subnet["emission_sum_rao"] == EMISSION_SUM
    assert subnet["emission_top1_rao"] == EMISSION_TOP1
    assert subnet["emission_top1_share_bp"] == EMISSION_SHARE_BP
    assert subnet["incentive_sum"] == INCENTIVE_SUM
    assert subnet["incentive_top1_rao"] == INCENTIVE_TOP1
    assert subnet["incentive_top1_share_bp"] == INCENTIVE_SHARE_BP


def test_four_question_families_settle_from_snapshot_and_match_baseline_state():
    document = _document()
    baseline = _baseline_state()
    expected = [1, 0, 0, 0, 1]
    for question, outcome in zip(_four_questions(), expected, strict=True):
        from_snapshot = settle_from_snapshot(question, document)
        from_baseline = settle(question, baseline)
        assert from_snapshot == from_baseline
        assert from_snapshot["outcome"] == outcome, question["id"]
        assert from_snapshot["void"] is False
        value, void_reason = observed_from_snapshot(question, document)
        assert void_reason is None
        assert value == from_snapshot["observed_value"]


def test_validator_and_emission_can_come_from_metagraph_rows():
    document = _document(include_queries=False)
    subnet = state_from_snapshot(document)["netuids"][str(NETUID)]
    assert subnet["validators"] == PERMITS
    assert subnet["emission_sum_rao"] == EMISSION_SUM
    assert subnet["emission_top1_share_bp"] == EMISSION_SHARE_BP


def test_missing_incentive_query_is_storage_item_missing():
    question = _four_questions()[-1]
    result = settle_from_snapshot(question, _document(include_incentive=False))
    assert result["void"] is True
    assert result["void_reason"] == "storage_item_missing"


def test_missing_netuid_is_netuid_missing():
    document = {"schema": 2, "chain_id": "mainnet", "queries": {}, "metagraph": []}
    result = settle_from_snapshot(_four_questions()[0], document)
    assert result["void"] is True
    assert result["void_reason"] == "netuid_missing"


def test_zero_denominator_is_undefined_share():
    document = _document()
    document["queries"]["Emission"] = [NETUID, [0] * REGISTERED]
    result = settle_from_snapshot(_four_questions()[3], document)
    assert result["void"] is True
    assert result["void_reason"] == "undefined_share"

    document = _document()
    document["queries"]["Incentive"] = [NETUID, [0] * REGISTERED]
    result = settle_from_snapshot(_four_questions()[4], document)
    assert result["void"] is True
    assert result["void_reason"] == "undefined_share"


def test_length_mismatch_vectors_are_void_not_settled():
    cases = [
        ("ValidatorPermit", [True, False], _four_questions()[1]),
        ("Emission", [10, 20], _four_questions()[2]),
        ("Incentive", [10, 20], _four_questions()[4]),
    ]
    for item, vector, question in cases:
        document = _document()
        document["queries"][item] = [NETUID, vector]
        result = settle_from_snapshot(question, document)
        assert result["void"] is True, item
        assert result["void_reason"] == "storage_item_missing", item
        assert result["observed_value"] is None, item


def test_real_core_snapshot_has_expected_values_and_missing_incentive():
    path = REPO_ROOT / "docs" / "evidence" / "g1" / "data" / "snapshots" / "test" / "8599429.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    subnet = state_from_snapshot(document)["netuids"]["674"]
    assert subnet["registered_uids"] == 4
    assert subnet["validators"] == 1
    assert subnet["emission_sum_rao"] == 295_201_647_218
    assert subnet["emission_top1_share_bp"] == 5000
    assert subnet["incentive_sum"] is None
    assert "Incentive_missing" in subnet["errors"]

    question = _question(
        "sn674-adapter-incentive-20261231",
        "Incentive",
        {"kind": "formula", "name": "incentive_top1_share_bp", "args": {}, "unit": "bp", "op": ">=", "threshold": 5000},
        netuid=674,
    )
    result = settle_from_snapshot(question, document)
    assert result["void"] is True
    assert result["void_reason"] == "storage_item_missing"


def test_prices_are_preserved_for_exchange_questions():
    question = json.loads(
        (REPO_ROOT / "data" / "questions" / "taousdt-close-160-20270101.json").read_text(encoding="utf-8")
    )
    document = {
        "schema": 2,
        "chain_id": "mainnet",
        "queries": {},
        "metagraph": [],
        "prices": {
            "TAO_USDT": {
                "exchange": "gateio",
                "candle_open": question["resolution_source"]["candle_open"],
                "close_raw": "160.0",
                "window_closed": True,
            }
        },
    }
    result = settle_from_snapshot(question, document)
    assert result["void"] is False
    assert result["observed_value"] == 16_000_000_000
    assert result["outcome"] == 1
