from __future__ import annotations

import json
import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from helpers import MINER_A, MINER_B, OPERATOR, copy_tracked_questions

from taotell.mechanism.records import record_question, score_question
from taotell.mechanism.resolution import finalize, resolve
from taotell.mechanism.store import Store
from taotell.mechanism.submission import commit, reveal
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


def test_verify_treats_unsettled_questions_as_pending(tmp_path):
    """Before resolves_at a question is pending; past it, a missing resolution fails."""
    store = Store.open(tmp_path / "data")
    question = _runtime_question(
        "pending-uids-2-20261206",
        "SubnetworkN",
        {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 2},
    )
    (store.root / "questions").mkdir(parents=True, exist_ok=True)
    (store.root / "questions" / f"{question['id']}.json").write_text(
        json.dumps(question, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    early = verify_all(store, now="2026-12-06T05:37:00Z")
    assert early["ok"] is True, early["reports"][0]["errors"]
    assert early["n_questions"] == 1
    assert early["n_pending"] == 1
    assert early["n_failed"] == 0
    assert early["reports"][0]["pending"] is True
    checks = {item["name"]: item for item in early["reports"][0]["checks"]}
    assert checks["resolution_present"]["ok"] is True
    assert checks["resolution_present"]["pending"] is True
    assert checks["scores_present"]["pending"] is True
    assert checks["evidence_record_present"]["pending"] is True

    late = verify_all(store, now="2026-12-06T05:38:00Z")
    assert late["ok"] is False
    assert late["n_pending"] == 0
    assert late["n_failed"] == 1
    assert any(
        item["name"] == "resolution_present" and not item["ok"]
        for item in late["reports"][0]["checks"]
    )


def test_verify_official_registry_is_pending_before_the_first_resolution(tmp_path):
    """The shipped registry verifies pre-open: 30 questions pending, no failures.

    Uses an isolated copy of the tracked questions; the live data/ directory
    also carries untracked runtime settlements, which would make this test
    depend on what this machine has already settled.
    """
    root = copy_tracked_questions(tmp_path / "data")
    report = verify_all(Store.open(root), now="2026-12-07T00:00:00Z")
    assert report["ok"] is True, [item["errors"] for item in report["reports"] if not item["ok"]]
    assert report["n_questions"] == 30
    assert report["n_pending"] == 30
    assert report["n_failed"] == 0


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
        record = commit(
            store, question, MINER_A, 6000, "runtime fixture", "b" * 64,
            now="2026-12-06T05:35:00Z",
        )
        reveal(
            store, question, MINER_A, record["submission_id"], 6000,
            "runtime fixture", "b" * 64, now="2026-12-06T05:36:30Z",
        )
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
        # Runtime stores often have no derived scores file; record_question must
        # derive the latest-per-miner view from the signed score records.
        store.scores_path(question["id"]).unlink()
        record_question(store, question["id"], now=question["resolves_at"])

    report = verify_all(store)
    assert report["n_questions"] == 5
    assert report["ok"] is True, [item["errors"] for item in report["reports"] if not item["ok"]]
    assert {question["id"] for question in store.list_questions()} == {q["id"] for q in questions}


def test_two_score_backfills_verify_with_latest_per_miner(tmp_path):
    store = Store.open(tmp_path / "data")
    question = _runtime_question(
        "g2-backfill-uids-2-20261206",
        "SubnetworkN",
        {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 2},
    )
    (store.root / "questions").mkdir(parents=True, exist_ok=True)
    (store.root / "questions" / f"{question['id']}.json").write_text(
        json.dumps(question, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    for keypair, probability in ((MINER_A, 7000), (MINER_B, 6000)):
        record = commit(
            store, question, keypair, probability, "backfill test", "a" * 64,
            now="2026-12-06T05:35:00Z",
        )
        reveal(
            store, question, keypair, record["submission_id"], probability,
            "backfill test", "a" * 64, now="2026-12-06T05:36:30Z",
        )
    resolve(store, question, G1_SNAPSHOT, OPERATOR, now=question["resolves_at"], dispute_window=timedelta(0))
    finalize(store, question["id"], OPERATOR, now=question["resolves_at"])
    score_question(store, question["id"], OPERATOR, now="2026-12-06T05:37:22Z")
    score_question(store, question["id"], OPERATOR, now="2026-12-06T05:37:23Z")
    store.scores_path(question["id"]).unlink()
    record_question(store, question["id"], now="2026-12-06T05:37:23Z")

    assert len(store.records.records(question["id"], {"score"})) == 4
    assert len(store.load_scores(question["id"])["scores"]) == 2
    report = verify_all(store)
    assert report["ok"] is True, [item["errors"] for item in report["reports"] if not item["ok"]]


@pytest.mark.parametrize("mutation", ["unit", "threshold"])
def test_mutated_plain_question_fails_validation(tmp_path, mutation):
    store = Store.open(tmp_path / "data")
    question = _runtime_question(
        "g2-mutated-uids-2-20261206",
        "SubnetworkN",
        {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 2},
    )
    if mutation == "unit":
        question["resolution_rule"]["unit"] = "bp"
    else:
        question["resolution_rule"]["threshold"] = 1.5
    (store.root / "questions").mkdir(parents=True, exist_ok=True)
    (store.root / "questions" / f"{question['id']}.json").write_text(
        json.dumps(question, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    report = verify_all(store)
    assert report["ok"] is False
    assert any(check["name"] == "question_document" and not check["ok"] for check in report["reports"][0]["checks"])


def test_runtime_resolution_without_evidence_join_fails(tmp_path):
    target = tmp_path / "g1"
    shutil.copytree(G1_DATA, target)
    shutil.rmtree(target / "evidence")
    report = verify_all(Store.open(target))
    assert report["ok"] is False
    assert any("evidence record" in error for error in report["reports"][0]["errors"])


def test_zero_forecast_finalized_question_verifies_without_fake_scores(tmp_path):
    """A finalized question nobody forecast has 0 scores honestly; no Score rows are invented."""
    from taotell.mechanism.records import RecordError

    store = Store.open(tmp_path / "data")
    question = _runtime_question(
        "g2-zero-forecast-uids-2-20261206",
        "SubnetworkN",
        {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 2},
    )
    (store.root / "questions").mkdir(parents=True, exist_ok=True)
    (store.root / "questions" / f"{question['id']}.json").write_text(
        json.dumps(question, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    resolve(store, question, G1_SNAPSHOT, OPERATOR, now=question["resolves_at"], dispute_window=timedelta(0))
    finalize(store, question["id"], OPERATOR, now=question["resolves_at"])

    assert store.load_scores(question["id"]) is None
    assert store.records.records(question["id"], {"commit", "reveal", "score"}) == []
    assert not store.scores_path(question["id"]).exists()

    joined = record_question(store, question["id"], now=question["resolves_at"])
    assert joined["n_scores"] == 0
    assert joined["scores"] == []
    assert joined["resolution_status"] == "finalized"
    assert store.records.records(question["id"], {"score"}) == []
    assert not store.scores_path(question["id"]).exists()

    report = verify_all(store)
    assert report["ok"] is True, [r["errors"] for r in report["reports"] if not r["ok"]]
    checks = {item["name"]: item for item in report["reports"][0]["checks"]}
    assert checks["scores_present"]["ok"] is True
    assert "0 revealed" in checks["scores_present"]["detail"]

    # A revealed submission with no score is real missing evidence and still fails.
    revealed_store = Store.open(tmp_path / "revealed")
    (revealed_store.root / "questions").mkdir(parents=True, exist_ok=True)
    (revealed_store.root / "questions" / f"{question['id']}.json").write_text(
        json.dumps(question, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    record = commit(
        revealed_store, question, MINER_A, 6000, "runtime fixture", "b" * 64,
        now="2026-12-06T05:35:00Z",
    )
    reveal(
        revealed_store, question, MINER_A, record["submission_id"], 6000,
        "runtime fixture", "b" * 64, now="2026-12-06T05:36:30Z",
    )
    resolve(
        revealed_store, question, G1_SNAPSHOT, OPERATOR,
        now=question["resolves_at"], dispute_window=timedelta(0),
    )
    finalize(revealed_store, question["id"], OPERATOR, now=question["resolves_at"])
    import pytest

    with pytest.raises(RecordError, match="no scores"):
        record_question(revealed_store, question["id"])
    failed = verify_all(revealed_store)
    assert failed["ok"] is False
    assert any("no scores" in error for error in failed["reports"][0]["errors"])


def test_committed_live_snapshot_verifies_offline():
    """The frozen real live store in data/ reproduces the published board offline."""
    report = verify_all(Store.open(REPO_ROOT / "data"), now="2026-12-19T00:00:00Z")
    assert report["ok"] is True, [item["errors"] for item in report["reports"] if not item["ok"]]
    assert report["n_questions"] == 30
    assert report["n_failed"] == 0
    assert report["n_pending"] == 20
