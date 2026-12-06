from __future__ import annotations

import json

import pytest

from taotell.mechanism.store import read_json
from taotell.mechanism.verify import verify_question

from helpers import HOTKEY_A, HOTKEY_B, RESOLVE_NOW, SNAPSHOT_PATH, new_store, settled_question


def test_closed_loop_resolves_scores_records_and_verifies(tmp_path):
    store = new_store(tmp_path)
    question, resolution, scores, record = settled_question(store)

    assert resolution["observed"] == 256
    assert resolution["outcome"] == 1  # 256 >= 250, real finney snapshot
    assert scores["outcome"] == 1 and scores["void"] is False
    by_hotkey = {row["miner_hotkey"]: row for row in scores["scores"]}
    assert by_hotkey[HOTKEY_A]["brier"] == 0.49
    assert by_hotkey[HOTKEY_A]["score"] == 0.51
    assert by_hotkey[HOTKEY_B]["brier"] == 0.0784
    assert by_hotkey[HOTKEY_B]["score"] == 0.9216
    # capped stake: A 10 TAO, B 5 TAO -> weights 2/3 and 1/3
    assert by_hotkey[HOTKEY_A]["weight"] == pytest.approx(2 / 3, abs=1e-9)
    assert by_hotkey[HOTKEY_B]["weight"] == pytest.approx(1 / 3, abs=1e-9)
    assert record["n_scores"] == 2

    report = verify_question(store, question.id, now=RESOLVE_NOW)
    assert report["ok"], report["errors"]
    names = {check["name"] for check in report["checks"]}
    assert {
        "journal_chain",
        "submissions_commit_and_window",
        "resolution_observed_matches_snapshot",
        "resolution_outcome_recomputes",
        "scores_recompute_from_primary",
        "record_hashes_match_artifacts",
        "record_in_journal",
    } <= names


def test_record_is_the_join_of_question_resolution_and_scores(tmp_path):
    store = new_store(tmp_path)
    question, resolution, scores, record = settled_question(store)
    assert record["question_id"] == question.id
    assert record["question_sha256"] == read_json(store.question_path(question.id))["sha256"]
    assert record["resolution_sha256"] == read_json(store.resolution_path(question.id))["sha256"]
    assert record["scores_sha256"] == read_json(store.scores_path(question.id))["sha256"]
    assert record["snapshot_sha256"] == resolution["source"]["sha256"]
    assert record["resolution"]["outcome"] == resolution["outcome"]
    assert len(record["scores"]) == len(scores["scores"])


def test_verify_detects_a_tampered_score(tmp_path):
    store = new_store(tmp_path)
    question, _, _, _ = settled_question(store)
    path = store.scores_path(question.id)
    raw = read_json(path)
    raw["scores"][0]["brier"] = 0.0001
    path.write_text(json.dumps(raw), encoding="utf-8")

    report = verify_question(store, question.id, now=RESOLVE_NOW)
    assert report["ok"] is False
    assert report["errors"]


def test_verify_detects_a_tampered_submission(tmp_path):
    store = new_store(tmp_path)
    question, _, _, _ = settled_question(store)
    path = store.submission_path(question.id, HOTKEY_A)
    raw = read_json(path)
    raw["probability"] = 0.99
    path.write_text(json.dumps(raw), encoding="utf-8")

    report = verify_question(store, question.id, now=RESOLVE_NOW)
    assert report["ok"] is False


def test_verify_detects_a_tampered_snapshot(tmp_path):
    published = tmp_path / "snapshot.json"
    published.write_bytes(SNAPSHOT_PATH.read_bytes())
    store = new_store(tmp_path)
    question, _, _, _ = settled_question(store, snapshot=published)
    raw = read_json(published)
    raw["subnets"]["64"]["registered_miners"] = 999
    published.write_text(json.dumps(raw), encoding="utf-8")

    report = verify_question(store, question.id, now=RESOLVE_NOW)
    assert report["ok"] is False
    assert report["errors"]


def test_verify_fails_when_the_record_is_missing(tmp_path):
    store = new_store(tmp_path)
    question, _, _, _ = settled_question(store)
    store.record_path(question.id).unlink()
    report = verify_question(store, question.id, now=RESOLVE_NOW)
    assert report["ok"] is False
    assert any("no record" in error for error in report["errors"])


def test_verify_fails_when_the_journal_is_edited(tmp_path):
    store = new_store(tmp_path)
    question, _, _, _ = settled_question(store)
    lines = store.journal_path().read_text().splitlines()
    entry = json.loads(lines[0])
    entry["data"]["status"] = "tampered"
    lines[0] = json.dumps(entry)
    store.journal_path().write_text("\n".join(lines) + "\n")
    report = verify_question(store, question.id, now=RESOLVE_NOW)
    assert report["ok"] is False
    assert any("journal" in error for error in report["errors"])


def test_verify_fails_when_scores_are_missing(tmp_path):
    store = new_store(tmp_path)
    question, _, _, _ = settled_question(store)
    store.scores_path(question.id).unlink()
    report = verify_question(store, question.id, now=RESOLVE_NOW)
    assert report["ok"] is False
    assert any("no scores" in error for error in report["errors"])
