"""Read the contract-v2 on-disk store into a display model.

Sources (``docs/interfaces.md`` §10), every one of them optional::

    data/questions/<id>.json
    data/records/<question_id>/<record_id>.json
    data/resolutions/<question_id>/<resolution_id>.json
    data/resolutions/<question_id>.json
    data/scores/<question_id>/<miner_hotkey>.json
    data/scores/<question_id>.json
    data/submissions/<question_id>/<miner_hotkey>.json

The reader never invents data. A missing directory is an empty dataset; a file
that does not parse is collected in :attr:`Dataset.problems` and skipped, so a
single corrupt artifact cannot take the board down.

Storage keeps fixed-point integers (§11.3). This module converts them to
display floats once, at the edge, and keeps the raw record next to the value.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

BP = 10000.0
RAO = 1_000_000_000.0

DISPLAY_STATUSES = (
    "scheduled",
    "open",
    "locked",
    "resolving",
    "resolved",
    "void",
    "awaiting",
)


# --- time -------------------------------------------------------------------


def parse_utc(value: Any) -> datetime | None:
    """Parse an RFC3339 UTC timestamp; ``None`` for anything else."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def format_utc(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def record_time(record: dict[str, Any]) -> str:
    """Creation time of a record; the contract names it differently per type."""
    for name in ("created_at", "computed_at", "proposed_at", "finalized_at", "resolved_at"):
        value = record.get(name)
        if isinstance(value, str):
            return value
    return ""


def record_sort_time(record: dict[str, Any]) -> str:
    """Timestamp the merged record stream is ordered by, per record type.

    A commit or a reveal is created, a resolution is proposed (then finalized),
    a score is computed. Mixing them in one list means sorting on the field the
    record type actually carries, not on whichever name happens to be present.
    """
    kind = record.get("type")
    if kind == "score":
        return str(record.get("computed_at") or record.get("created_at") or "")
    if kind == "resolution":
        return str(record.get("proposed_at") or record.get("finalized_at") or record.get("created_at") or "")
    return str(record.get("created_at") or record_time(record))


# --- conversions ------------------------------------------------------------


def probability(record: dict[str, Any]) -> float | None:
    """Normalized probability in ``[0, 1]`` from ``probability_bp`` or ``probability``."""
    basis_points = record.get("probability_bp")
    if isinstance(basis_points, (int, float)) and not isinstance(basis_points, bool):
        return min(max(float(basis_points) / BP, 0.0), 1.0)
    value = record.get("probability")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return min(max(float(value), 0.0), 1.0)
    return None


def stake_tao(record: dict[str, Any]) -> float | None:
    """Stake in TAO from ``stake_rao`` (string or int) or ``stake`` (TAO float)."""
    rao = record.get("stake_rao")
    if isinstance(rao, str):
        try:
            return int(rao) / RAO
        except ValueError:
            return None
    if isinstance(rao, (int, float)) and not isinstance(rao, bool):
        return float(rao) / RAO
    value = record.get("stake")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _fraction(record: dict[str, Any], fraction_key: str, basis_points_key: str) -> float | None:
    raw = record.get(basis_points_key)
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return min(max(float(raw) / BP, 0.0), 1.0)
    value = record.get(fraction_key)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def _int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value)
        except ValueError:
            return None
    return None


# --- normalized shapes ------------------------------------------------------


def normalize_question(raw: dict[str, Any]) -> dict[str, Any]:
    """Keep the contract fields, add display helpers, keep the raw artifact.

    ``raw_status`` is what the file says (usually ``draft``, which is a registry
    state, not a lifecycle position). ``display_status`` is derived from the
    clock and a resolution by :func:`compute_display_status` after load.
    """
    return {
        "id": raw["id"],
        "title": str(raw.get("title", "")),
        "category": str(raw.get("category", "")),
        # A file without a series is a tournament question: the field is additive,
        # so every question published before it existed keeps its meaning.
        "series": str(raw.get("series") or "tournament"),
        "chain_id": raw.get("chain_id"),
        "raw_status": str(raw.get("status", "draft")),
        "display_status": "awaiting",
        "opens_at": raw.get("opens_at"),
        "closes_at": raw.get("closes_at"),
        "reveal_ends_at": raw.get("reveal_ends_at"),
        "resolves_at": raw.get("resolves_at"),
        "resolution_source": raw.get("resolution_source") or {},
        "resolution_anchor": raw.get("resolution_anchor") or {},
        "resolution_rule": raw.get("resolution_rule") or {},
        "void_conditions": list(raw.get("void_conditions") or []),
        "schema": raw.get("schema"),
        "raw": raw,
    }


