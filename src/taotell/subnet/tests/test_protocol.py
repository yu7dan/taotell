from __future__ import annotations

from datetime import UTC, datetime

import pytest
from bittensor.keyfiles import Keypair

from taotell.subnet.protocol import (
    ProtocolError,
    build_commit,
    build_reveal,
    check_windows,
    commit_hash,
    commit_preimage,
    new_nonce,
    question_domain,
    seal,
    verify_record,
    verify_reveal,
)

QUESTION = {
    "id": "sn42-uids-450-20261213",
    "schema": 2,
    "chain_id": "test",
    "opens_at": "2026-12-07T00:00:00Z",
    "closes_at": "2026-12-12T12:00:00Z",
    "reveal_ends_at": "2026-12-12T18:00:00Z",
    "resolves_at": "2026-12-13T00:00:00Z",
    "status": "open",
}


def keypair(seed_byte: int) -> Keypair:
    return Keypair.create_from_seed(bytes([seed_byte]) * 32)


def moment(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(UTC)


def make_commit(miner: Keypair, created_at: str = "2026-12-10T12:00:00Z", **overrides):
    values = {
        "question": QUESTION,
        "miner_hotkey": miner.ss58_address,
        "probability_bp": 7200,
        "reason": "NetUID growth is linear so far",
        "nonce": new_nonce(),
        "created_at": moment(created_at),
        "keypair": miner,
    }
    values.update(overrides)
    return build_commit(**values)


def test_commit_preimage_and_hash_are_deterministic() -> None:
    args = {
        "chain_id": "test",
        "question_id": QUESTION["id"],
        "miner_hotkey": "5F3a",
        "probability_bp": 7200,
        "reason": "r",
        "nonce": "ab" * 32,
    }
    assert commit_preimage(**args)["domain"] == "taotell.commit.v2"
    assert commit_hash(**args) == commit_hash(**args)
    assert commit_hash(**{**args, "probability_bp": 7201}) != commit_hash(**args)


def test_sealed_record_verifies_and_detects_tampering() -> None:
    miner = keypair(1)
    record = make_commit(miner)
    verify_record(record)

    tampered = dict(record)
    tampered["probability_hint"] = "changed"
    with pytest.raises(ProtocolError):
        verify_record(tampered)


def test_commit_rejects_closed_question() -> None:
    miner = keypair(2)
    with pytest.raises(ProtocolError) as error:
        make_commit(miner, created_at="2026-12-12T12:00:01Z")
    assert error.value.code == "question_closed"


@pytest.mark.parametrize("probability_bp", [-1, 10001])
def test_commit_rejects_probability_out_of_range(probability_bp: int) -> None:
    with pytest.raises(ProtocolError):
        make_commit(keypair(3), probability_bp=probability_bp)


def test_commit_rejects_bad_nonce() -> None:
    with pytest.raises(ProtocolError):
        make_commit(keypair(3), nonce="nothex")


def test_reveal_matches_commit() -> None:
    miner = keypair(4)
    commit = make_commit_with_memory(miner)
    reveal = build_reveal(
        commit_record=commit,
        probability_bp=7200,
        reason="reason",
        nonce=_NONCES[(miner.ss58_address, commit["id"])],
        created_at=moment("2026-12-12T12:30:00Z"),
        miner_hotkey=miner.ss58_address,
        keypair=miner,
    )
    verify_reveal(commit_record=commit, reveal_record=reveal, question=QUESTION)


def make_commit_with_memory(miner: Keypair, created_at: str = "2026-12-10T12:00:00Z"):
    """The nonce is private to the miner, so keep it next to the commit for tests."""
    nonce = new_nonce()
    record = build_commit(
        question=QUESTION,
        miner_hotkey=miner.ss58_address,
        probability_bp=7200,
        reason="reason",
        nonce=nonce,
        created_at=moment(created_at),
        keypair=miner,
    )
    _NONCES[(miner.ss58_address, record["id"])] = nonce
    return record


_NONCES: dict[tuple[str, str], str] = {}


def test_reveal_rejects_wrong_probability() -> None:
    miner = keypair(5)
    commit = make_commit_with_memory(miner)
    reveal = build_reveal(
        commit_record=commit,
        probability_bp=7300,
        reason="reason",
        nonce=_NONCES[(miner.ss58_address, commit["id"])],
        created_at=moment("2026-12-12T12:30:00Z"),
        miner_hotkey=miner.ss58_address,
        keypair=miner,
    )
    with pytest.raises(ProtocolError):
        verify_reveal(commit_record=commit, reveal_record=reveal, question=QUESTION)


def test_reveal_rejects_late_reveal() -> None:
    miner = keypair(6)
    commit = make_commit_with_memory(miner)
    reveal = build_reveal(
        commit_record=commit,
        probability_bp=7200,
        reason="reason",
        nonce=_NONCES[(miner.ss58_address, commit["id"])],
        created_at=moment("2026-12-12T18:00:00Z"),
        miner_hotkey=miner.ss58_address,
        keypair=miner,
    )
    with pytest.raises(ProtocolError) as error:
        verify_reveal(commit_record=commit, reveal_record=reveal, question=QUESTION)
    assert error.value.code == "not_revealed"


def test_reveal_from_other_hotkey_is_rejected() -> None:
    miner = keypair(7)
    other = keypair(8)
    commit = make_commit_with_memory(miner)
    reveal = build_reveal(
        commit_record=commit,
        probability_bp=7200,
        reason="reason",
        nonce=_NONCES[(miner.ss58_address, commit["id"])],
        created_at=moment("2026-12-12T12:30:00Z"),
        miner_hotkey=other.ss58_address,
        keypair=other,
    )
    with pytest.raises(ProtocolError):
        verify_reveal(commit_record=commit, reveal_record=reveal, question=QUESTION)


def test_verify_reveal_reads_the_source_chain_fallback() -> None:
    """A registry question may declare its domain only in resolution_source."""
    miner = keypair(10)
    commit = make_commit_with_memory(miner)
    reveal = build_reveal(
        commit_record=commit,
        probability_bp=7200,
        reason="reason",
        nonce=_NONCES[(miner.ss58_address, commit["id"])],
        created_at=moment("2026-12-12T12:30:00Z"),
        miner_hotkey=miner.ss58_address,
        keypair=miner,
    )
    raw = {key: value for key, value in QUESTION.items() if key != "chain_id"}
    raw["resolution_source"] = {"kind": "chain", "chain_id": "test"}
    verify_reveal(commit_record=commit, reveal_record=reveal, question=raw)

    foreign = {**QUESTION, "chain_id": "mainnet"}
    with pytest.raises(ProtocolError, match="another chain"):
        verify_reveal(commit_record=commit, reveal_record=reveal, question=foreign)


def test_question_domain_is_one_rule_for_chain_and_exchange_questions() -> None:
    chain = {key: value for key, value in QUESTION.items() if key != "chain_id"}
    chain["resolution_source"] = {"kind": "chain", "chain_id": "test"}
    assert question_domain(chain) == "test"
    assert question_domain({**chain, "chain_id": "test"}) == "test"

    with pytest.raises(ProtocolError) as mismatch:
        question_domain({**chain, "chain_id": "mainnet"})
    assert mismatch.value.code == "invalid_question"

    exchange = {
        "resolution_source": {
            "kind": "exchange",
            "exchange": "gateio",
            "pair": "TAO_USDT",
        }
    }
    with pytest.raises(ProtocolError, match=r"refusing to sign \(exchange source\)"):
        question_domain(exchange)


def test_check_windows_enforces_ordering() -> None:
    check_windows(QUESTION)
    broken = dict(QUESTION, reveal_ends_at=QUESTION["closes_at"])
    with pytest.raises(ProtocolError):
        check_windows(broken)


def test_seal_is_deterministic_for_same_body() -> None:
    miner = keypair(9)
    body = {
        "type": "commit",
        "schema": 2,
        "question_id": QUESTION["id"],
        "chain_id": "test",
        "created_at": "2026-12-10T12:00:00Z",
        "miner_hotkey": miner.ss58_address,
        "payload": {"x": 1},
    }
    first = seal(body, miner)
    second = seal(body, miner)
    assert first["id"] == second["id"]
    verify_record(first)
