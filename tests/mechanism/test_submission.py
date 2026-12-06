from __future__ import annotations

import json

import pytest

from taotell.mechanism.question import create
from taotell.mechanism.store import read_json
from taotell.mechanism.submission import (
    AlreadyRevealed,
    CommitMismatch,
    DuplicateCommit,
    InvalidNonce,
    InvalidProbability,
    InvalidReason,
    NoSubmission,
    QuestionClosed,
    QuestionNotOpen,
    RevealBeforeClose,
    RevealWindowClosed,
    SubmissionError,
    check_commit_consistency,
    commit,
    compute_commit,
    finalize,
    normalize_probability,
    reason_hash,
    reveal,
)

from helpers import (
    CLOSE_NOW,
    HOTKEY_A,
    HOTKEY_B,
    LATE_NOW,
    NONCE,
    OPEN_NOW,
    REASON_A,
    chain_question,
    new_store,
)


def test_probability_needs_two_decimals_and_range():
    assert normalize_probability(0.72) == (0.72, "0.72")
    assert normalize_probability("0.7") == (0.7, "0.70")
    assert normalize_probability(1) == (1.0, "1.00")
    assert normalize_probability(0) == (0.0, "0.00")
    for bad in (0.725, -0.01, 1.01, "abc", None, True):
        with pytest.raises(InvalidProbability):
            normalize_probability(bad)


def test_commit_hash_is_the_documented_preimage():
    expected = compute_commit("q-1-20261205", HOTKEY_A, 0.72, REASON_A, NONCE)
    import hashlib

    preimage = f"q-1-20261205|{HOTKEY_A}|0.72|{REASON_A}|{NONCE}".encode()
    assert expected == "sha256:" + hashlib.sha256(preimage).hexdigest()
    # 0.7 and 0.70 are the same forecast and therefore the same commit.
    assert compute_commit("q-1-20261205", HOTKEY_A, 0.7, REASON_A, NONCE) == compute_commit(
        "q-1-20261205", HOTKEY_A, 0.70, REASON_A, NONCE
    )


def test_reason_and_nonce_are_validated():
    with pytest.raises(InvalidReason):
        compute_commit("q-1-20261205", HOTKEY_A, 0.5, "  ", NONCE)
    with pytest.raises(InvalidReason):
        compute_commit("q-1-20261205", HOTKEY_A, 0.5, "a|b", NONCE)
    with pytest.raises(InvalidNonce):
        compute_commit("q-1-20261205", HOTKEY_A, 0.5, REASON_A, "short")


