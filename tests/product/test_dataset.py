"""The dataset reader must reflect the files and nothing else."""

from __future__ import annotations

import json
from pathlib import Path

from taotell.api import Dataset

from .conftest import (
    CHAIN_QUESTION,
    HOTKEY_A,
    HOTKEY_D,
    OBSERVED_AT,
    PRICE_QUESTION,
    REPO_ROOT,
    build_settled,
    resolution_record,
    score_record,
    write_json,
)


def test_empty_store_is_empty(empty_dataset: Dataset) -> None:
    assert empty_dataset.questions == {}
    assert empty_dataset.question_ids() == []
    assert empty_dataset.settled() == []
    assert empty_dataset.miners() == []
    assert empty_dataset.updated_at() is None
    assert empty_dataset.problems == []


def test_missing_directory_is_not_an_error(tmp_path: Path) -> None:
    dataset = Dataset.load(tmp_path / "does-not-exist")
    assert dataset.questions == {}
    assert dataset.problems == []


def test_questions_sorted_by_close_time(settled_dataset: Dataset) -> None:
    assert settled_dataset.question_ids() == [CHAIN_QUESTION["id"], PRICE_QUESTION["id"]]


def test_commit_reveal_pairing(settled_dataset: Dataset) -> None:
    chain_id = CHAIN_QUESTION["id"]
    forecasts = settled_dataset.forecasts(chain_id)
    assert len(forecasts) == 4
    revealed = settled_dataset.revealed(chain_id)
    assert len(revealed) == 3
    probabilities = sorted(row["probability"] for row in revealed)
    assert probabilities == [0.55, 0.72, 0.9]

    unrevealed = [row for row in forecasts if not row["valid"]]
    assert [row["miner_hotkey"] for row in unrevealed] == [HOTKEY_D]
    assert unrevealed[0]["probability"] is None


def test_stake_is_rao_converted_to_tao(settled_dataset: Dataset) -> None:
    chain_id = CHAIN_QUESTION["id"]
    revealed = settled_dataset.revealed(chain_id)
    assert all(row["stake_tao"] == 12.5 for row in revealed)


def test_resolution_and_scores(settled_dataset: Dataset) -> None:
    chain_id = CHAIN_QUESTION["id"]
    resolution = settled_dataset.resolutions[chain_id]
    assert resolution["outcome"] == 1
    assert resolution["void"] is False
    assert resolution["observed"] == {"raw": "312", "value": 312}
    assert resolution["finalized_at"] == "2026-12-21T00:06:00Z"

    scores = {row["miner_hotkey"]: row for row in settled_dataset.scores[chain_id]}
    assert len(scores) == 3
    assert scores[HOTKEY_A]["probability"] == 0.72
    assert scores[HOTKEY_A]["brier"] == 0.0784
    assert scores[HOTKEY_A]["score"] == 0.9216
    assert scores[HOTKEY_A]["stake_tao"] == 12.5


def test_settled_requires_finalized_resolution(settled_dataset: Dataset) -> None:
    assert settled_dataset.settled() == [CHAIN_QUESTION["id"]]


def test_updated_at_is_newest_record(settled_dataset: Dataset) -> None:
    assert settled_dataset.updated_at() == "2026-12-24T12:20:00Z"


def test_corrupt_files_are_reported_not_raised(settled_data: Path) -> None:
    (settled_data / "questions" / "broken.json").write_text("{not json", encoding="utf-8")
    stray = {"type": "commit", "id": "sha256:" + "0" * 64, "question_id": "other", "created_at": "x"}
    write_json(settled_data / "records" / CHAIN_QUESTION["id"] / "stray.json", stray)
    dataset = Dataset.load(settled_data)
    assert len(dataset.questions) == 2
    assert any("broken.json" in problem for problem in dataset.problems)
    assert any("question_id does not match" in problem for problem in dataset.problems)


def test_normalized_submission_keeps_receipt_fields(settled_dataset: Dataset) -> None:
    """The merged row carries the commit handle and the reveal nonce.

    Both are receipt fields (contract §2/§3): M3 shows them so a miner can
    reveal later, and the exporter must not have to re-read raw records.
    """
    for question_id, submission_id in (
        (CHAIN_QUESTION["id"], "sid-a"),
        (PRICE_QUESTION["id"], "sid-pa"),
    ):
        rows = {row["miner_hotkey"]: row for row in settled_dataset.forecasts(question_id)}
        assert rows[HOTKEY_A]["submission_id"] == submission_id
        assert rows[HOTKEY_A]["nonce"] == "a1b2c3d4e5f60718"
    # A commit with no reveal keeps its handle; the nonce stays unknown rather
    # than being invented from the commit hash.
    unrevealed = next(
        row for row in settled_dataset.forecasts(CHAIN_QUESTION["id"]) if row["miner_hotkey"] == HOTKEY_D
    )
    assert unrevealed["submission_id"] == "sid-d"
    assert unrevealed["nonce"] is None


