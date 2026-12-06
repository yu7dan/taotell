"""Append-only record store with a hash-chained journal (contract v2 §10).

Layout::

    <root>/records/<question_id>/<record_id>.json
    <root>/journal.jsonl

Nothing is ever rewritten. ``journal.jsonl`` lines carry the hash of the
previous line, so a truncated or edited history is detectable with
:meth:`RecordStore.verify`.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from .canonical import digest, parse_utc
from .protocol import verify_record

GENESIS_HASH = "sha256:" + "0" * 64


def record_time(record: dict[str, Any]) -> str:
    """Creation time of a record; short-lived records use their own field name."""
    for field in ("created_at", "proposed_at", "computed_at", "finalized_at"):
        value = record.get(field)
        if isinstance(value, str):
            return value
    return ""


@dataclass
class RecordStore:
    root: Path

    def __post_init__(self) -> None:
        self.root = Path(self.root)
        (self.root / "records").mkdir(parents=True, exist_ok=True)

    # --- paths ------------------------------------------------------------

    def _question_dir(self, question_id: str) -> Path:
        path = self.root / "records" / question_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _record_path(self, question_id: str, record_id: str) -> Path:
        return self._question_dir(question_id) / f"{record_id}.json"

    @property
    def journal_path(self) -> Path:
        return self.root / "journal.jsonl"

    # --- writes -----------------------------------------------------------

    def append(self, record: dict[str, Any]) -> dict[str, Any]:
        """Persist one record and journal line; idempotent on the record id."""
        verify_record(record)
        question_id = record["question_id"]
        path = self._record_path(question_id, record["id"])
        if path.exists():
            return record
        _write_json_atomic(path, record)
        previous = self._last_journal_hash()
        entry = {
            "index": self._journal_count(),
            "record_id": record["id"],
            "question_id": question_id,
            "type": record["type"],
            "created_at": record_time(record),
            "prev_hash": previous,
        }
        entry["line_hash"] = digest(entry)
        with self.journal_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry, sort_keys=True, separators=(",", ":")) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        return record

    # --- reads ------------------------------------------------------------

    def read(self, question_id: str, record_id: str) -> dict[str, Any]:
        path = self._record_path(question_id, record_id)
        if not path.exists():
            raise FileNotFoundError(record_id)
        return json.loads(path.read_text(encoding="utf-8"))

    def records(
        self, question_id: str, types: Iterable[str] | None = None
    ) -> list[dict[str, Any]]:
        wanted = set(types) if types is not None else None
        directory = self.root / "records" / question_id
        if not directory.exists():
            return []
        found: list[dict[str, Any]] = []
        for path in directory.glob("*.json"):
            record = json.loads(path.read_text(encoding="utf-8"))
            if wanted is None or record.get("type") in wanted:
                found.append(record)
        found.sort(key=lambda item: (record_time(item), item.get("id", "")))
        return found

    def latest_commit(
        self, question_id: str, miner_hotkey: str, before: datetime
    ) -> dict[str, Any] | None:
        """Latest commit version created strictly before ``before``."""
        candidates = [
            record
            for record in self.records(question_id, {"commit"})
            if record.get("miner_hotkey") == miner_hotkey
            and parse_utc(record["created_at"]) < before
        ]
        if not candidates:
            return None
        return max(candidates, key=lambda record: (int(record["version"]), record["created_at"]))

    def commit_for_submission(
        self, question_id: str, submission_id: str
    ) -> dict[str, Any] | None:
        for record in self.records(question_id, {"commit"}):
            if record.get("submission_id") == submission_id:
                return record
        return None

    def reveal_for_submission(
        self, question_id: str, submission_id: str
    ) -> dict[str, Any] | None:
        for record in self.records(question_id, {"reveal"}):
            if record.get("submission_id") == submission_id:
                return record
        return None

    # --- integrity --------------------------------------------------------

    def _journal_lines(self) -> list[dict[str, Any]]:
        if not self.journal_path.exists():
            return []
        lines = []
        for raw in self.journal_path.read_text(encoding="utf-8").splitlines():
            if raw.strip():
                lines.append(json.loads(raw))
        return lines

    def _journal_count(self) -> int:
        return len(self._journal_lines())

    def _last_journal_hash(self) -> str:
        lines = self._journal_lines()
        return lines[-1]["line_hash"] if lines else GENESIS_HASH

    def verify(self) -> dict[str, Any]:
        """Recompute every record id and the journal hash chain."""
        problems: list[str] = []
        previous = GENESIS_HASH
        for index, line in enumerate(self._journal_lines()):
            body = {key: value for key, value in line.items() if key != "line_hash"}
            if line.get("prev_hash") != previous:
                problems.append(f"journal line {index}: prev_hash mismatch")
            if line.get("line_hash") != digest(body):
                problems.append(f"journal line {index}: line_hash mismatch")
            previous = line.get("line_hash", previous)
            record_path = self._record_path(line["question_id"], line["record_id"])
            if not record_path.exists():
                problems.append(f"journal line {index}: missing record {line['record_id']}")
                continue
            try:
                verify_record(json.loads(record_path.read_text(encoding="utf-8")))
            except Exception as error:  # noqa: BLE001 - any verification failure is a problem

                problems.append(f"journal line {index}: {error}")
        return {"ok": not problems, "problems": problems}


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, sort_keys=True, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)
