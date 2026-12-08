from __future__ import annotations

import json

from helpers import (
    FINALIZE_NOW,
    HOTKEY_A,
    HOTKEY_B,
    MINER_A,
    OPERATOR,
    REPO_ROOT,
    RESOLVE_NOW,
    chain_question,
    new_store,
    settled_question,
)

from taotell.mechanism.store import Store
from taotell.mechanism.verify import verify_all, verify_question


def test_closed_loop_proposes_finalizes_scores_and_verifies(tmp_path):
    store = new_store(tmp_path)
    question, resolution, scores, record = settled_question(store)

    assert resolution["status"] == "finalized"
    assert resolution["observed"] == {"raw": "256", "value": 256}
    assert resolution["outcome"] == 1
    by_hotkey = {row["miner_hotkey"]: row for row in scores["scores"]}
    assert by_hotkey[HOTKEY_A]["brier_bp"] == 4900
    assert by_hotkey[HOTKEY_A]["score_bp"] == 5100
    assert by_hotkey[HOTKEY_B]["brier_bp"] == 784
    assert by_hotkey[HOTKEY_B]["score_bp"] == 9216
    assert record["n_scores"] == 2

    report = verify_question(store, question["id"], now=FINALIZE_NOW)
    assert report["ok"], report["errors"]
    names = {check["name"] for check in report["checks"]}
    assert {
        "record_store_and_journal",
        "commit_and_reveal_signatures",
        "resolution_signature",
        "resolution_attestation",
        "resolution_recomputes",
        "scores_after_finalization",
        "scores_recompute_from_records",
    } <= names


def test_verify_detects_a_rewritten_probability(tmp_path):
    store = new_store(tmp_path)
    question, _, _, _ = settled_question(store)
    commit = store.records.records(question["id"], {"commit"})[0]
    path = store.root / "records" / question["id"] / f"{commit['id']}.json"
    raw = json.loads(path.read_text())
    raw["probability_bp"] = 9900
    path.write_text(json.dumps(raw))

    report = verify_question(store, question["id"], now=FINALIZE_NOW)
    assert report["ok"] is False
    assert any("signature" in error or "id does not match" in error for error in report["errors"])


def test_verify_detects_a_tampered_score_record(tmp_path):
    store = new_store(tmp_path)
    question, _, _, _ = settled_question(store)
    score = store.records.records(question["id"], {"score"})[0]
    path = store.root / "records" / question["id"] / f"{score['id']}.json"
    raw = json.loads(path.read_text())
    raw["score_bp"] = 1
    path.write_text(json.dumps(raw))

    report = verify_question(store, question["id"], now=FINALIZE_NOW)
    assert report["ok"] is False
    assert report["errors"]


def test_verify_detects_a_tampered_snapshot(tmp_path):
    store = new_store(tmp_path)
    from helpers import SNAPSHOT_PATH

    published = tmp_path / "snapshot.json"
    published.write_bytes(SNAPSHOT_PATH.read_bytes())
    question, _, _, _ = settled_question(store, snapshot=published)
    raw = json.loads(published.read_text())
    raw["subnets"]["64"]["registered_miners"] = 999
    published.write_text(json.dumps(raw))

    report = verify_question(store, question["id"], now=FINALIZE_NOW)
    assert report["ok"] is False
    assert any("snapshot" in error for error in report["errors"])


def test_resigned_commit_reveal_and_score_must_not_verify(tmp_path):
    from taotell.subnet.protocol import commit_hash, seal

    store = new_store(tmp_path)
    question, _, _, _ = settled_question(store)
    commits = [record for record in store.records.records(question["id"], {"commit"}) if record["miner_hotkey"] == HOTKEY_A]
    commit = commits[0]
    reveal = store.records.reveal_for_submission(question["id"], commit["submission_id"])
    assert reveal is not None

    new_probability = 9900
    new_commit = seal(
        {
            **{key: value for key, value in commit.items() if key not in ("id", "signature")},
            "commit": commit_hash(
                chain_id=commit["chain_id"],
                question_id=commit["question_id"],
                miner_hotkey=commit["miner_hotkey"],
                probability_bp=new_probability,
                reason=reveal["reason"],
                nonce=reveal["nonce"],
            ),
        },
        MINER_A,
    )
    new_reveal = seal(
        {
            **{key: value for key, value in reveal.items() if key not in ("id", "signature")},
            "probability_bp": new_probability,
        },
        MINER_A,
    )
    records_dir = store.root / "records" / question["id"]
    (records_dir / f"{commit['id']}.json").write_text(json.dumps(new_commit))
    (records_dir / f"{reveal['id']}.json").write_text(json.dumps(new_reveal))

    for score in store.records.records(question["id"], {"score"}):
        if score["miner_hotkey"] != HOTKEY_A:
            continue
        rebuilt = seal(
            {
                **{key: value for key, value in score.items() if key not in ("id", "signature")},
                "probability_bp": new_probability,
                "brier_bp": 1,
                "score_bp": 9999,
            },
            OPERATOR,
        )
        (records_dir / f"{score['id']}.json").write_text(json.dumps(rebuilt))

    report = verify_question(store, question["id"], now=FINALIZE_NOW)
    assert report["ok"] is False