def compute_display_status(
    question: dict[str, Any],
    *,
    now: datetime,
    has_resolution: bool = False,
    void: bool = False,
) -> str:
    """Lifecycle position from the clock, not from the file's ``status`` field.

    A question file is stored as ``draft`` until an operator opens it, so the
    file value says nothing about what a reader sees. The order below is the
    lifecycle: scheduled -> open -> locked -> resolving -> resolved/void, with
    ``awaiting`` for a question past its resolve time whose resolution has not
    been published yet.
    """
    if has_resolution:
        return "void" if void else "resolved"
    opens = parse_utc(question.get("opens_at"))
    closes = parse_utc(question.get("closes_at"))
    reveal = parse_utc(question.get("reveal_ends_at"))
    resolves = parse_utc(question.get("resolves_at"))
    if opens is not None and now < opens:
        return "scheduled"
    if closes is not None and now < closes:
        return "open"
    if reveal is not None and now < reveal:
        return "locked"
    if resolves is not None and now < resolves:
        return "resolving"
    return "awaiting"


def short_utc(value: Any) -> str:
    """RFC3339 with the seconds dropped when they are zero: 2026-12-17T00:00Z."""
    text = str(value or "")
    if text.endswith(":00Z"):
        return text[:-4] + "Z"
    return text


def probability_bp(record: dict[str, Any]) -> int | None:
    """Probability in basis points, exactly as stored when the record has it."""
    stored = _int(record.get("probability_bp"))
    if stored is not None:
        return min(max(stored, 0), 10_000)
    value = probability(record)
    return None if value is None else round(value * 10_000)


def stake_rao(record: dict[str, Any]) -> int | None:
    """Stake in RAO, exactly as stored when the record has it."""
    stored = _int(record.get("stake_rao"))
    if stored is not None:
        return stored
    value = stake_tao(record)
    return None if value is None else round(value * RAO)


def normalize_submission(record: dict[str, Any], source: str) -> dict[str, Any]:
    """One miner's forecast for one question, revealed or not.

    ``probability`` / ``stake_tao`` are for display; ``probability_bp`` /
    ``stake_rao`` are the fixed-point values handed to the mechanism's consensus,
    so the board does not re-round them on the way in.
    """
    revealed_at = record.get("revealed_at") or (record.get("created_at") if source == "reveal" else None)
    submission_id = record.get("submission_id")
    nonce = record.get("nonce")
    return {
        "miner_hotkey": str(record.get("miner_hotkey", "")),
        # Receipt handle and reveal secret (contract §2/§3). Both travel on the
        # normalized row so consumers never have to re-read raw records for
        # them; a commit-only row keeps the handle and has no nonce yet.
        "submission_id": None if submission_id is None else str(submission_id),
        "nonce": None if nonce is None else str(nonce),
        "probability": probability(record),
        "probability_bp": probability_bp(record),
        "stake_tao": stake_tao(record),
        "stake_rao": stake_rao(record),
        "commit": record.get("commit"),
        "committed_at": record.get("committed_at") or record.get("created_at"),
        "revealed_at": revealed_at,
        "version": _int(record.get("version")),
        "valid": bool(record.get("valid", True)) and probability(record) is not None,
        "source": source,
        "raw": record,
    }


def normalize_score(record: dict[str, Any]) -> dict[str, Any]:
    return {
        "miner_hotkey": str(record.get("miner_hotkey", "")),
        "probability": probability(record),
        "outcome": _int(record.get("outcome")),
        "brier": _fraction(record, "brier", "brier_bp"),
        "score": _fraction(record, "score", "score_bp"),
        "stake_tao": stake_tao(record),
        "weight": _fraction(record, "weight", "weight_bp"),
        "computed_at": record.get("computed_at"),
        "raw": record,
    }


