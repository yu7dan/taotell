"""The board's consensus is the mechanism's consensus, adapted only at the edge."""

from __future__ import annotations

from taotell.api import Dataset, handle, views
from taotell.api.consensus import BASIS_POINTS, consensus_bp, display_consensus
from taotell.mechanism.aggregate import consensus as mechanism_consensus

from .conftest import CHAIN_QUESTION, PRICE_QUESTION


def submissions(probabilities_bp, stakes_tao):
    return [
        {
            "miner_hotkey": f"5Miner{index}",
            "probability_bp": probability,
            "stake_rao": int(stake * 1_000_000_000),
            "valid": True,
        }
        for index, (probability, stake) in enumerate(zip(probabilities_bp, stakes_tao, strict=True))
    ]


def mechanism_rows(rows):
    return [
        {
            "miner_hotkey": row["miner_hotkey"],
            "probability_bp": row["probability_bp"],
            "stake_rao": row["stake_rao"],
            "eligible": row["valid"],
        }
        for row in rows
    ]


def test_adapter_is_the_mechanism_output_unchanged() -> None:
    rows = submissions([2000, 3000, 4000, 5000, 9000], [1, 1, 1, 1, 100])
    assert consensus_bp("q1", rows) == mechanism_consensus("q1", mechanism_rows(rows))


def test_fewer_than_five_stakes_is_unweighted_and_integers_stay_integers() -> None:
    rows = submissions([5500, 7200, 9000], [12.5, 12.5, 12.5])
    aggregate = consensus_bp("q1", rows)
    assert aggregate["stake_mode"] == "unweighted"
    assert aggregate["median_bp"] == 7200  # integer basis points, not a float
    assert aggregate["cap_tao"] is None
    assert aggregate["total_stake_rao"] == 0

    display = display_consensus(aggregate)
    assert display["median"] == 0.72
    assert display["p25"] == 0.55
    assert display["p75"] == 0.9
    assert display["iqr"] == 0.35
    assert display["stake_mode"] == "unweighted"


def test_weighted_mode_caps_one_whale() -> None:
    rows = submissions([2000, 3000, 4000, 5000, 9000], [1, 1, 1, 1, 100])
    aggregate = consensus_bp("q1", rows)
    assert aggregate["stake_mode"] == "stake"
    # cap = max(1 TAO, 3 * median stake) = 3 TAO; the whale's 3 TAO is the floor
    assert aggregate["cap_tao"] == "3"
    assert aggregate["median_bp"] == 5000
    assert aggregate["total_stake_rao"] == 7 * 1_000_000_000

    display = display_consensus(aggregate)
    assert display["median"] == 0.5
    assert display["cap_tao"] == 3.0
    assert display["total_stake_tao"] == 7.0
    assert display["stake_mode"] == "stake"


def test_display_fractions_use_basis_points() -> None:
    display = display_consensus(
        {
            "question_id": "q",
            "n": 2,
            "median_bp": 6543,
            "mean_bp": 6001,
            "p25_bp": 4000,
            "p75_bp": 8000,
            "stake_mode": "unweighted",
            "cap_tao": None,
            "total_stake_rao": 0,
        }
    )
    assert display["median"] == 6543 / BASIS_POINTS
    assert display["mean"] == 0.6001
    assert display["iqr"] == 0.4


def test_board_question_and_api_report_the_same_number(settled_dataset: Dataset) -> None:
    chain_id = CHAIN_QUESTION["id"]
    board_row = next(row for row in views.board(settled_dataset)["rows"] if row["id"] == chain_id)
    question = views.question_view(settled_dataset, chain_id)
    _, payload = handle(settled_dataset, "GET", f"/questions/{chain_id}/consensus")
    api = payload["data"]
    assert board_row["consensus"] == question["consensus"]["median"] == api["median"] == 0.72
    assert board_row["participants"] == question["consensus"]["n"] == api["n"] == 3

    price_id = PRICE_QUESTION["id"]
    price_board = next(row for row in views.board(settled_dataset)["rows"] if row["id"] == price_id)
    price_question = views.question_view(settled_dataset, price_id)
    _, price_payload = handle(settled_dataset, "GET", f"/questions/{price_id}/consensus")
    assert price_board["consensus"] == price_question["consensus"]["median"] == price_payload["data"]["median"] == 0.35