def test_finalized_record_wins_over_its_own_proposal(tmp_path: Path) -> None:
    """A finalize record reuses the proposal's ``proposed_at``."""
    root = tmp_path / "data"
    question_id = CHAIN_QUESTION["id"]
    write_json(root / "questions" / f"{question_id}.json", CHAIN_QUESTION)

    finalized = resolution_record(question_id, outcome=1, observed="312")
    proposed = {
        **finalized,
        "id": "sha256:" + "55" * 32,
        "status": "proposed",
        "finalized_at": None,
        "supersedes": None,
    }
    for record in (proposed, finalized):
        write_json(root / "records" / question_id / f"{record['id'].split(':', 1)[1]}.json", record)

    dataset = Dataset.load(root)
    resolution = dataset.resolutions[question_id]
    assert resolution["status"] == "finalized"
    assert resolution["finalized_at"] == "2026-12-21T00:06:00Z"
    assert dataset.settled() == [question_id]


def test_published_g1_store_resolves_to_its_finalized_record() -> None:
    """The committed G1 store holds proposed *and* finalized records."""
    dataset = Dataset.load(REPO_ROOT / "docs" / "evidence" / "g1" / "data")
    assert dataset.problems == []
    question_id = "g1-netuid674-uids-20261206T053722Z"
    resolution = dataset.resolutions[question_id]
    assert resolution["raw"]["id"] == (
        "sha256:a7cc8e86a0f9bb8425b3e1bf6adc3cbbc308302f8ada1bdcb84346802233e927"
    )
    assert resolution["status"] == "finalized"
    assert resolution["finalized_at"] == "2026-12-06T05:56:01.87255Z"
    assert resolution["outcome"] == 1
    assert dataset.settled() == [question_id]


def test_submission_artifact_used_when_no_commit_records(tmp_path: Path) -> None:
    root = tmp_path / "data"
    write_json(root / "questions" / f"{CHAIN_QUESTION['id']}.json", CHAIN_QUESTION)
    artifact = {
        "question_id": CHAIN_QUESTION["id"],
        "miner_hotkey": HOTKEY_A,
        "probability": 0.02,
        "stake": 3.0,
        "valid": True,
        "committed_at": "2026-12-15T00:00:00Z",
        "commit": "sha256:" + "33" * 32,
    }
    write_json(root / "submissions" / CHAIN_QUESTION["id"] / f"{HOTKEY_A}.json", artifact)
    dataset = Dataset.load(root)
    revealed = dataset.revealed(CHAIN_QUESTION["id"])
    assert len(revealed) == 1
    assert revealed[0]["probability"] == 0.02
    assert revealed[0]["stake_tao"] == 3.0


def test_sealed_question_artifact_is_accepted(settled_data: Path, tmp_path: Path) -> None:
    """Mechanism seals artifacts with an extra ``sha256`` key; the reader ignores it."""
    raw = json.loads((settled_data / "questions" / f"{CHAIN_QUESTION['id']}.json").read_text())
    raw["sha256"] = "sha256:" + "44" * 32
    write_json(settled_data / "questions" / f"{CHAIN_QUESTION['id']}.json", raw)
    dataset = Dataset.load(settled_data)
    view = dataset.questions[CHAIN_QUESTION["id"]]
    assert "sha256" not in view["raw"] or view["raw"]["sha256"]
    from taotell.api import views

    assert "sha256" not in views.question_view(dataset, CHAIN_QUESTION["id"])["question"]


def test_superseded_score_is_not_a_second_forecast(tmp_path: Path) -> None:
    """A rescored question reissues its rows; only the leaf counts (P1).

    The validator appends a score with ``weight_bp`` 0 when it finalizes a
    question and reissues the same row with the real weight once the weight
    vector is computed, naming the earlier record in ``supersedes``. Counting
    every revision made the rehearsal store export "Scored forecasts 62" for 31
    revealed forecasts and gave each miner ``n = 22`` for eleven questions, so
    the board keeps exactly one leaf score per (question, miner).
    """
    from taotell.api import views

    root = build_settled(tmp_path / "data")
    question_id = CHAIN_QUESTION["id"]
    original = json.loads((root / "scores" / question_id / f"{HOTKEY_A}.json").read_text())
    reissue = score_record(
        question_id,
        HOTKEY_A,
        probability_bp=7200,
        outcome=1,
        stake_rao="12500000000",
        computed_at="2026-12-21T00:09:00Z",
        weight_bp=5000,
        supersedes=original["id"],
    )
    # The validator appends both revisions to the record store, as the rehearsal
    # store did: one row with weight_bp 0, then the reissue naming it.
    for record in (original, reissue):
        write_json(root / "records" / question_id / f"{record['id'].split(':', 1)[1]}.json", record)

    dataset = Dataset.load(root, now=OBSERVED_AT)
    rows = dataset.scores[question_id]
    assert len(rows) == 3, "three miners, one leaf row each"
    assert len(rows) == len(dataset.revealed(question_id)), "revealed == scored"
    by_miner = {row["miner_hotkey"]: row for row in rows}
    assert by_miner[HOTKEY_A]["weight"] == 0.5
    assert by_miner[HOTKEY_A]["computed_at"] == "2026-12-21T00:09:00Z"

    track = views.track_record(dataset, now=OBSERVED_AT)
    assert track["scores"] == 3
    leaderboard = {row["miner_hotkey"]: row for row in track["leaderboard"]}
    assert leaderboard[HOTKEY_A]["n"] == 1
    assert leaderboard[HOTKEY_A]["mean_brier"] == 0.0784
    assert track["per_question"][0]["n"] == 3