RESOLUTION_STATUS_RANK = {"proposed": 1, "disputed": 2, "finalized": 3, "void": 3}


def _resolution_rank(record: dict[str, Any]) -> tuple[int, str, str]:
    """Prefer a final state over a proposal, then the later record.

    The G1 evidence store contains a proposed and a finalized resolution with
    the same ``proposed_at``; ordering by time alone picked the proposed one.
    Status is the primary key here, and the id is a stable tie-break.
    """
    return (
        RESOLUTION_STATUS_RANK.get(str(record.get("status") or ""), 0),
        str(record.get("finalized_at") or record.get("proposed_at") or record_time(record)),
        str(record.get("id") or ""),
    )


def select_resolution(records: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the resolution a reader should see, following ``supersedes``.

    A record that another record supersedes is not a leaf; choose among the
    leaves. If a store has two branches, the final-state record wins.
    """
    if not records:
        return None
    superseded = {
        record.get("supersedes")
        for record in records
        if isinstance(record.get("supersedes"), str) and record.get("supersedes")
    }
    leaves = [record for record in records if record.get("id") not in superseded]
    return max(leaves or records, key=_resolution_rank)


def _score_rank(record: dict[str, Any]) -> tuple[str, str]:
    return (str(record.get("computed_at") or record_time(record)), str(record.get("id") or ""))


def select_scores(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One score per miner: follow ``supersedes`` to the leaf revision.

    A rescored question appends a new score record that names the one it
    ``supersedes``: the validator writes the row with ``weight_bp`` 0 when it
    finalizes, then reissues it with the real weight once the weight vector is
    computed. Counting every revision made the board claim "Scored forecasts
    62" for 31 revealed forecasts and gave each miner ``n = 22`` for eleven
    questions, so keep the leaves only — and the latest leaf per miner, in
    case a store carries parallel branches.
    """
    if not records:
        return []
    superseded = {
        record.get("supersedes")
        for record in records
        if isinstance(record.get("supersedes"), str) and record.get("supersedes")
    }
    leaves = [record for record in records if record.get("id") not in superseded]
    latest: dict[str, dict[str, Any]] = {}
    for record in leaves:
        hotkey = str(record.get("miner_hotkey") or "")
        current = latest.get(hotkey)
        if current is None or _score_rank(record) > _score_rank(current):
            latest[hotkey] = record
    return sorted(latest.values(), key=lambda record: str(record.get("miner_hotkey") or ""))


def normalize_resolution(record: dict[str, Any]) -> dict[str, Any]:
    observed = record.get("observed")
    if not isinstance(observed, dict):
        observed = {"raw": observed, "value": observed}
    return {
        "outcome": _int(record.get("outcome")),
        "void": bool(record.get("void")),
        "void_reason": record.get("void_reason"),
        "observed": observed,
        "anchor": record.get("anchor") or record.get("resolution_anchor") or {},
        "source_snapshot": record.get("source_snapshot") or record.get("source") or {},
        "status": str(record.get("status", "finalized")),
        "proposed_at": record.get("proposed_at"),
        "finalized_at": record.get("finalized_at"),
        "dispute_window_ends_at": record.get("dispute_window_ends_at"),
        "attestations": list(record.get("attestations") or []),
        "raw": record,
    }


# --- dataset ----------------------------------------------------------------


@dataclass
class Dataset:
    """Everything the board, the question page, the API and the site read."""

    root: Path
    questions: dict[str, dict[str, Any]] = field(default_factory=dict)
    records: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    resolutions: dict[str, dict[str, Any]] = field(default_factory=dict)
    scores: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    submissions: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    problems: list[str] = field(default_factory=list)
    now: str | None = None
    observed_at: datetime | None = None

    # -- loading ------------------------------------------------------------

    @classmethod
    def load(cls, root: str | Path, *, now: str | None = None) -> Dataset:
        """Load the store as observed at ``now`` (RFC3339); default: wall clock.

        ``now`` decides every ``display_status``, so a static build is stamped
        with the same instant it renders and an API request uses the request
        time.
        """
        observed = parse_utc(now) if now else datetime.now(tz=UTC)
        dataset = cls(root=Path(root), now=format_utc(observed), observed_at=observed)
        dataset._load_questions()
        dataset._load_records()
        dataset._load_resolutions()
        dataset._load_scores()
        dataset._load_submissions()
        dataset._build_submissions()
        dataset._apply_display_status()
        return dataset

    def _read(self, path: Path) -> dict[str, Any] | None:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            self.problems.append(f"{path}: {error}")
            return None
        if not isinstance(payload, dict):
            self.problems.append(f"{path}: not a JSON object")
            return None
        return payload

    def _json_files(self, directory: Path) -> list[Path]:
        if not directory.is_dir():
            return []
        return sorted(
            path
            for path in directory.rglob("*.json")
            if not any(part.startswith("_") for part in path.relative_to(directory).parts)
        )

    def _load_questions(self) -> None:
        for path in self._json_files(self.root / "questions"):
            payload = self._read(path)
            if payload is None:
                continue
            question_id = payload.get("id")
            if not isinstance(question_id, str) or not question_id:
                self.problems.append(f"{path}: question has no id")
                continue
            self.questions[question_id] = normalize_question(payload)

    def _load_records(self) -> None:
        directory = self.root / "records"
        if not directory.is_dir():
            return
        for question_dir in sorted(p for p in directory.iterdir() if p.is_dir()):
            question_id = question_dir.name
            for path in self._json_files(question_dir):
                payload = self._read(path)
                if payload is None:
                    continue
                payload.setdefault("question_id", question_id)
                if payload["question_id"] != question_id:
                    self.problems.append(f"{path}: question_id does not match its directory")
                    continue
                self.records.setdefault(question_id, []).append(payload)

    def _load_resolutions(self) -> None:
        directory = self.root / "resolutions"
        candidates: dict[str, list[dict[str, Any]]] = {}
        for path in self._json_files(directory):
            relative = path.relative_to(directory)
            # layouts: <qid>/<rid>.json  or  <qid>.json
            question_id = relative.parts[0] if len(relative.parts) > 1 else path.stem
            payload = self._read(path)
            if payload is None:
                continue
            payload.setdefault("question_id", question_id)
            candidates.setdefault(question_id, []).append(payload)
        for question_id, records in self.records.items():
            for record in records:
                if record.get("type") == "resolution":
                    candidates.setdefault(question_id, []).append(record)
        for question_id, records in candidates.items():
            chosen = select_resolution(records)
            if chosen is not None:
                self.resolutions[question_id] = normalize_resolution(chosen)

    def _load_scores(self) -> None:
        directory = self.root / "scores"
        candidates: dict[str, list[dict[str, Any]]] = {}
        for path in self._json_files(directory):
            payload = self._read(path)
            if payload is None:
                continue
            relative = path.relative_to(directory)
            question_id = payload.get("question_id") or (
                relative.parts[0] if len(relative.parts) > 1 else path.stem
            )
            rows: Iterable[Any]
            if isinstance(payload.get("scores"), list):
                rows = payload["scores"]
            else:
                rows = [payload]
            for row in rows:
                if not isinstance(row, dict) or not row.get("miner_hotkey"):
                    self.problems.append(f"{path}: score row without miner_hotkey")
                    continue
                row.setdefault("question_id", question_id or path.parent.name)
                candidates.setdefault(str(question_id or path.parent.name), []).append(row)
        for question_id, records in self.records.items():
            for record in records:
                if record.get("type") == "score":
                    candidates.setdefault(question_id, []).append(record)
        # One leaf score per (question, miner): superseded revisions are history,
        # not extra forecasts (see select_scores).
        for question_id, rows in candidates.items():
            chosen = select_scores(rows)
            if chosen:
                self.scores[question_id] = [normalize_score(row) for row in chosen]

    def _load_submissions(self) -> None:
        """Mechanism-published submission artifacts, used when there are no commit records."""
        directory = self.root / "submissions"
        if not directory.is_dir():
            return
        for question_dir in sorted(p for p in directory.iterdir() if p.is_dir()):
            question_id = question_dir.name
            rows: list[dict[str, Any]] = []
            for path in self._json_files(question_dir):
                if "_history" in path.parts:
                    continue
                payload = self._read(path)
                if payload is None or not payload.get("miner_hotkey"):
                    continue
                rows.append(normalize_submission(payload, "submission-artifact"))
            if rows:
                self.submissions[question_id] = rows

    def _build_submissions(self) -> None:
        """Commit-reveal records win over submission artifacts, per question."""
        for question_id, records in sorted(self.records.items()):
            commits = [r for r in records if r.get("type") == "commit"]
            reveals = [r for r in records if r.get("type") == "reveal"]
            if not commits:
                continue
            by_submission: dict[str, dict[str, Any]] = {}
            for commit in commits:
                key = str(commit.get("submission_id") or commit.get("miner_hotkey"))
                previous = by_submission.get(key)
                if previous is None or record_time(commit) >= record_time(previous):
                    by_submission[key] = commit
            revealed: dict[str, dict[str, Any]] = {}
            for reveal in reveals:
                key = str(reveal.get("submission_id") or reveal.get("miner_hotkey"))
                if key not in revealed or record_time(reveal) >= record_time(revealed[key]):
                    revealed[key] = reveal
            rows: list[dict[str, Any]] = []
            for key, commit in by_submission.items():
                reveal = revealed.get(key)
                merged = dict(commit)
                if reveal is not None:
                    merged.update(
                        {
                            "submission_id": commit.get("submission_id")
                            or reveal.get("submission_id"),
                            "nonce": reveal.get("nonce"),
                            "probability_bp": reveal.get("probability_bp"),
                            "probability": reveal.get("probability"),
                            "reason": reveal.get("reason"),
                            "revealed_at": reveal.get("created_at"),
                            "valid": reveal.get("probability_bp") is not None
                            or reveal.get("probability") is not None,
                        }
                    )
                else:
                    merged["valid"] = False
                rows.append(normalize_submission(merged, "reveal" if reveal else "commit"))
            self.submissions[question_id] = rows

    def _apply_display_status(self) -> None:
        now = self.observed_at or datetime.now(tz=UTC)
        for question_id, question in self.questions.items():
            resolution = self.resolutions.get(question_id)
            question["display_status"] = compute_display_status(
                question["raw"],
                now=now,
                has_resolution=resolution is not None,
                void=bool(resolution and resolution["void"]),
            )

    # -- reads --------------------------------------------------------------

    def question_ids(self) -> list[str]:
        """Question ids sorted by close time, then id."""
        def key(question_id: str) -> tuple[str, str]:
            question = self.questions[question_id]
            return (str(question.get("closes_at") or ""), question_id)

        return sorted(self.questions, key=key)

    def forecasts(self, question_id: str) -> list[dict[str, Any]]:
        """Every submission for a question, revealed or not."""
        return sorted(
            self.submissions.get(question_id, []),
            key=lambda row: (row.get("miner_hotkey") or "", row.get("committed_at") or ""),
        )

    def revealed(self, question_id: str) -> list[dict[str, Any]]:
        return [row for row in self.forecasts(question_id) if row["valid"] and row["probability"] is not None]

    def settled(self) -> list[str]:
        """Questions with a resolution whose outcome is final."""
        return [
            question_id
            for question_id in self.question_ids()
            if question_id in self.resolutions
            and self.resolutions[question_id]["status"] in ("finalized", "settled")
            and (self.resolutions[question_id]["void"] or self.resolutions[question_id]["outcome"] in (0, 1))
        ]

    def miners(self) -> list[str]:
        seen = {
            row["miner_hotkey"]
            for rows in self.submissions.values()
            for row in rows
            if row.get("miner_hotkey")
        }
        for rows in self.scores.values():
            seen.update(row["miner_hotkey"] for row in rows if row.get("miner_hotkey"))
        return sorted(seen)

    def updated_at(self) -> str | None:
        """Newest record timestamp in the dataset (§9 envelope)."""
        stamps: list[datetime] = []
        for rows in self.records.values():
            for record in rows:
                parsed = parse_utc(record_time(record))
                if parsed is not None:
                    stamps.append(parsed)
        for rows in self.scores.values():
            for row in rows:
                parsed = parse_utc(row.get("computed_at"))
                if parsed is not None:
                    stamps.append(parsed)
        for resolution in self.resolutions.values():
            parsed = parse_utc(record_time(resolution["raw"]))
            if parsed is not None:
                stamps.append(parsed)
        if not stamps:
            return None
        return format_utc(max(stamps))