def test_unrevealed_commits_do_not_move_the_median(settled_dataset: Dataset) -> None:
    # the fixture has a fourth commit that never revealed
    view = views.question_view(settled_dataset, CHAIN_QUESTION["id"])
    assert view["forecasts_total"] == 4
    assert view["consensus"]["n"] == 3
    assert view["unrevealed_total"] == 1


def test_no_submissions_is_empty_not_zero() -> None:
    aggregate = consensus_bp("q1", [])
    assert aggregate["n"] == 0
    assert aggregate["median_bp"] is None
    display = display_consensus(aggregate)
    assert display["median"] is None
    assert display["n"] == 0


def test_adapter_honors_mechanism_eligibility_flag() -> None:
    rows = submissions([1000, 7000], [1, 1])
    rows[0]["eligible"] = False
    aggregate = consensus_bp("q1", rows)
    assert aggregate["n"] == 1
    assert aggregate["median_bp"] == 7000


def test_cooldown_hotkey_is_excluded_from_board_and_api_consensus(tmp_path) -> None:
    from .conftest import (
        CHAIN_QUESTION,
        HOTKEY_A,
        HOTKEY_B,
        commit_record,
        reveal_record,
        write_json,
    )

    root = tmp_path / "data"
    round1 = {
        **CHAIN_QUESTION,
        "id": "sn140-round1-20261219",
        "closes_at": "2026-12-19T12:00:00Z",
        "reveal_ends_at": "2026-12-19T12:10:00Z",
        "resolves_at": "2026-12-19T14:00:00Z",
    }
    round2 = {
        **CHAIN_QUESTION,
        "id": "sn140-round2-20261219",
        "closes_at": "2026-12-19T12:20:00Z",
        "reveal_ends_at": "2026-12-19T12:30:00Z",
        "resolves_at": "2026-12-19T15:00:00Z",
    }
    for question in (round1, round2):
        write_json(root / "questions" / f"{question['id']}.json", question)

    r1 = round1["id"]
    r2 = round2["id"]
    # Round 1: HOTKEY_A commits and never reveals; HOTKEY_B reveals.
    a1 = commit_record(r1, HOTKEY_A, submission_id="a1", created_at="2026-12-19T11:00:00Z")
    b1 = commit_record(r1, HOTKEY_B, submission_id="b1", created_at="2026-12-19T11:01:00Z")
    b1_reveal = reveal_record(
        r1, HOTKEY_B, submission_id="b1", probability_bp=7000, created_at="2026-12-19T12:05:00Z"
    )
    # Round 2: both reveal, but HOTKEY_A is cooled out of this round.
    a2 = commit_record(r2, HOTKEY_A, submission_id="a2", created_at="2026-12-19T11:30:00Z")
    a2_reveal = reveal_record(
        r2, HOTKEY_A, submission_id="a2", probability_bp=1000, created_at="2026-12-19T12:25:00Z"
    )
    b2 = commit_record(r2, HOTKEY_B, submission_id="b2", created_at="2026-12-19T11:31:00Z")
    b2_reveal = reveal_record(
        r2, HOTKEY_B, submission_id="b2", probability_bp=7000, created_at="2026-12-19T12:25:00Z"
    )
    for record in (a1, b1, b1_reveal, a2, a2_reveal, b2, b2_reveal):
        digest = record["id"].split(":", 1)[1]
        write_json(root / "records" / record["question_id"] / f"{digest}.json", record)

    dataset = Dataset.load(root, now="2026-12-19T13:00:00Z")
    view = views.question_view(dataset, r2)
    assert view["revealed_total"] == 2
    assert view["eligible_revealed_total"] == 1
    assert view["consensus"]["n"] == 1
    assert view["consensus"]["median"] == 0.70
    board_row = next(row for row in views.board(dataset)["rows"] if row["id"] == r2)
    assert board_row["participants"] == 1
    assert board_row["consensus"] == 0.70
    _, payload = handle(dataset, "GET", f"/questions/{r2}/consensus")
    assert payload["data"]["n"] == 1
    assert payload["data"]["median"] == 0.70
