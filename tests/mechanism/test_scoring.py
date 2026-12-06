from __future__ import annotations

from decimal import Decimal

import pytest

from taotell.mechanism.question import Question
from taotell.mechanism.resolution import evaluate
from taotell.mechanism.scoring import brier, compute_question_scores, effective_stake, score
from taotell.mechanism.submission import new_submission

from helpers import (
    HOTKEY_A,
    HOTKEY_B,
    HOTKEY_C,
    NONCE,
    OPEN_NOW,
    REASON_A,
    SNAPSHOT_PATH,
    chain_question,
    real_snapshot,
)

SNAPSHOT, _ = real_snapshot()
QUESTION = Question.from_dict(chain_question())


def test_brier_and_score_known_values():
    assert brier(0.72, 1) == Decimal("0.0784")
    assert score(0.72, 1) == Decimal("0.9216")
    assert brier(0.72, 0) == Decimal("0.5184")
    assert score(0.5, 0) == Decimal("0.75")
    assert score(0.0, 1) == Decimal("0")
    assert score(1.0, 1) == Decimal("1")
    assert score(0.99, 1) == Decimal("0.9999")


def test_invalid_outcome_and_probability_are_rejected():
    with pytest.raises(ValueError):
        brier(0.5, 2)
    with pytest.raises(ValueError):
        brier(1.5, 1)


def test_effective_stake_is_capped():
    assert effective_stake(1000, 100) == Decimal("100")
    assert effective_stake(12.5, 100) == Decimal("12.5")
    with pytest.raises(ValueError):
        effective_stake(-1, 100)


def resolved_chain_resolution():
    _, outcome, void, note = evaluate(QUESTION.resolution_rule, SNAPSHOT)
    return {
        "question_id": QUESTION.id,
        "resolved_at": "2026-12-05T22:48:30Z",
        "source": {"kind": "snapshot", "path": str(SNAPSHOT_PATH), "sha256": "sha256:x", "captured_at": SNAPSHOT["captured_at"]},
        "observed": 256,
        "outcome": outcome,
        "void": void,
        "note": note,
        "supersedes": None,
    }


def submission(hotkey: str, probability: float, stake: float, *, valid: bool = True, revealed: bool = True):
    item = new_submission(
        QUESTION, hotkey, probability, REASON_A, NONCE, now=OPEN_NOW, commit_block=1, stake=stake
    )
    if revealed:
        item.update(
            probability=probability,
            reason=REASON_A,
            reason_hash="sha256:0",
            nonce=NONCE,
            revealed_at="2026-12-05T22:41:00Z",
        )
    item["valid"] = valid
    return item


def test_scores_match_outcome_and_use_capped_stake_weights():
    resolution = resolved_chain_resolution()
    submissions = [
        submission(HOTKEY_A, 0.72, 1000.0),  # capped to 100
        submission(HOTKEY_B, 0.30, 100.0),
    ]
    payload = compute_question_scores(
        QUESTION, resolution, submissions, computed_at="2026-12-05T22:49:00Z", stake_cap_tao=100.0
    )
    assert payload["outcome"] == 1
    assert payload["summary"]["stake_mode"] == "capped"
    assert [row["miner_hotkey"] for row in payload["scores"]] == [HOTKEY_A, HOTKEY_B]
    by_hotkey = {row["miner_hotkey"]: row for row in payload["scores"]}
    assert by_hotkey[HOTKEY_A]["brier"] == 0.0784
    assert by_hotkey[HOTKEY_A]["score"] == 0.9216
    assert by_hotkey[HOTKEY_B]["brier"] == 0.49
    assert by_hotkey[HOTKEY_A]["weight"] == pytest.approx(0.5)
    assert by_hotkey[HOTKEY_B]["weight"] == pytest.approx(0.5)
    assert payload["summary"]["total_stake_tao"] == 1100.0


def test_void_question_produces_no_scores():
    resolution = {**resolved_chain_resolution(), "void": True, "outcome": None, "observed": None}
    payload = compute_question_scores(
        QUESTION, resolution, [submission(HOTKEY_A, 0.72, 10.0)], computed_at="2026-12-05T22:49:00Z"
    )
    assert payload["scores"] == []
    assert payload["summary"]["stake_mode"] == "void"
    assert payload["summary"]["n_scores"] == 0


def test_unrevealed_or_invalid_submissions_are_excluded():
    resolution = resolved_chain_resolution()
    rows = [
        submission(HOTKEY_A, 0.72, 10.0),
        submission(HOTKEY_B, 0.40, 10.0, revealed=False),
        submission(HOTKEY_C, 0.60, 10.0, valid=False),
    ]
    payload = compute_question_scores(
        QUESTION, resolution, rows, computed_at="2026-12-05T22:49:00Z"
    )
    assert [row["miner_hotkey"] for row in payload["scores"]] == [HOTKEY_A]
    assert payload["summary"]["n_invalid_or_unrevealed"] == 2


def test_zero_stake_falls_back_to_equal_weights_and_says_so():
    resolution = resolved_chain_resolution()
    payload = compute_question_scores(
        QUESTION,
        resolution,
        [submission(HOTKEY_A, 0.72, 0.0), submission(HOTKEY_B, 0.30, 0.0)],
        computed_at="2026-12-05T22:49:00Z",
    )
    assert payload["summary"]["stake_mode"] == "unweighted"
    assert [row["weight"] for row in payload["scores"]] == [0.5, 0.5]


def test_scoring_is_deterministic_across_calls():
    resolution = resolved_chain_resolution()
    rows = [submission(HOTKEY_A, 0.72, 3.3), submission(HOTKEY_B, 0.31, 7.1)]
    first = compute_question_scores(QUESTION, resolution, rows, computed_at="2026-12-05T22:49:00Z")
    second = compute_question_scores(QUESTION, resolution, list(reversed(rows)), computed_at="2026-12-05T22:49:00Z")
    assert first == second


def test_score_rows_carry_the_contract_fields():
    resolution = resolved_chain_resolution()
    payload = compute_question_scores(
        QUESTION, resolution, [submission(HOTKEY_A, 0.72, 10.0)], computed_at="2026-12-05T22:49:00Z"
    )
    assert set(payload["scores"][0]) == {
        "question_id",
        "miner_hotkey",
        "probability",
        "outcome",
        "brier",
        "score",
        "stake",
        "weight",
        "computed_at",
    }
