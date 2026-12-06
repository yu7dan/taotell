"""Artifact storage under ``data/`` with tamper-evident sha256 and a hash-chained journal.

Every artifact keeps its contract fields at the top level and adds one extra
key, ``sha256``, computed over the canonical JSON of the artifact *without*
that key. A reader that ignores unknown keys can consume the file directly;
a reader that wants tamper evidence calls :func:`unseal`.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .canonical import canonical_bytes, format_utc, now_utc, parse_utc, sha256_tag

SCHEMA = 1
GENESIS_HASH = "sha256:" + "0" * 64

_HOTKEY_RE = re.compile(r"^[A-Za-z0-9]{16,64}$")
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


def seal(payload: dict[str, Any]) -> dict[str, Any]:
    if "sha256" in payload:
        raise StoreError("payload already sealed")
    sealed = dict(payload)
    sealed["sha256"] = sha256_tag(canonical_bytes(payload))
    return sealed


def unseal(sealed: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(sealed, dict) or "sha256" not in sealed:
        raise IntegrityError("artifact has no sha256")
    payload = {k: v for k, v in sealed.items() if k != "sha256"}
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
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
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


@dataclass(frozen=True)
class Store:
    root: Path

    @classmethod
    def open(cls, root: str | Path = "data") -> "Store":
        store = cls(Path(root))
        for sub in ("questions", "snapshots", "submissions", "resolutions", "scores", "records"):
            (store.root / sub).mkdir(parents=True, exist_ok=True)
        return store

    # -- paths --------------------------------------------------------------
    def question_path(self, question_id: str) -> Path:
        return self.root / "questions" / f"{question_id}.json"

    def snapshot_path(self, date: str, suffix: str = "") -> Path:
        if not _DATE_RE.match(date):
            raise StoreError(f"snapshot date must be YYYY-MM-DD, got {date!r}")
        if suffix and not re.match(r"^-[a-z0-9]+(?:-[a-z0-9]+)*$", suffix):
            raise StoreError(f"bad snapshot suffix {suffix!r}")
        return self.root / "snapshots" / f"{date}{suffix}.json"

    def submission_path(self, question_id: str, hotkey: str) -> Path:
        return self.root / "submissions" / question_id / f"{safe_hotkey(hotkey)}.json"

    def submission_history_path(self, question_id: str, hotkey: str, commit: str) -> Path:
        digest = commit.split(":", 1)[-1]
        return self.root / "submissions" / question_id / "_history" / safe_hotkey(hotkey) / f"{digest}.json"

    def resolution_path(self, question_id: str) -> Path:
        return self.root / "resolutions" / f"{question_id}.json"

    def resolution_history_path(self, question_id: str, sha: str) -> Path:
        return self.root / "resolutions" / "_history" / f"{question_id}.{sha.split(':', 1)[-1]}.json"

    def scores_path(self, question_id: str) -> Path:
        return self.root / "scores" / f"{question_id}.json"

    def record_path(self, question_id: str) -> Path:
        return self.root / "records" / f"{question_id}.json"

    def journal_path(self) -> Path:
        return self.root / "journal.jsonl"

    # -- questions ----------------------------------------------------------
    def save_question(self, payload: dict[str, Any], overwrite: bool = False) -> str:
        return write_sealed(self.question_path(payload["id"]), payload, overwrite=overwrite)

    def load_question(self, question_id: str) -> dict[str, Any]:
        path = self.question_path(question_id)
        if not path.exists():
            raise StoreError(f"unknown question {question_id}")
        return read_sealed(path)

    def list_questions(self) -> list[dict[str, Any]]:
        """Sealed v1 question artifacts; unsealed v2 registry files are skipped."""
        out = []
        for path in sorted((self.root / "questions").glob("*.json")):
            raw = read_json(path)
            if "sha256" not in raw:
                continue
            out.append(unseal(raw))
        return out

    def count_question_files(self) -> int:
        return len(list((self.root / "questions").glob("*.json")))

    # -- submissions --------------------------------------------------------
    def save_submission(self, payload: dict[str, Any], overwrite: bool = False) -> str:
        path = self.submission_path(payload["question_id"], payload["miner_hotkey"])
        return write_sealed(path, payload, overwrite=overwrite)

    def load_submission(self, question_id: str, hotkey: str) -> dict[str, Any] | None:
        path = self.submission_path(question_id, hotkey)
        if not path.exists():
            return None
        return read_sealed(path)

    def list_submissions(self, question_id: str) -> list[dict[str, Any]]:
        directory = self.root / "submissions" / question_id
        if not directory.exists():
            return []
        return [read_sealed(p) for p in sorted(directory.glob("*.json"))]

    def archive_submission(self, payload: dict[str, Any]) -> Path:
        path = self.submission_history_path(payload["question_id"], payload["miner_hotkey"], payload["commit"])
        if not path.exists():
            write_sealed(path, payload)
        return path

    # -- snapshots ----------------------------------------------------------
    def save_snapshot(self, payload: dict[str, Any], suffix: str = "") -> str:
        return write_sealed(self.snapshot_path(payload["date"], suffix), payload)

    def load_snapshot(self, path: str | Path) -> dict[str, Any]:
        return read_sealed(path)

    # -- resolutions --------------------------------------------------------
    def save_resolution(self, payload: dict[str, Any], supersede: bool = False) -> str:
        path = self.resolution_path(payload["question_id"])
        if path.exists():
            if not supersede:
                raise AlreadyExists(f"{path} already exists; corrections need supersede")
            previous = read_json(path)
            self.resolution_history_path(payload["question_id"], previous["sha256"]).parent.mkdir(
                parents=True, exist_ok=True
            )
            _atomic_write(
                self.resolution_history_path(payload["question_id"], previous["sha256"]),
                json.dumps(previous, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            )
        return write_sealed(path, payload, overwrite=supersede)

    def load_resolution(self, question_id: str) -> dict[str, Any] | None:
        path = self.resolution_path(question_id)
        return read_sealed(path) if path.exists() else None

    # -- scores / records ---------------------------------------------------
    def save_scores(self, question_id: str, payload: dict[str, Any], overwrite: bool = False) -> str:
        return write_sealed(self.scores_path(question_id), payload, overwrite=overwrite)

    def load_scores(self, question_id: str) -> dict[str, Any] | None:
        path = self.scores_path(question_id)
        return read_sealed(path) if path.exists() else None

    def save_record(self, question_id: str, payload: dict[str, Any], overwrite: bool = False) -> str:
        return write_sealed(self.record_path(question_id), payload, overwrite=overwrite)

    def load_record(self, question_id: str) -> dict[str, Any] | None:
        path = self.record_path(question_id)
        return read_sealed(path) if path.exists() else None

    # -- journal ------------------------------------------------------------
    def journal_entries(self) -> list[dict[str, Any]]:
        path = self.journal_path()
        if not path.exists():
            return []
        entries = []
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise IntegrityError(f"journal line {lineno} is not JSON: {exc}") from exc
        return entries

    def journal_append(
        self, event: str, question_id: str, data: dict[str, Any] | None = None, at: str | None = None
    ) -> dict[str, Any]:
        entries = self.journal_entries()
        errors = verify_journal(entries)
        if errors:
            raise IntegrityError(f"journal is corrupt, refusing to append: {errors[0]}")
        seq = entries[-1]["seq"] + 1 if entries else 1
        prev_hash = entries[-1]["hash"] if entries else GENESIS_HASH
        body = {
            "seq": seq,
            "at": at or format_utc(now_utc()),
            "event": event,
            "question_id": question_id,
            "data": data or {},
            "prev_hash": prev_hash,
        }
        parse_utc(body["at"])
        entry = dict(body)
        entry["hash"] = sha256_tag(canonical_bytes(body))
        path = self.journal_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True, ensure_ascii=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return entry

    def journal_for(self, question_id: str) -> list[dict[str, Any]]:
        return [e for e in self.journal_entries() if e.get("question_id") == question_id]


def journal_entry_hash(entry: dict[str, Any]) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return sha256_tag(canonical_bytes(body))


def verify_journal(entries: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    prev = GENESIS_HASH
    for index, entry in enumerate(entries, start=1):
        where = f"journal[{index}]"
        missing = [key for key in ("seq", "at", "event", "question_id", "data", "prev_hash", "hash") if key not in entry]
        if missing:
            errors.append(f"{where}: missing {', '.join(missing)}")
            break
        if entry["seq"] != index:
            errors.append(f"{where}: seq {entry['seq']} != {index}")
        if entry["prev_hash"] != prev:
            errors.append(f"{where}: prev_hash does not chain")
        try:
            parse_utc(entry["at"])
        except ValueError as exc:
            errors.append(f"{where}: bad at: {exc}")
        if entry["hash"] != journal_entry_hash(entry):
            errors.append(f"{where}: hash mismatch")
        prev = entry["hash"]
    return errors
