"""Lifecycle status is derived from the clock, never copied from the file's `draft`."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from taotell.api import Dataset, handle, render, views

from .conftest import write_json

NOW = "2026-12-19T13:00:00Z"

def plain(markup: str) -> str:
    """Markup with tags stripped, for asserting on human-readable text."""
    return re.sub(r"<[^>]+>", "", markup)



def question_payload(
    question_id: str,
    *,
    opens_at: str,
    closes_at: str,
    reveal_ends_at: str,
    resolves_at: str,
    status: str = "draft",
) -> dict:
    return {
        "id": question_id,
        "schema": 2,
        "title": f"Question {question_id}",
        "category": "subnet-growth",
        "opens_at": opens_at,
        "closes_at": closes_at,
        "reveal_ends_at": reveal_ends_at,
        "resolves_at": resolves_at,
        "resolution_source": {
            "kind": "chain",
            "chain_id": "mainnet",
            "pallet": "SubtensorModule",
            "item": "SubnetworkN",
            "netuid": 42,
        },
        "resolution_anchor": {
            "kind": "block_time",
            "chain_id": "mainnet",
            "at": resolves_at,
            "selection": "first_block_at_or_after",
        },
        "resolution_rule": {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 450},
        "void_conditions": [{"kind": "netuid_missing", "netuid": 42, "at": "anchor"}],
        "status": status,
    }


def resolution_payload(question_id: str, *, void: bool = False) -> dict:
    return {
        "type": "resolution",
        "schema": 2,
        "id": f"sha256:{'a' * 64}",
        "question_id": question_id,
        "anchor": {"chain_id": "mainnet", "block_number": 9659014, "block_hash": "0x" + "ab" * 32},
        "source_snapshot": {"path": "data/snapshots/x.json", "sha256": "sha256:" + "cd" * 32},
        "observed": {"raw": "461", "value": 461},
        "outcome": None if void else 1,
        "void": void,
        "void_reason": "netuid_missing: netuid 42 is missing" if void else None,
        "status": "finalized",
        "proposed_at": "2026-12-20T00:05:00Z",
        "dispute_window_ends_at": "2026-12-21T00:05:00Z",
        "finalized_at": "2026-12-21T00:06:00Z",
        "attestations": [],
    }


def build_status_store(root: Path) -> Path:
    """One question per lifecycle state, all still stored with `status: draft`."""
    windows = {
        "scheduled": ("2026-12-20T00:00:00Z", "2026-12-21T00:00:00Z", "2026-12-22T00:00:00Z", "2026-12-23T00:00:00Z"),
        "open": ("2026-12-18T00:00:00Z", "2026-12-20T00:00:00Z", "2026-12-21T00:00:00Z", "2026-12-22T00:00:00Z"),
        "locked": ("2026-12-15T00:00:00Z", "2026-12-19T12:00:00Z", "2026-12-19T18:00:00Z", "2026-12-20T00:00:00Z"),
        "resolving": ("2026-12-14T00:00:00Z", "2026-12-18T12:00:00Z", "2026-12-18T18:00:00Z", "2026-12-20T00:00:00Z"),
        "awaiting": ("2026-12-10T00:00:00Z", "2026-12-11T12:00:00Z", "2026-12-11T18:00:00Z", "2026-12-13T00:00:00Z"),
        "resolved": ("2026-12-14T00:00:00Z", "2026-12-19T12:00:00Z", "2026-12-19T18:00:00Z", "2026-12-20T00:00:00Z"),
        "void": ("2026-12-14T00:00:00Z", "2026-12-19T12:00:00Z", "2026-12-19T18:00:00Z", "2026-12-20T00:00:00Z"),
    }
    for name, (opens, closes, reveal, resolves) in windows.items():
        payload = question_payload(
            f"{name}-20261224",
            opens_at=opens,
            closes_at=closes,
            reveal_ends_at=reveal,
            resolves_at=resolves,
        )
        write_json(root / "questions" / f"{payload['id']}.json", payload)
        if name in ("resolved", "void"):
            resolution = resolution_payload(payload["id"], void=name == "void")
            write_json(root / "resolutions" / payload["id"] / f"{resolution['id'].split(':', 1)[1]}.json", resolution)
    return root


@pytest.fixture
def status_dataset(tmp_path: Path) -> Dataset:
    return Dataset.load(build_status_store(tmp_path / "data"), now=NOW)


def test_display_status_covers_every_lifecycle_state(status_dataset: Dataset) -> None:
    statuses = {
        question_id: question["display_status"]
        for question_id, question in status_dataset.questions.items()
    }
    assert statuses == {
        "scheduled-20261224": "scheduled",
        "open-20261224": "open",
        "locked-20261224": "locked",
        "resolving-20261224": "resolving",
        "awaiting-20261224": "awaiting",
        "resolved-20261224": "resolved",
        "void-20261224": "void",
    }


def test_raw_status_is_kept_but_not_displayed(status_dataset: Dataset) -> None:
    for question in status_dataset.questions.values():
        assert question["raw_status"] == "draft"
        assert question["display_status"] != "draft"


def test_status_label_is_the_state_word(status_dataset: Dataset) -> None:
    board = views.board(status_dataset)
    scheduled = next(row for row in board["rows"] if row["id"] == "scheduled-20261224")
    assert scheduled["status"] == "scheduled"
    assert scheduled["status_label"] == "Scheduled"
    assert scheduled["raw_status"] == "draft"
    open_row = next(row for row in board["rows"] if row["id"] == "open-20261224")
    assert open_row["status_label"] == "Open"


def test_board_counts_every_status(status_dataset: Dataset) -> None:
    counts = views.board(status_dataset)["counts"]
    assert counts["questions"] == 7
    for status in ("scheduled", "open", "locked", "resolving", "resolved", "void", "awaiting"):
        assert counts[status] == 1, status
    # resolved + void are the two finalized questions the track record can show
    assert counts["settled"] == 2


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        ("scheduled", "scheduled-20261224"),
        ("open", "open-20261224"),
        ("locked", "locked-20261224"),
        ("resolving", "resolving-20261224"),
        ("resolved", "resolved-20261224"),
        ("void", "void-20261224"),
        ("awaiting", "awaiting-20261224"),
        ("draft", None),  # the file state is not a display state any more
    ],
)
def test_api_status_filter_uses_display_status(status_dataset: Dataset, status: str, expected: str | None) -> None:
    code, payload = handle(status_dataset, "GET", "/questions", f"status={status}")
    assert code == 200
    ids = [row["id"] for row in payload["data"]["questions"]]
    assert ids == ([] if expected is None else [expected])


def test_question_page_shows_the_display_status(status_dataset: Dataset) -> None:
    view = views.question_view(status_dataset, "scheduled-20261224")
    assert view["status"] == "scheduled"
    assert view["status_label"] == "Scheduled"
    assert view["raw_status"] == "draft"
    html = render.render_question(view, generated=NOW)
    assert "status-scheduled" in html
    assert "Scheduled" in html
    # a scheduled question shows the pre-open panel instead of an empty number
    assert "Pre-open" in html
    assert 'class="card preopen"' in html


def test_timeline_follows_display_status(status_dataset: Dataset) -> None:
    scheduled = {step["label"]: step["state"] for step in views.question_view(status_dataset, "scheduled-20261224")["timeline"]}
    assert scheduled["Open"] == "pending"
    locked = {step["label"]: step["state"] for step in views.question_view(status_dataset, "locked-20261224")["timeline"]}
    assert locked["Open"] == "done" and locked["Close"] == "done" and locked["Reveal ends"] == "pending"
    resolving = {step["label"]: step["state"] for step in views.question_view(status_dataset, "resolving-20261224")["timeline"]}
    assert resolving["Reveal ends"] == "done" and resolving["Resolve"] == "active"


def write_wave_question(root: Path, question_id: str, *, opens_at: str, resolves_at: str) -> None:
    payload = question_payload(
        question_id,
        opens_at=opens_at,
        closes_at=opens_at,
        reveal_ends_at=opens_at,
        resolves_at=resolves_at,
    )
    write_json(root / "questions" / f"{payload['id']}.json", payload)


def test_waves_are_grouped_by_opening_instant(tmp_path: Path) -> None:
    root = tmp_path / "data"
    # Wave 1 opens 2026-12-10; one of its questions settles a day after the rest.
    write_wave_question(root, "w1-a-20261213", opens_at="2026-12-10T00:00:00Z", resolves_at="2026-12-13T00:00:00Z")
    write_wave_question(root, "w1-b-20261213", opens_at="2026-12-10T00:00:00Z", resolves_at="2026-12-13T00:00:00Z")
    write_wave_question(root, "w1-c-20261214", opens_at="2026-12-10T00:00:00Z", resolves_at="2026-12-14T00:00:00Z")
    # Wave 2 opens a week later.
    write_wave_question(root, "w2-a-20261220", opens_at="2026-12-17T00:00:00Z", resolves_at="2026-12-20T00:00:00Z")
    write_wave_question(root, "w2-b-20261220", opens_at="2026-12-17T00:00:00Z", resolves_at="2026-12-20T00:00:00Z")

    board = views.board(Dataset.load(root, now=NOW))
    assert board["waves"] == [
        {
            "kind": "tournament",
            "label": "Wave 1",
            "opens_at": "2026-12-10T00:00Z",
            "questions": 3,
            "settles": "2026-12-13",
            "later": [{"date": "2026-12-14", "questions": 1}],
        },
        {
            "kind": "tournament",
            "label": "Wave 2",
            "opens_at": "2026-12-17T00:00Z",
            "questions": 2,
            "settles": "2026-12-20",
            "later": [],
        },
    ]
    html = render.render_board(board, generated=NOW)
    assert html.count('class="wave-group"') == 2
    text = plain(html)
    assert "3 questions · opens 10 Dec 2026, 00:00 UTC · settles 13 Dec 2026 · 1 later on 14 Dec 2026" in text
    assert "2 questions · opens 17 Dec 2026, 00:00 UTC · settles 20 Dec 2026" in text
    # the opening time lives in the wave header, not on every row
    assert ">Opens " not in html


def test_twenty_questions_are_two_waves(tmp_path: Path) -> None:
    """The shipped wave starts 2026-12-17, wave 2 starts 2026-12-24; never one wave."""
    root = tmp_path / "data"
    for index in range(8):
        write_wave_question(root, f"w1-chain-{index}-20261224", opens_at="2026-12-17T00:00:00Z", resolves_at="2026-12-24T00:00:00Z")
    for index in range(2):
        write_wave_question(root, f"w1-price-{index}-20261225", opens_at="2026-12-17T00:00:00Z", resolves_at="2026-12-25T00:05:00Z")
    for index in range(8):
        write_wave_question(root, f"w2-chain-{index}-20261231", opens_at="2026-12-24T00:00:00Z", resolves_at="2026-12-31T00:00:00Z")
    for index in range(2):
        write_wave_question(root, f"w2-price-{index}-20270101", opens_at="2026-12-24T00:00:00Z", resolves_at="2027-01-01T00:05:00Z")

    dataset = Dataset.load(root, now="2026-12-06T00:00:00Z")  # before wave 1 opens
    board = views.board(dataset)
    assert board["counts"]["questions"] == 20
    assert board["counts"]["scheduled"] == 20
    assert board["waves"] == [
        {
            "kind": "tournament",
            "label": "Wave 1",
            "opens_at": "2026-12-17T00:00Z",
            "questions": 10,
            "settles": "2026-12-24",
            "later": [{"date": "2026-12-25", "questions": 2}],
        },
        {
            "kind": "tournament",
            "label": "Wave 2",
            "opens_at": "2026-12-24T00:00Z",
            "questions": 10,
            "settles": "2026-12-31",
            "later": [{"date": "2027-01-01", "questions": 2}],
        },
    ]
    html = render.render_board(board, generated=NOW)
    text = plain(html)
    assert "Next: wave 1 opens 17 Dec 2026, 00:00 UTC · 10 questions" in text
    assert "10 questions · opens 17 Dec 2026, 00:00 UTC · settles 24 Dec 2026 · 2 later on 25 Dec 2026" in text
    assert "10 questions · opens 24 Dec 2026, 00:00 UTC · settles 31 Dec 2026 · 2 later on 1 Jan 2027" in text
    assert html.count('class="wave-group"') == 2
    assert "<dt>Scheduled</dt><dd>20</dd>" in html


def test_official_data_is_twenty_tournament_questions_plus_daily_rounds(tmp_path: Path) -> None:
    from .conftest import copy_official_questions

    # Isolated copy of the tracked registry: the live data/ directory also has
    # untracked settlement records, which would turn these questions resolved.
    root = copy_official_questions(tmp_path / "data")
    dataset = Dataset.load(root, now="2026-12-06T00:00:00Z")  # before wave 1 opens
    assert len(dataset.questions) == 30
    board = views.board(dataset)
    assert board["counts"]["questions"] == 30
    assert board["counts"]["scheduled"] == 30
    assert [
        (wave["kind"], wave["label"], wave["questions"], wave["opens_at"], wave["settles"])
        for wave in board["waves"]
    ] == [
        ("daily", "Daily · 9 Dec 2026", 2, "2026-12-09T00:05Z", "2026-12-09"),
        ("daily", "Daily · 10 Dec 2026", 2, "2026-12-10T00:05Z", "2026-12-10"),
        ("daily", "Daily · 14 Dec 2026", 2, "2026-12-14T00:05Z", "2026-12-14"),
        ("daily", "Daily · 15 Dec 2026", 2, "2026-12-15T00:05Z", "2026-12-15"),
        ("daily", "Daily · 16 Dec 2026", 2, "2026-12-16T00:05Z", "2026-12-16"),
        ("tournament", "Wave 1", 10, "2026-12-17T00:00Z", "2026-12-24"),
        ("tournament", "Wave 2", 10, "2026-12-24T00:00Z", "2026-12-31"),
    ]
    assert board["waves"][6]["later"] == [{"date": "2027-01-01", "questions": 2}]
    # a daily group is never called a wave and never renumbers one
    daily = [wave for wave in board["waves"] if wave["kind"] == "daily"]
    assert daily and all("Wave" not in wave["label"] for wave in daily)
    assert [wave["label"] for wave in board["waves"] if wave["kind"] == "tournament"] == [
        "Wave 1",
        "Wave 2",
    ]


def test_wave_line_is_absent_without_questions(empty_dataset: Dataset) -> None:
    assert views.board(empty_dataset)["waves"] == []
    html = render.render_board(views.board(empty_dataset), generated=NOW)
    assert 'class="wave"' not in html
    assert "Wave 1" not in html


def test_wave_line_skips_a_later_settle_when_all_questions_match(tmp_path: Path) -> None:
    root = tmp_path / "data"
    for index in range(2):
        write_wave_question(root, f"same-day-{index}-20261224", opens_at="2026-12-17T00:00:00Z", resolves_at="2026-12-24T00:00:00Z")
    waves = views.board(Dataset.load(root, now=NOW))["waves"]
    assert len(waves) == 1
    assert waves[0]["settles"] == "2026-12-24"
    assert waves[0]["later"] == []
    html = render.render_board(views.board(Dataset.load(root, now=NOW)), generated=NOW)
    assert "2 questions · settles 24 Dec 2026" in plain(html)
