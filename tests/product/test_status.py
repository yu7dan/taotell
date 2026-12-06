"""Lifecycle status is derived from the clock, never copied from the file's `draft`."""

from __future__ import annotations

from pathlib import Path

import pytest

from taotell.api import Dataset, handle, render, views

from .conftest import write_json

NOW = "2026-12-19T13:00:00Z"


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


def test_scheduled_label_shows_the_open_time(status_dataset: Dataset) -> None:
    board = views.board(status_dataset)
    scheduled = next(row for row in board["rows"] if row["id"] == "scheduled-20261224")
    assert scheduled["status"] == "scheduled"
    assert scheduled["status_label"] == "Opens 2026-12-20T00:00Z"
    assert scheduled["raw_status"] == "draft"
    open_row = next(row for row in board["rows"] if row["id"] == "open-20261224")
    assert open_row["status_label"] == "open"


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
    assert view["status_label"] == "Opens 2026-12-20T00:00Z"
    assert view["raw_status"] == "draft"
    html = render.render_question(view, generated=NOW)
    assert "Opens 2026-12-20T00:00Z" in html
    assert "status-scheduled" in html


def test_timeline_follows_display_status(status_dataset: Dataset) -> None:
    scheduled = {step["label"]: step["state"] for step in views.question_view(status_dataset, "scheduled-20261224")["timeline"]}
    assert scheduled["Open"] == "pending"
    locked = {step["label"]: step["state"] for step in views.question_view(status_dataset, "locked-20261224")["timeline"]}
    assert locked["Open"] == "done" and locked["Close"] == "done" and locked["Reveal ends"] == "pending"
    resolving = {step["label"]: step["state"] for step in views.question_view(status_dataset, "resolving-20261224")["timeline"]}
    assert resolving["Reveal ends"] == "done" and resolving["Resolve"] == "active"


def test_wave_line_is_derived_from_the_questions(status_dataset: Dataset) -> None:
    wave = views.board(status_dataset)["wave"]
    assert wave["label"] == "Wave 1"
    assert wave["opens_at"] == "2026-12-10T00:00Z"  # earliest open in this store
    assert wave["questions"] == 7
    assert wave["settles"] == "2026-12-13"
    assert wave["later"] == [
        {"date": "2026-12-20", "questions": 4},
        {"date": "2026-12-22", "questions": 1},
        {"date": "2026-12-23", "questions": 1},
    ]

    html = render.render_board(views.board(status_dataset), generated=NOW)
    assert 'class="wave"' in html
    assert "Wave 1 opens 2026-12-10T00:00Z" in html
    assert "7 questions" in html


def test_wave_line_is_absent_without_questions(empty_dataset: Dataset) -> None:
    assert views.board(empty_dataset)["wave"] is None
    html = render.render_board(views.board(empty_dataset), generated=NOW)
    assert 'class="wave"' not in html
    assert "Wave 1" not in html


def test_wave_line_skips_a_later_settle_when_all_questions_match(tmp_path: Path) -> None:
    root = tmp_path / "data"
    for index in range(2):
        payload = question_payload(
            f"same-day-{index}-20261224",
            opens_at="2026-12-17T00:00:00Z",
            closes_at="2026-12-23T12:00:00Z",
            reveal_ends_at="2026-12-23T18:00:00Z",
            resolves_at="2026-12-24T00:00:00Z",
        )
        write_json(root / "questions" / f"{payload['id']}.json", payload)
    wave = views.board(Dataset.load(root, now=NOW))["wave"]
    assert wave["settles"] == "2026-12-24"
    assert wave["later"] == []
    html = render.render_board(views.board(Dataset.load(root, now=NOW)), generated=NOW)
    assert "2 questions · settles 2026-12-24" in html