def test_verify_rejects_a_commit_signed_for_another_domain(tmp_path):
    """A commit for the right question but the wrong record domain must fail."""
    from taotell.subnet.protocol import commit_hash, seal

    store = new_store(tmp_path)
    question, _, _, _ = settled_question(store)
    commit = next(
        record
        for record in store.records.records(question["id"], {"commit"})
        if record["miner_hotkey"] == HOTKEY_A
    )
    reveal = store.records.reveal_for_submission(question["id"], commit["submission_id"])
    assert reveal is not None
    body = {key: value for key, value in commit.items() if key not in ("id", "signature")}
    wrong_domain = seal(
        {
            **body,
            "chain_id": "test",
            "commit": commit_hash(
                chain_id="test",
                question_id=commit["question_id"],
                miner_hotkey=commit["miner_hotkey"],
                probability_bp=reveal["probability_bp"],
                reason=reveal["reason"],
                nonce=reveal["nonce"],
            ),
        },
        MINER_A,
    )
    path = store.root / "records" / question["id"] / f"{commit['id']}.json"
    path.write_text(json.dumps(wrong_domain))

    report = verify_question(store, question["id"], now=FINALIZE_NOW)
    assert report["ok"] is False
    checks = {check["name"]: check for check in report["checks"]}
    assert checks["commit_and_reveal_signatures"]["ok"] is False
    assert any("another chain" in error for error in report["errors"]), report["errors"]


def test_verify_rejects_a_resolution_signed_for_another_domain(tmp_path):
    """A resolution signed for the delivery network is not this question's."""
    from taotell.subnet.protocol import seal

    store = new_store(tmp_path)
    question, resolution, _, _ = settled_question(store)
    body = {key: value for key, value in resolution.items() if key not in ("id", "signature")}
    wrong_domain = seal({**body, "chain_id": "test"}, OPERATOR)
    path = store.root / "records" / question["id"] / f"{resolution['id']}.json"
    path.write_text(json.dumps(wrong_domain))

    report = verify_question(store, question["id"], now=FINALIZE_NOW)
    assert report["ok"] is False
    checks = {check["name"]: check for check in report["checks"]}
    assert checks["record_domain"]["ok"] is False
    assert any("resolution chain_id" in error for error in report["errors"]), report["errors"]


def test_verify_rejects_a_score_signed_for_another_domain(tmp_path):
    """Score records must carry the question's frozen domain, not another one."""
    from taotell.subnet.protocol import seal

    store = new_store(tmp_path)
    question, _, _, _ = settled_question(store)
    score = store.records.records(question["id"], {"score"})[0]
    body = {key: value for key, value in score.items() if key not in ("id", "signature")}
    wrong_domain = seal({**body, "chain_id": "test"}, OPERATOR)
    path = store.root / "records" / question["id"] / f"{score['id']}.json"
    path.write_text(json.dumps(wrong_domain))

    report = verify_question(store, question["id"], now=FINALIZE_NOW)
    assert report["ok"] is False
    checks = {check["name"]: check for check in report["checks"]}
    assert checks["record_domain"]["ok"] is False
    assert any(
        "score" in error and "question domain" in error for error in report["errors"]
    ), report["errors"]


def test_demo_artifacts_are_separate_from_the_official_registry():
    demo = Store.open(REPO_ROOT / "data" / "demo")
    official = REPO_ROOT / "data" / "questions"
    assert len(list(official.glob("*.json"))) == 24
    assert not any(path.name.startswith("sn58-live-") for path in official.glob("*.json"))
    report = verify_all(demo)
    assert report["ok"], report["errors"]
    assert report["n_questions"] == 1


def test_unrevealed_commit_scores_nothing(tmp_path):
    from helpers import DISPUTE_WINDOW, OPEN_NOW, OPERATOR, SNAPSHOT_PATH

    from taotell.mechanism.records import record_question, score_question
    from taotell.mechanism.resolution import finalize, resolve
    from taotell.mechanism.submission import commit

    store = new_store(tmp_path)
    question = chain_question()
    store.save_question(question)
    commit(store, question, MINER_A, 3000, "reason", "a" * 64, now=OPEN_NOW)
    resolve(store, question, SNAPSHOT_PATH, OPERATOR, now=RESOLVE_NOW, dispute_window=DISPUTE_WINDOW)
    finalize(store, question["id"], OPERATOR, now=FINALIZE_NOW)
    scores = score_question(store, question["id"], OPERATOR, now=FINALIZE_NOW)
    assert scores["scores"] == []
    record_question(store, question["id"], now=FINALIZE_NOW)
    report = verify_question(store, question["id"], now=FINALIZE_NOW)
    assert report["ok"], report["errors"]
    assert [item["status"] for item in report["unrevealed"]] == ["unrevealed"]
    assert any(check["name"] == "unrevealed_commits" and check["ok"] for check in report["checks"])
