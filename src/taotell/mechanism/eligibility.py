"""Next-round cooldown (contract §3, mechanism definition).

A *round* is a group of questions with the same ``closes_at``. If a hotkey
committed to a question before ``closes_at`` but had no valid reveal before
``reveal_ends_at``, every submission from that hotkey in the **next round**
(the smallest ``closes_at`` strictly greater than the missed round) is
``eligible=false``: it is not counted in consensus and produces no score. The
round after that is clean again.

Eligibility is computed from the signed Commit/Reveal records, never from a
mutable flag, so a reviewer can reproduce it.
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from taotell.subnet.canonical import parse_utc

from .store import Store, read_json, unseal


def _question_document(raw: dict[str, Any]) -> dict[str, Any]:
    return unseal(raw) if "sha256" in raw else raw


def all_questions(store: Store) -> list[dict[str, Any]]:
    questions: list[dict[str, Any]] = []
    directory = store.root / "questions"
    if not directory.exists():
        return questions
    for path in sorted(directory.glob("*.json")):
        document = _read_question_for_rounds(path)
        if document is None:
            continue
        if document.get("schema") == 2 and document.get("closes_at") and document.get("reveal_ends_at"):
            questions.append(document)
    return questions


def _read_question_for_rounds(path: Path) -> dict[str, Any] | None:
    """Read one question for round grouping; unreadable/tampered files are skipped."""
    try:
        raw = read_json(path)
        if not isinstance(raw, dict):
            return None
        return _question_document(raw)
    except Exception:  # noqa: BLE001 - one bad file must not break other rounds
        return None


def rounds(store: Store) -> dict[datetime, list[dict[str, Any]]]:
    grouped: dict[datetime, list[dict[str, Any]]] = {}
    for question in all_questions(store):
        grouped.setdefault(parse_utc(question["closes_at"]), []).append(question)
    return dict(sorted(grouped.items()))


def next_round(store: Store, closes_at: datetime) -> datetime | None:
    later = [moment for moment in rounds(store) if moment > closes_at]
    return min(later) if later else None


def previous_round(store: Store, closes_at: datetime) -> datetime | None:
    earlier = [moment for moment in rounds(store) if moment < closes_at]
    return max(earlier) if earlier else None


def _latest_commit_before_close(
    store: Store, question: dict[str, Any], hotkey: str
) -> dict[str, Any] | None:
    closes = parse_utc(question["closes_at"])
    commits = [
        record
        for record in store.records.records(question["id"], {"commit"})
        if record.get("miner_hotkey") == hotkey and parse_utc(record["created_at"]) < closes
    ]
    if not commits:
        return None
    return max(commits, key=lambda record: (int(record["version"]), record["created_at"]))


def _has_valid_reveal(store: Store, question: dict[str, Any], commit: dict[str, Any]) -> bool:
    reveal = store.records.reveal_for_submission(question["id"], commit["submission_id"])
    if reveal is None:
        return False
    return parse_utc(reveal["created_at"]) < parse_utc(question["reveal_ends_at"])


def missed_reveals(store: Store, closes_at: datetime) -> dict[str, dict[str, Any]]:
    """Hotkeys that missed a reveal in the round closing at ``closes_at``."""
    missed: dict[str, dict[str, Any]] = {}
    for question in rounds(store).get(closes_at, []):
        commits = store.records.records(question["id"], {"commit"})
        hotkeys = {record["miner_hotkey"] for record in commits}
        for hotkey in hotkeys:
            commit = _latest_commit_before_close(store, question, hotkey)
            if commit is None or _has_valid_reveal(store, question, commit):
                continue
            missed.setdefault(
                hotkey,
                {
                    "reason": "missed_reveal",
                    "missed_round": question["closes_at"],
                    "question_id": question["id"],
                    "submission_id": commit["submission_id"],
                },
            )
    return missed


def eligibility(store: Store, question: dict[str, Any], hotkey: str) -> tuple[bool, dict[str, Any]]:
    """Return ``(eligible, audit)`` for one hotkey on one question."""
    closes = parse_utc(question["closes_at"])
    previous = previous_round(store, closes)
    if previous is None or next_round(store, previous) != closes:
        return True, {"round": question["closes_at"], "previous_round": None, "cooldown": False}
    missed = missed_reveals(store, previous)
    if hotkey not in missed:
        return True, {"round": question["closes_at"], "previous_round": previous_str(previous), "cooldown": False}
    return False, {
        "round": question["closes_at"],
        "previous_round": previous_str(previous),
        "cooldown": True,
        **missed[hotkey],
    }


def previous_str(moment: datetime) -> str:
    from taotell.subnet.canonical import format_utc

    return format_utc(moment)


def annotate(
    store: Store, question: dict[str, Any], rows: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """Add ``eligible`` and an ``eligibility`` audit object to consensus rows."""
    annotated = []
    for row in rows:
        ok, audit = eligibility(store, question, row["miner_hotkey"])
        annotated.append({**row, "eligible": ok, "eligibility": audit})
    return annotated


def json_roundtrip(text: str) -> Any:
    return json.loads(text)
