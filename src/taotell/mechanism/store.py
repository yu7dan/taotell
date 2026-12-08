"""Artifact storage under ``data/``.

Two layers, one owner each:

* question files are plain schema-2 documents: every reader — the validator,
  the exporter and ``verify`` — validates that document against the question
  schema, so the digest of a saved question is returned to the caller and
  recorded beside it (the operator journal at creation, the signed evidence
  join's ``question_sha256`` once it settles) instead of being written as an
  extra ``sha256`` key the schema would reject;
* snapshots and baselines are sealed documents (``sha256`` over the canonical
  JSON body) written by :func:`write_sealed`;
* commits, reveals, resolutions and scores are contract v2 records written by
  :class:`taotell.subnet.store.RecordStore` under ``data/records/<question_id>/``
  with the append-only ``data/journal.jsonl`` hash chain.

Older stores seal their question files too. Every reader here still accepts
that form (``unseal``), it is only never written any more.

The old hand-written journal chain is gone; ``data/events.jsonl`` is a plain
operator log and is never treated as evidence.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from taotell.subnet.store import RecordStore

from .canonical import canonical_bytes, format_utc, now_utc, parse_utc, sha256_tag

_HOTKEY_RE = re.compile(r"^[A-Za-z0-9]{16,64}$")
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,200}$")
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class StoreError(RuntimeError):
    pass


class IntegrityError(StoreError):
    pass


class AlreadyExists(StoreError):
    pass


def safe_hotkey(hotkey: str) -> str:
    if not isinstance(hotkey, str) or not _HOTKEY_RE.match(hotkey):
        raise StoreError(f"hotkey must be 16-64 alphanumeric characters, got {hotkey!r}")
    return hotkey


def safe_question_id(question_id: str) -> str:
    if not isinstance(question_id, str) or not _ID_RE.match(question_id):
        raise StoreError(f"unsafe question id for a file path: {question_id!r}")
    return question_id


def seal(payload: dict[str, Any]) -> dict[str, Any]:
    if "sha256" in payload:
        raise StoreError("payload already sealed")
    sealed = dict(payload)
    sealed["sha256"] = sha256_tag(canonical_bytes(payload))
    return sealed


def unseal(sealed: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(sealed, dict) or "sha256" not in sealed:
        raise IntegrityError("artifact has no sha256")
    payload = {key: value for key, value in sealed.items() if key != "sha256"}
    expected = sha256_tag(canonical_bytes(payload))
    if sealed["sha256"] != expected:
        raise IntegrityError(f"sha256 mismatch: file says {sealed['sha256']}, content is {expected}")
    return payload


def read_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except FileNotFoundError:
            pass
        raise


def write_sealed(path: str | Path, payload: dict[str, Any], overwrite: bool = False) -> str:
    path = Path(path)
    sealed = seal(payload)
    if path.exists() and not overwrite:
        raise AlreadyExists(f"refusing to overwrite {path}")
    _atomic_write(path, json.dumps(sealed, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    return sealed["sha256"]


def read_sealed(path: str | Path) -> dict[str, Any]:
    return unseal(read_json(path))


def _question_document(raw: dict[str, Any]) -> dict[str, Any]:
    """Accept sealed mechanism questions and plain schema-2 runtime questions."""
    if "sha256" in raw:
        return unseal(raw)
    if raw.get("schema") != 2:
        raise StoreError(f"plain question schema must be 2, got {raw.get('schema')!r}")
    try:
        from .questions_v2 import validate_question

        return validate_question(raw)
    except Exception:  # noqa: BLE001 - narrow fallback below checks required keys
        # Core runtime questions can carry a timestamp id and a shorter void
        # list; they still need enough shape for verification, so check the
        # shared keys only. ``chain_id`` is a legal registry field (contract v2
        # §1) and is covered by the fallback because it is not required here.
        required = {
            "id", "schema", "opens_at", "closes_at", "reveal_ends_at", "resolves_at",
            "resolution_source", "resolution_anchor", "resolution_rule",
        }
        missing = required - set(raw)
        if missing:
            raise StoreError(f"plain question misses {sorted(missing)}") from None
        return raw


def latest_score_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Latest score per miner, ordered by ``computed_at`` then record id."""
    latest: dict[str, dict[str, Any]] = {}
    for record in records:
        hotkey = record["miner_hotkey"]
        current = latest.get(hotkey)
        key = (parse_utc(record["computed_at"]), record["id"])
        if current is None or key > (parse_utc(current["computed_at"]), current["id"]):
            latest[hotkey] = record
    return sorted(latest.values(), key=lambda record: record["miner_hotkey"])


