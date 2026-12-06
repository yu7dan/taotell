from __future__ import annotations

from datetime import timedelta

from helpers import (
    HOTKEY_A,
    HOTKEY_B,
    MINER_A,
    MINER_B,
    NONCE,
    OPERATOR,
    REASON_A,
    chain_question,
    new_store,
    snapshot_copy,
)

from taotell.mechanism.aggregate import consensus
from taotell.mechanism.eligibility import annotate, eligibility
from taotell.mechanism.records import score_question
from taotell.mechanism.resolution import finalize, resolve
from taotell.mechanism.submission import commit, reveal


def _round_question(suffix: str, closes: str, reveal_ends: str, resolves: str):
    return chain_question(
        id=f"sn64-round{suffix}-20261205",
        closes_at=closes,
        reveal_ends_at=reveal_ends,
        resolves_at=resolves,
        resolution_anchor={
            "kind": "block_time",
            "chain_id": "mainnet",
            "at": resolves,
            "selection": "first_block_at_or_after",
        },
    )


def _settle(store, question, snapshot):
    resolve(store, question, snapshot, OPERATOR, now=question["resolves_at"], dispute_window=timedelta(0))
    finalize(store, question["id"], OPERATOR, now=question["resolves_at"])


def test_missing_reveal_penalizes_only_the_next_round(tmp_path):
    store = new_store(tmp_path)
    snapshot = snapshot_copy(tmp_path, lambda state: state.update(captured_at="2026-12-05T23:00:00Z"))
    round1 = _round_question("1", "2026-12-05T22:00:00Z", "2026-12-05T22:05:00Z", "2026-12-05T22:10:00Z")
    round2 = _round_question("2", "2026-12-05T22:20:00Z", "2026-12-05T22:25:00Z", "2026-12-05T22:30:00Z")
    round3 = _round_question("3", "2026-12-05T22:40:00Z", "2026-12-05T22:45:00Z", "2026-12-05T22:50:00Z")
    for question in (round1, round2, round3):
        store.save_question(question)

    # Miner A commits to round 1 but never reveals. Miner B reveals normally.
    commit(store, round1, MINER_A, 3000, REASON_A, NONCE, now="2026-12-05T21:30:00Z")
    commit_b1 = commit(store, round1, MINER_B, 7000, REASON_A, NONCE, now="2026-12-05T21:31:00Z")
    reveal(store, round1, MINER_B, commit_b1["submission_id"], 7000, REASON_A, NONCE, now="2026-12-05T22:01:00Z")

    # Both miners act normally in rounds 2 and 3.
    for question, commit_now, reveal_now in (
        (round2, "2026-12-05T22:10:00Z", "2026-12-05T22:21:00Z"),
        (round3, "2026-12-05T22:30:00Z", "2026-12-05T22:41:00Z"),
    ):
        for keypair, probability in ((MINER_A, 3000), (MINER_B, 7000)):
            record = commit(store, question, keypair, probability, REASON_A, NONCE, now=commit_now)
            reveal(store, question, keypair, record["submission_id"], probability, REASON_A, NONCE, now=reveal_now)

    eligible_q2, audit_q2 = eligibility(store, round2, HOTKEY_A)
    assert eligible_q2 is False
    assert audit_q2["cooldown"] is True
    assert audit_q2["previous_round"] == "2026-12-05T22:00:00Z"
    assert audit_q2["question_id"] == round1["id"]

    eligible_q3, audit_q3 = eligibility(store, round3, HOTKEY_A)
    assert eligible_q3 is True
    assert audit_q3["cooldown"] is False

    for question in (round1, round2, round3):
        _settle(store, question, snapshot)

    scores1 = score_question(store, round1["id"], OPERATOR, now=round1["resolves_at"])
    assert {row["miner_hotkey"] for row in scores1["scores"]} == {HOTKEY_B}

    scores2 = score_question(store, round2["id"], OPERATOR, now=round2["resolves_at"])
    assert {row["miner_hotkey"] for row in scores2["scores"]} == {HOTKEY_B}
    assert [row["miner_hotkey"] for row in scores2["excluded"]] == [HOTKEY_A]
    assert scores2["excluded"][0]["eligibility"]["reason"] == "missed_reveal"

    scores3 = score_question(store, round3["id"], OPERATOR, now=round3["resolves_at"])
    assert {row["miner_hotkey"] for row in scores3["scores"]} == {HOTKEY_A, HOTKEY_B}
    assert scores3["excluded"] == []

    rows = [
        {"miner_hotkey": HOTKEY_A, "probability_bp": 3000, "stake_rao": 0},
        {"miner_hotkey": HOTKEY_B, "probability_bp": 7000, "stake_rao": 0},
    ]
    view = consensus(round2["id"], annotate(store, round2, rows))
    assert view["n"] == 1 and view["median_bp"] == 7000
