from __future__ import annotations

import json

from taotell.mechanism.verify import verify_question

from helpers import (
    FINALIZE_NOW,
    HOTKEY_A,
    HOTKEY_B,
    MINER_A,
    RESOLVE_NOW,
    chain_question,
    new_store,
    settled_question,
)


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
    from helpers import SNAPSHOT_PATH, RESOLVE_NOW

    published = tmp_path / "snapshot.json"
    published.write_bytes(SNAPSHOT_PATH.read_bytes())
    question, _, _, _ = settled_question(store, snapshot=published)
    raw = json.loads(published.read_text())
    raw["subnets"]["64"]["registered_miners"] = 999
    published.write_text(json.dumps(raw))

    report = verify_question(store, question["id"], now=FINALIZE_NOW)
    assert report["ok"] is False
    assert any("snapshot" in error for error in report["errors"])


def test_unrevealed_commit_scores_nothing(tmp_path):
    from taotell.mechanism.records import score_question
    from taotell.mechanism.resolution import finalize, resolve
    from taotell.mechanism.submission import commit, reveal
    from helpers import CLOSE_NOW, DISPUTE_WINDOW, OPEN_NOW, OPERATOR, SNAPSHOT_PATH

    store = new_store(tmp_path)
    question = chain_question()
    store.save_question(question)
    commit(store, question, MINER_A, 3000, "reason", "a" * 64, now=OPEN_NOW)
    resolve(store, question, SNAPSHOT_PATH, OPERATOR, now=RESOLVE_NOW, dispute_window=DISPUTE_WINDOW)
    finalize(store, question["id"], OPERATOR, now=FINALIZE_NOW)
    scores = score_question(store, question["id"], OPERATOR, now=FINALIZE_NOW)
    assert scores["scores"] == []
