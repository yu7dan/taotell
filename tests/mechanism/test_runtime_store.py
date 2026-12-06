from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

from helpers import OPERATOR

from taotell.mechanism.records import record_question, score_question
from taotell.mechanism.resolution import finalize, resolve
from taotell.mechanism.store import Store
from taotell.mechanism.verify import verify_all

REPO_ROOT = Path(__file__).resolve().parents[2]
G1_DATA = REPO_ROOT / "docs" / "evidence" / "g1" / "data"
G1_SNAPSHOT = G1_DATA / "snapshots" / "test" / "8599429.json"
RESOLVES = "2026-12-06T05:37:22Z"


def _runtime_question(qid: str, item: str, rule: dict) -> dict:
    share = rule.get("name") in ("emission_top1_share_bp", "incentive_top1_share_bp")
    void = [
        {"kind": "netuid_missing", "netuid": 674, "at": "anchor"},
        {"kind": "storage_item_missing", "item": item, "netuid": 674, "at": "anchor"},
    ]
    if share:
        void.append({"kind": "undefined_share", "item": item, "netuid": 674, "at": "anchor"})
    return {
        "id": qid,
        "schema": 2,
        "title": f"runtime fixture {qid}",
        "category": "subnet-growth",
        "opens_at": "2026-12-06T05:30:00Z",
        "closes_at": "2026-12-06T05:36:00Z",
        "reveal_ends_at": "2026-12-06T05:37:00Z",
        "resolves_at": RESOLVES,
        "resolution_source": {
            "kind": "chain",
            "chain_id": "test",
            "pallet": "SubtensorModule",
            "item": item,
            "netuid": 674,
        },
        "resolution_anchor": {
            "kind": "block_time",
            "chain_id": "test",
            "at": RESOLVES,
            "selection": "first_block_at_or_after",
        },
        "resolution_rule": rule,
        "void_conditions": void,
        "status": "open",
    }


def test_verify_real_g1_evidence_store():
    report = verify_all(Store.open(G1_DATA))
    assert report["n_questions"] == 1
    assert report["ok"] is True, report["reports"][0]["errors"]


def test_five_plain_runtime_questions_verify(tmp_path):
    # TODO(runtime): replace this synthetic store with a clean data/local/g2
    # evidence run once runtime republishes it.
    store = Store.open(tmp_path / "data")
    questions = [
        _runtime_question(
            "g2-runtime-uids-2-20261206",
            "SubnetworkN",
            {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 2},
        ),
        _runtime_question(
            "g2-runtime-uids-5-20261206",
            "SubnetworkN",
            {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 5},
        ),
        _runtime_question(
            "g2-runtime-permits-1-20261206",
            "ValidatorPermit",
            {"kind": "formula", "name": "validator_permit_true_count", "args": {}, "unit": "uids", "op": ">=", "threshold": 1},
        ),
        _runtime_question(
            "g2-runtime-emission-sum-20261206",
            "Emission",
            {"kind": "formula", "name": "emission_sum_rao", "args": {}, "unit": "rao", "op": ">=", "threshold": 295_201_647_218},
        ),
        _runtime_question(
            "g2-runtime-emission-top1-20261206",
            "Emission",
            {"kind": "formula", "name": "emission_top1_share_bp", "args": {}, "unit": "bp", "op": ">=", "threshold": 5000},
        ),
    ]
    (store.root / "questions").mkdir(parents=True, exist_ok=True)
    for question in questions:
        path = store.root / "questions" / f"{question['id']}.json"
        path.write_text(json.dumps(question, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        resolve(
            store,
            question,
            G1_SNAPSHOT,
            OPERATOR,
            now=question["resolves_at"],
            dispute_window=timedelta(0),
        )
        finalize(store, question["id"], OPERATOR, now=question["resolves_at"])
        score_question(store, question["id"], OPERATOR, now=question["resolves_at"])
        record_question(store, question["id"], now=question["resolves_at"])

    report = verify_all(store)
    assert report["n_questions"] == 5
    assert report["ok"] is True, [item["errors"] for item in report["reports"] if not item["ok"]]
    assert {question["id"] for question in store.list_questions()} == {q["id"] for q in questions}