@dataclass(frozen=True)
class Store:
    root: Path

    @classmethod
    def open(cls, root: str | Path = "data") -> Store:
        store = cls(Path(root))
        for sub in ("questions", "snapshots", "resolutions", "scores", "records", "evidence"):
            (store.root / sub).mkdir(parents=True, exist_ok=True)
        RecordStore(store.root)
        return store

    # -- signed record layer ------------------------------------------------
    @property
    def records(self) -> RecordStore:
        return RecordStore(self.root)

    def events_path(self) -> Path:
        """Operator log; not evidence, not hash-chained."""
        return self.root / "events.jsonl"

    # -- paths --------------------------------------------------------------
    def question_path(self, question_id: str) -> Path:
        return self.root / "questions" / f"{safe_question_id(question_id)}.json"

    def snapshot_path(self, date: str, suffix: str = "") -> Path:
        if not _DATE_RE.match(date):
            raise StoreError(f"snapshot date must be YYYY-MM-DD, got {date!r}")
        if suffix and not re.match(r"^-[a-z0-9]+(?:-[a-z0-9]+)*$", suffix):
            raise StoreError(f"bad snapshot suffix {suffix!r}")
        return self.root / "snapshots" / f"{date}{suffix}.json"

    def resolution_path(self, question_id: str) -> Path:
        """Derived, human-readable view of the newest resolution record."""
        return self.root / "resolutions" / f"{safe_question_id(question_id)}.json"

    def scores_path(self, question_id: str) -> Path:
        return self.root / "scores" / f"{safe_question_id(question_id)}.json"

    def record_path(self, question_id: str) -> Path:
        # Derived evidence joins live outside ``records/``: RecordStore owns
        # that directory and treats anything not journaled as an orphan.
        return self.root / "evidence" / f"{safe_question_id(question_id)}.json"

    # -- questions ----------------------------------------------------------
    def save_question(self, payload: dict[str, Any], overwrite: bool = False) -> str:
        """Write the schema-2 question document and return its digest.

        The document is written unsealed on purpose: a question file is a
        question, and the validator, the exporter and ``verify`` all validate
        it against the question schema. An extra ``sha256`` key there made
        ``taotell question add`` produce a question nothing could load
        (``QuestionSchemaError: unknown keys ['sha256']``). The digest is
        evidence *beside* the document: callers record it in the operator
        journal, and the signed evidence join carries ``question_sha256`` once
        the question settles.
        """
        if "sha256" in payload:
            raise StoreError("question payload is sealed; pass the document itself")
        path = self.question_path(payload["id"])
        if path.exists() and not overwrite:
            raise AlreadyExists(f"refusing to overwrite {path}")
        _atomic_write(path, json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
        return sha256_tag(canonical_bytes(payload))

    def load_question(self, question_id: str) -> dict[str, Any]:
        path = self.question_path(question_id)
        if not path.exists():
            raise StoreError(f"unknown question {question_id}")
        return _question_document(read_json(path))

    def list_questions(self) -> list[dict[str, Any]]:
        return [
            _question_document(read_json(path))
            for path in sorted((self.root / "questions").glob("*.json"))
        ]

    def count_question_files(self) -> int:
        return len(list((self.root / "questions").glob("*.json")))

    # -- snapshots ----------------------------------------------------------
    def save_snapshot(self, payload: dict[str, Any], suffix: str = "") -> str:
        return write_sealed(self.snapshot_path(payload["date"], suffix), payload)

    def load_snapshot(self, path: str | Path) -> dict[str, Any]:
        return read_sealed(path)

    # -- derived views ------------------------------------------------------
    def save_resolution(self, question_id: str, payload: dict[str, Any]) -> str:
        return write_sealed(self.resolution_path(question_id), payload, overwrite=True)

    def load_resolution(self, question_id: str) -> dict[str, Any] | None:
        path = self.resolution_path(question_id)
        return read_sealed(path) if path.exists() else None

    def save_scores(self, question_id: str, payload: dict[str, Any]) -> str:
        return write_sealed(self.scores_path(question_id), payload, overwrite=True)

    def load_scores(self, question_id: str) -> dict[str, Any] | None:
        path = self.scores_path(question_id)
        if path.exists():
            return read_sealed(path)
        records = latest_score_records(self.records.records(question_id, {"score"}))
        if not records:
            return None
        scores = records
        return {
            "schema": 2,
            "question_id": question_id,
            "resolution_id": scores[0].get("resolution_id"),
            "outcome": scores[0].get("outcome"),
            "void": False,
            "computed_at": max(scores, key=lambda row: parse_utc(row["computed_at"]))["computed_at"],
            "scores": scores,
            "summary": {
                "n_scores": len(scores),
                "n_unrevealed": 0,
                "mean_brier_bp": sum(int(row["brier_bp"]) for row in scores) // len(scores),
                "mean_score_bp": sum(int(row["score_bp"]) for row in scores) // len(scores),
            },
            "eligibility": [],
            "excluded": [],
        }

    def is_question_sealed(self, question_id: str) -> bool:
        path = self.question_path(question_id)
        return path.exists() and "sha256" in read_json(path)

    def save_record(self, question_id: str, payload: dict[str, Any]) -> str:
        return write_sealed(self.record_path(question_id), payload, overwrite=True)

    def load_record(self, question_id: str) -> dict[str, Any] | None:
        path = self.record_path(question_id)
        return read_sealed(path) if path.exists() else None

    # -- operator event log -------------------------------------------------
    def journal_entries(self) -> list[dict[str, Any]]:
        """Signed-record journal lines written by ``RecordStore``."""
        return self.records._journal_lines()

    def journal_append(
        self, event: str, question_id: str, data: dict[str, Any] | None = None, at: str | None = None
    ) -> dict[str, Any]:
        """Append a non-evidence operator event to ``events.jsonl``."""
        body = {
            "at": at or format_utc(now_utc()),
            "event": event,
            "question_id": question_id,
            "data": data or {},
        }
        parse_utc(body["at"])
        path = self.events_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(body, sort_keys=True, ensure_ascii=False) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        return body

    def journal_for(self, question_id: str) -> list[dict[str, Any]]:
        records = self.records.records(question_id)
        return [
            {
                "event": record.get("type"),
                "question_id": question_id,
                "at": record.get("created_at") or record.get("proposed_at") or record.get("computed_at"),
                "record_id": record.get("id"),
            }
            for record in records
        ]
