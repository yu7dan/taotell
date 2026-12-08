from __future__ import annotations

import json
from pathlib import Path

import pytest
from helpers import (
    CLOSE_NOW,
    HOTKEY_A,
    MINER_A,
    MINER_B,
    NONCE,
    OPEN_NOW,
    REASON_A,
    chain_question,
    commit_forecast,
    new_store,
    reveal_forecast,
)

from taotell.mechanism.submission import (
    SubmissionError,
    check_commit_consistency,
    commit,
    normalize_probability,
    question_chain_id,
    reveal,
    revealed_submissions,
    unrevealed_submissions,
)
from taotell.subnet.protocol import (
    ProtocolError,
    commit_hash,
    verify_record,
    verify_reveal,
)


def test_commit_is_the_contract_preimage_and_is_signed(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    record = commit_forecast(store, question, MINER_A, 7200)
    assert record["type"] == "commit"
    assert record["commit"] == commit_hash(
        chain_id="mainnet",
        question_id=question["id"],
        miner_hotkey=HOTKEY_A,
        probability_bp=7200,
        reason=REASON_A,
        nonce=NONCE,
    )
    assert record["signature"]["scheme"] == "sr25519"
    assert record["signature"]["signer_hotkey"] == HOTKEY_A
    verify_record(record)


def test_reason_may_contain_pipe_and_non_ascii(tmp_path):
    store = new_store(tmp_path)
    reason = "héllo | pipe is legal | café"
    record = commit_forecast(store, chain_question(), MINER_A, 5000, reason=reason)
    reveal_record = reveal(store, chain_question(), MINER_A, record["submission_id"], 5000, reason, NONCE, now=CLOSE_NOW)
    verify_reveal(commit_record=record, reveal_record=reveal_record, question={**chain_question(), "chain_id": "mainnet"})


def test_versions_share_the_submission_id_and_replace_the_previous_record(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    first = commit_forecast(store, question, MINER_A, 3000)
    second = commit(store, question, MINER_A, 4000, "second", "b" * 64, now=OPEN_NOW)
    assert first["submission_id"] == second["submission_id"]
    assert second["version"] == 2
    assert second["replaces_id"] == first["id"]


def test_duplicate_request_is_idempotent(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    first = commit_forecast(store, question, MINER_A, 3000)
    second = commit_forecast(store, question, MINER_A, 3000)
    assert first["id"] == second["id"]
    assert len(store.records.records(question["id"], {"commit"})) == 1


def test_reveal_before_close_is_rejected(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    record = commit_forecast(store, question, MINER_A, 3000)
    with pytest.raises(Exception) as error:
        reveal(store, question, MINER_A, record["submission_id"], 3000, REASON_A, NONCE, now="2026-12-05T22:10:00Z")
    assert "not open until closes_at" in str(error.value)


def test_early_reveal_is_excluded_even_if_a_record_exists(tmp_path):
    from datetime import datetime

    from taotell.subnet.protocol import build_reveal

    store = new_store(tmp_path)
    question = chain_question()
    record = commit_forecast(store, question, MINER_A, 3000)
    early = build_reveal(
        commit_record=record,
        probability_bp=3000,
        reason=REASON_A,
        nonce=NONCE,
        created_at=datetime(2026, 12, 5, 22, 10, tzinfo=__import__("datetime").timezone.utc),
        miner_hotkey=HOTKEY_A,
        keypair=MINER_A,
    )
    store.records.append(early)
    assert revealed_submissions(store, question) == []


def test_reveal_after_reveal_ends_is_rejected(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    record = commit_forecast(store, question, MINER_A, 3000)
    with pytest.raises(ProtocolError) as error:
        reveal(store, question, MINER_A, record["submission_id"], 3000, REASON_A, NONCE, now="2026-12-05T22:44:00Z")
    assert error.value.code == "not_revealed"


def test_wrong_reveal_value_is_rejected(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    record = commit_forecast(store, question, MINER_A, 3000)
    with pytest.raises(ProtocolError):
        reveal(store, question, MINER_A, record["submission_id"], 3100, REASON_A, NONCE, now=CLOSE_NOW)


def test_reveal_must_be_signed_by_the_committer(tmp_path):
    from taotell.mechanism.submission import NoSubmission

    store = new_store(tmp_path)
    question = chain_question()
    record = commit_forecast(store, question, MINER_A, 3000)
    with pytest.raises(NoSubmission):
        reveal(store, question, MINER_B, record["submission_id"], 3000, REASON_A, NONCE, now=CLOSE_NOW)


def test_v2_commit_cannot_pair_with_a_v1_reveal(tmp_path):
    from taotell.subnet.protocol import seal

    store = new_store(tmp_path)
    question = chain_question()
    commit_record = commit_forecast(store, question, MINER_A, 3000)
    v1_reveal = seal(
        {
            "type": "reveal",
            "schema": 1,
            "question_id": question["id"],
            "submission_id": commit_record["submission_id"],
            "miner_hotkey": HOTKEY_A,
            "probability_bp": 3000,
            "reason": REASON_A,
            "nonce": NONCE,
            "created_at": CLOSE_NOW,
        },
        MINER_A,
    )
    store.records.append(v1_reveal)
    assert revealed_submissions(store, question) == []
    problems = check_commit_consistency(question, commit_record, v1_reveal)
    assert any("schema mismatch" in problem for problem in problems)


def test_a_reveal_for_an_old_commit_version_does_not_pair_with_the_latest(tmp_path):
    from taotell.subnet.protocol import seal

    store = new_store(tmp_path)
    question = chain_question()
    first = commit_forecast(store, question, MINER_A, 3000)
    second = commit(store, question, MINER_A, 9000, REASON_A, "b" * 64, now=OPEN_NOW)
    assert first["submission_id"] == second["submission_id"]
    old_reveal = seal(
        {
            "type": "reveal",
            "schema": 2,
            "question_id": question["id"],
            "submission_id": first["submission_id"],
            "miner_hotkey": HOTKEY_A,
            "probability_bp": 3000,
            "reason": REASON_A,
            "nonce": NONCE,
            "created_at": CLOSE_NOW,
        },
        MINER_A,
    )
    store.records.append(old_reveal)
    assert revealed_submissions(store, question) == []


def test_unrevealed_and_revealed_views(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    record = commit_forecast(store, question, MINER_A, 3000)
    assert [item["id"] for item in unrevealed_submissions(store, question)] == [record["id"]]
    reveal_forecast(store, question, record, MINER_A, 3000)
    assert unrevealed_submissions(store, question) == []
    leftovers = revealed_submissions(store, question)
    assert leftovers[0]["reveal"]["probability_bp"] == 3000


def test_consistency_reports_signed_pair_as_clean(tmp_path):
    store = new_store(tmp_path)
    question = chain_question()
    record = commit_forecast(store, question, MINER_A, 3000)
    reveal_record = reveal_forecast(store, question, record, MINER_A, 3000)
    assert check_commit_consistency(question, record, reveal_record) == []


def test_probability_helpers_are_fixed_point():
    assert normalize_probability("0.72") == (7200, "72.00")
    assert normalize_probability(7200) == (7200, "72.00")


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_question_chain_id_is_the_shared_protocol_rule():
    """Mechanism and subnet must not drift on how a domain is read."""
    from taotell.subnet.protocol import ProtocolError, question_domain

    for path in sorted((REPO_ROOT / "data" / "questions").glob("*.json")):
        question = json.loads(path.read_text(encoding="utf-8"))
        assert question_chain_id(question) == question_domain(question)

    venue = {
        "resolution_source": {
            "kind": "exchange",
            "exchange": "gateio",
            "pair": "TAO_USDT",
        }
    }
    with pytest.raises(SubmissionError, match="refusing to sign"):
        question_chain_id(venue)
    with pytest.raises(ProtocolError, match="refusing to sign"):
        question_domain(venue)


def test_registry_questions_declare_a_signature_domain():
    """All twenty-four questions name the network their signed records belong to.

    ``reviews/001-price-question-chain-id.md``: a venue question declares the
    domain in its frozen document instead of the mechanism inventing one. The
    daily round is chain-kind, so its domain comes from ``resolution_source``.
    """
    paths = sorted((REPO_ROOT / "data" / "questions").glob("*.json"))
    assert len(paths) == 24
    venue_questions = 0
    daily_questions = 0
    for path in paths:
        question = json.loads(path.read_text(encoding="utf-8"))
        if question.get("series") == "daily":
            daily_questions += 1
        source = question["resolution_source"]
        if source["kind"] == "chain":
            assert question_chain_id(question) == source["chain_id"]
            continue
        venue_questions += 1
        assert question["chain_id"] == "mainnet"
        assert question_chain_id(question) == "mainnet"
        assert "chain_id" not in source
    assert venue_questions == 4
    assert daily_questions == 4


def test_venue_question_without_a_declared_domain_is_refused():
    """The pre-approval shape: no frozen domain means no signature."""
    question = {
        "id": "taousdt-close-150-20261225",
        "resolution_source": {
            "kind": "exchange",
            "exchange": "gateio",
            "pair": "TAO_USDT",
            "interval": "1d",
            "candle_open": "2026-12-24T00:00:00Z",
            "field": "close",
            "must_be_closed": True,
        },
    }
    with pytest.raises(SubmissionError, match="no chain_id"):
        question_chain_id(question)


def test_price_question_commit_and_reveal_are_signed_for_its_domain(tmp_path):
    """A Gate.io question signs the domain its frozen file declares."""
    question = json.loads(
        (REPO_ROOT / "data" / "questions" / "taousdt-close-150-20261225.json").read_text(
            encoding="utf-8"
        )
    )
    store = new_store(tmp_path)
    record = commit_forecast(
        store, question, MINER_A, 6500, commit_now="2026-12-20T00:00:00Z"
    )
    assert record["chain_id"] == "mainnet"
    assert question_chain_id(question) == record["chain_id"]
    verify_record(record)
    assert record["commit"] == commit_hash(
        chain_id="mainnet",
        question_id=question["id"],
        miner_hotkey=HOTKEY_A,
        probability_bp=6500,
        reason=REASON_A,
        nonce=NONCE,
    )

    reveal_record = reveal_forecast(
        store,
        question,
        record,
        MINER_A,
        6500,
        reveal_now="2026-12-23T12:30:00Z",
    )
    verify_record(reveal_record)
    assert check_commit_consistency(question, record, reveal_record) == []
    assert [item["commit"]["id"] for item in revealed_submissions(store, question)] == [record["id"]]