def test_commit_then_duplicate_is_rejected(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    submission = commit(
        store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=OPEN_NOW, commit_block=100, stake=10.0
    )
    assert submission["probability"] is None and submission["valid"] is True
    assert submission["commit"].startswith("sha256:")

    with pytest.raises(DuplicateCommit):
        commit(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=OPEN_NOW, commit_block=101, stake=10.0)
    with pytest.raises(DuplicateCommit):
        commit(store, question, HOTKEY_A, 0.60, REASON_A, NONCE, now=OPEN_NOW, commit_block=101, stake=10.0)


def test_recommit_before_close_archives_the_old_commit(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    first = commit(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=OPEN_NOW, commit_block=100, stake=10.0)
    second = commit(
        store,
        question,
        HOTKEY_A,
        0.60,
        "changed my mind",
        "0011223344556677",
        now=OPEN_NOW,
        commit_block=101,
        stake=10.0,
        replace=True,
    )
    assert second["commit"] != first["commit"]
    archived = store.submission_history_path(question.id, HOTKEY_A, first["commit"])
    assert archived.exists()
    assert read_json(archived)["commit"] == first["commit"]
    assert read_json(archived)["probability"] is None
    events = [event["event"] for event in store.journal_for(question.id)]
    assert "commit_superseded" in events


def test_commit_after_close_is_rejected_and_locks_the_question(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    with pytest.raises(QuestionClosed):
        commit(
            store,
            question,
            HOTKEY_A,
            0.72,
            REASON_A,
            NONCE,
            now="2026-12-05T22:40:00Z",
            commit_block=100,
            stake=1.0,
        )
    assert store.load_question(question.id)["status"] == "locked"


def test_commit_before_opens_at_is_rejected(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now="2026-12-05T20:30:00Z")
    assert question.status == "draft"
    with pytest.raises(SubmissionError):
        commit(
            store,
            question,
            HOTKEY_A,
            0.72,
            REASON_A,
            NONCE,
            now="2026-12-05T20:30:00Z",
            commit_block=100,
            stake=1.0,
        )

    # A pre-opened file with status=open must still respect opens_at.
    store2 = new_store(tmp_path / "open")
    question2 = create(store2, chain_question(status="open"), now="2026-12-05T20:30:00Z")
    with pytest.raises(QuestionNotOpen):
        commit(
            store2,
            question2,
            HOTKEY_A,
            0.72,
            REASON_A,
            NONCE,
            now="2026-12-05T20:30:00Z",
            commit_block=100,
            stake=1.0,
        )


def test_reveal_before_close_is_rejected(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    commit(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=OPEN_NOW, commit_block=100, stake=1.0)
    with pytest.raises(RevealBeforeClose):
        reveal(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now="2026-12-05T22:39:59Z")


def test_reveal_with_wrong_preimage_is_rejected_without_mutating(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    commit(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=OPEN_NOW, commit_block=100, stake=1.0)
    with pytest.raises(CommitMismatch):
        reveal(store, question, HOTKEY_A, 0.72, REASON_A, "0011223344556677", now=CLOSE_NOW)
    stored = store.load_submission(question.id, HOTKEY_A)
    assert stored["probability"] is None and stored["valid"] is True
    with pytest.raises(CommitMismatch):
        reveal(store, question, HOTKEY_A, 0.73, REASON_A, NONCE, now=CLOSE_NOW)


def test_reveal_fills_the_contract_fields_and_is_not_repeatable(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    commit(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=OPEN_NOW, commit_block=100, stake=1.0)
    revealed = reveal(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=CLOSE_NOW)
    assert revealed["probability"] == 0.72
    assert revealed["reason"] == REASON_A
    assert revealed["reason_hash"] == reason_hash(REASON_A)
    assert revealed["nonce"] == NONCE
    assert revealed["revealed_at"] == CLOSE_NOW
    assert revealed["valid"] is True
    assert check_commit_consistency(question, revealed) == []
    assert store.load_question(question.id)["status"] == "locked"
    with pytest.raises(AlreadyRevealed):
        reveal(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=CLOSE_NOW)


def test_reveal_window_is_thirty_minutes(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    commit(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=OPEN_NOW, commit_block=100, stake=1.0)
    # 22:40 closes; 23:10 is the last accepted second.
    revealed = reveal(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now="2026-12-05T23:09:59Z")
    assert revealed["valid"] is True

    store2 = new_store(tmp_path / "late")
    question2 = create(store2, chain_question(), now=OPEN_NOW)
    commit(store2, question2, HOTKEY_A, 0.72, REASON_A, NONCE, now=OPEN_NOW, commit_block=100, stake=1.0)
    with pytest.raises(RevealWindowClosed):
        reveal(store2, question2, HOTKEY_A, 0.72, REASON_A, NONCE, now="2026-12-05T23:10:00Z")


def test_finalize_invalidates_only_unrevealed_commits(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    commit(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=OPEN_NOW, commit_block=100, stake=1.0)
    commit(store, question, HOTKEY_B, 0.40, REASON_A, NONCE, now=OPEN_NOW, commit_block=100, stake=1.0)
    reveal(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=CLOSE_NOW)

    with pytest.raises(SubmissionError):
        finalize(store, question, now="2026-12-05T23:09:59Z")

    changed = finalize(store, question, now=LATE_NOW)
    assert [item["miner_hotkey"] for item in changed] == [HOTKEY_B]
    assert store.load_submission(question.id, HOTKEY_B)["valid"] is False
    assert store.load_submission(question.id, HOTKEY_A)["valid"] is True
    events = [event["event"] for event in store.journal_for(question.id)]
    assert events.count("reveal_timeout") == 1


def test_commit_consistency_detects_tampered_probability(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    commit(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=OPEN_NOW, commit_block=100, stake=1.0)
    revealed = reveal(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=CLOSE_NOW)
    tampered = {**revealed, "probability": 0.99}
    problems = check_commit_consistency(question, tampered)
    assert any("commit mismatch" in problem for problem in problems)

    early = {**revealed, "revealed_at": "2026-12-05T22:00:00Z"}
    assert any("outside the reveal window" in problem for problem in check_commit_consistency(question, early))


def test_unknown_hotkey_cannot_reveal(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    with pytest.raises(NoSubmission):
        reveal(store, question, HOTKEY_A, 0.5, REASON_A, NONCE, now=CLOSE_NOW)


def test_written_submission_has_exactly_the_contract_keys(tmp_path):
    store = new_store(tmp_path)
    question = create(store, chain_question(), now=OPEN_NOW)
    commit(store, question, HOTKEY_A, 0.72, REASON_A, NONCE, now=OPEN_NOW, commit_block=100, stake=1.0)
    raw = read_json(store.submission_path(question.id, HOTKEY_A))
    assert set(raw) == {
        "question_id",
        "miner_hotkey",
        "commit",
        "committed_at",
        "commit_block",
        "stake_snapshot_block",
        "stake",
        "probability",
        "reason",
        "reason_hash",
        "nonce",
        "revealed_at",
        "valid",
        "sha256",
    }
    assert json.dumps(raw["probability"]) == "null"


def test_reveal_and_finalize_are_refused_after_resolution(tmp_path):
    from helpers import settled_question

    store = new_store(tmp_path)
    question, _, _, _ = settled_question(store)
    with pytest.raises(QuestionClosed):
        reveal(store, question, HOTKEY_A, 0.30, REASON_A, NONCE, now=CLOSE_NOW)
    with pytest.raises(SubmissionError):
        finalize(store, question, now=LATE_NOW)
