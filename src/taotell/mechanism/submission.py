"""Commit-reveal for forecasts.

    commit = sha256(question_id + "|" + miner_hotkey + "|" + probability + "|" + reason + "|" + nonce)

``probability`` in the preimage is always the two-decimal string (``0.72``,
``0.50``), which is what miners print and what the artifact stores. The reason
hash is ``sha256:<hex>`` over the UTF-8 reason bytes, so the reason can be
published and checked independently.

Timing rules:

* a commit is accepted while ``status == "open"`` and ``now < closes_at``;
* re-commits are accepted before ``closes_at`` but the previous commit is
  archived (committed records are never silently mutated);
* a reveal is accepted in ``[closes_at, closes_at + 30min)``;
* anything revealed outside that window is invalid and produces no score.
"""

from __future__ import annotations

import re
from datetime import timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from .canonical import format_utc, parse_utc, sha256_tag
from .question import Question, persist
from .store import Store, safe_hotkey

REVEAL_WINDOW = timedelta(minutes=30)
_NONCE_RE = re.compile(r"^[A-Za-z0-9]{8,128}$")


class SubmissionError(ValueError):
    pass


class InvalidProbability(SubmissionError):
    pass


class InvalidNonce(SubmissionError):
    pass


class InvalidReason(SubmissionError):
    pass


class QuestionClosed(SubmissionError):
    pass


class QuestionNotOpen(SubmissionError):
    pass


class DuplicateCommit(SubmissionError):
    pass


class NoSubmission(SubmissionError):
    pass


class AlreadyRevealed(SubmissionError):
    pass


class RevealBeforeClose(SubmissionError):
    pass


class RevealWindowClosed(SubmissionError):
    pass


class CommitMismatch(SubmissionError):
    pass


def normalize_probability(value: Any) -> tuple[float, str]:
    if isinstance(value, bool) or value is None:
        raise InvalidProbability(f"probability must be a number, got {value!r}")
    try:
        decimal_value = Decimal(str(value))
    except InvalidOperation as exc:
        raise InvalidProbability(f"probability is not a number: {value!r}") from exc
    if decimal_value != decimal_value or not decimal_value.is_finite():
        raise InvalidProbability(f"probability must be finite, got {value!r}")
    if not (Decimal(0) <= decimal_value <= Decimal(1)):
        raise InvalidProbability(f"probability must be in [0, 1], got {value!r}")
    quantized = decimal_value.quantize(Decimal("0.01"))
    if quantized != decimal_value:
        raise InvalidProbability(f"probability must have at most two decimals, got {value!r}")
    return float(quantized), f"{quantized:.2f}"


def validate_nonce(nonce: Any) -> str:
    if not isinstance(nonce, str) or not _NONCE_RE.match(nonce):
        raise InvalidNonce("nonce must be 8-128 alphanumeric characters")
    return nonce


def validate_reason(reason: Any) -> str:
    if not isinstance(reason, str) or not reason.strip():
        raise InvalidReason("reason must be a non-empty string")
    if "|" in reason:
        raise InvalidReason("reason must not contain '|' (it is the commit separator)")
    if len(reason) > 500:
        raise InvalidReason("reason must be at most 500 characters")
    return reason


def reason_hash(reason: str) -> str:
    return sha256_tag(reason.encode("utf-8"))


def compute_commit(question_id: str, miner_hotkey: str, probability: Any, reason: str, nonce: str) -> str:
    _, probability_str = normalize_probability(probability)
    validate_reason(reason)
    validate_nonce(nonce)
    safe_hotkey(miner_hotkey)
    preimage = "|".join([question_id, miner_hotkey, probability_str, reason, nonce])
    return sha256_tag(preimage.encode("utf-8"))


def new_submission(
    question: Question,
    miner_hotkey: str,
    probability: Any,
    reason: str,
    nonce: str,
    *,
    now: str,
    commit_block: int,
    stake: float,
    stake_snapshot_block: int | None = None,
) -> dict[str, Any]:
    """Build a Submission artifact (docs/interfaces.md section 2)."""
    safe_hotkey(miner_hotkey)
    probability_value, _ = normalize_probability(probability)
    validate_reason(reason)
    validate_nonce(nonce)
    if isinstance(commit_block, bool) or not isinstance(commit_block, int) or commit_block < 0:
        raise SubmissionError("commit_block must be a non-negative int")
    stake_block = commit_block if stake_snapshot_block is None else stake_snapshot_block
    if isinstance(stake_block, bool) or not isinstance(stake_block, int) or stake_block < 0:
        raise SubmissionError("stake_snapshot_block must be a non-negative int")
    if isinstance(stake, bool) or not isinstance(stake, (int, float)) or stake < 0:
        raise SubmissionError("stake must be a non-negative number")
    return {
        "question_id": question.id,
        "miner_hotkey": miner_hotkey,
        "commit": compute_commit(question.id, miner_hotkey, probability_value, reason, nonce),
        "committed_at": now,
        "commit_block": commit_block,
        "stake_snapshot_block": stake_block,
        "stake": round(float(stake), 9),
        "probability": None,
        "reason": None,
        "reason_hash": None,
        "nonce": None,
        "revealed_at": None,
        "valid": True,
    }


def commit(
    store: Store,
    question: Question,
    miner_hotkey: str,
    probability: Any,
    reason: str,
    nonce: str,
    *,
    now: str,
    commit_block: int,
    stake: float,
    replace: bool = False,
    stake_snapshot_block: int | None = None,
) -> dict[str, Any]:
    """Persist a commit. Returns the stored Submission artifact."""
    now_dt = parse_utc(now)
    if question.status == "draft":
        if now_dt < parse_utc(question.opens_at):
            raise QuestionNotOpen(f"{question.id} does not open until {question.opens_at}")
        question.transition("open", now)
        persist(store, question)
    if question.status != "open":
        raise QuestionClosed(f"{question.id} is {question.status}, not open")
    if now_dt < parse_utc(question.opens_at):
        raise QuestionNotOpen(f"{question.id} does not open until {question.opens_at}")
    if now_dt >= parse_utc(question.closes_at):
        question.transition("locked", now)
        persist(store, question)
        raise QuestionClosed(f"{question.id} closed at {question.closes_at}")

    existing = store.load_submission(question.id, miner_hotkey)
    if existing is not None:
        new_commit = compute_commit(question.id, miner_hotkey, probability, reason, nonce)
        if existing["commit"] == new_commit:
            raise DuplicateCommit(f"{miner_hotkey} already committed {new_commit}")
        if existing.get("revealed_at") is not None:
            raise DuplicateCommit(f"{miner_hotkey} already revealed; a commit cannot be replaced")
        if not replace:
            raise DuplicateCommit(
                f"{miner_hotkey} already has commit {existing['commit']}; pass replace=True to supersede it"
            )
        store.archive_submission(existing)
        store.journal_append(
            "commit_superseded",
            question.id,
            {"miner_hotkey": miner_hotkey, "old_commit": existing["commit"]},
            at=now,
        )

    submission = new_submission(
        question,
        miner_hotkey,
        probability,
        reason,
        nonce,
        now=now,
        commit_block=commit_block,
        stake=stake,
        stake_snapshot_block=stake_snapshot_block,
    )
    store.save_submission(submission, overwrite=existing is not None)
    store.journal_append(
        "committed",
        question.id,
        {"miner_hotkey": miner_hotkey, "commit": submission["commit"], "commit_block": commit_block},
        at=now,
    )
    return submission


def reveal(
    store: Store,
    question: Question,
    miner_hotkey: str,
    probability: Any,
    reason: str,
    nonce: str,
    *,
    now: str,
) -> dict[str, Any]:
    now_dt = parse_utc(now)
    if question.status in ("resolved", "void", "archived"):
        raise QuestionClosed(f"{question.id} is already settled ({question.status})")
    submission = store.load_submission(question.id, miner_hotkey)
    if submission is None:
        raise NoSubmission(f"{miner_hotkey} has no commit for {question.id}")
    if submission["probability"] is not None:
        raise AlreadyRevealed(f"{miner_hotkey} already revealed for {question.id}")
    if not submission["valid"]:
        raise RevealWindowClosed(f"{miner_hotkey}'s commit was already finalized invalid")

    closes = parse_utc(question.closes_at)
    window_end = closes + REVEAL_WINDOW
    if now_dt < closes:
        raise RevealBeforeClose(f"{question.id} closes at {question.closes_at}; reveal is not open yet")
    if now_dt >= window_end:
        raise RevealWindowClosed(f"reveal window for {question.id} ended at {format_utc(window_end)}")
    if question.status == "open":
        question.transition("locked", now)
        persist(store, question)

    _, probability_str = normalize_probability(probability)
    validate_reason(reason)
    validate_nonce(nonce)
    expected = submission["commit"]
    given = compute_commit(question.id, miner_hotkey, probability, reason, nonce)
    if given != expected:
        raise CommitMismatch(f"preimage does not match commit {expected}")

    reveal_time = format_utc(now_dt.replace(microsecond=0))
    submission = {
        **submission,
        "probability": float(probability_str),
        "reason": reason,
        "reason_hash": reason_hash(reason),
        "nonce": nonce,
        "revealed_at": reveal_time,
        "valid": True,
    }
    store.save_submission(submission, overwrite=True)
    store.journal_append(
        "revealed",
        question.id,
        {
            "miner_hotkey": miner_hotkey,
            "commit": expected,
            "probability": float(probability_str),
            "reason_hash": submission["reason_hash"],
        },
        at=now,
    )
    return submission


def finalize(store: Store, question: Question, *, now: str) -> list[dict[str, Any]]:
    """Mark unrevealed commits invalid once the reveal window has passed."""
    now_dt = parse_utc(now)
    if question.status in ("resolved", "void", "archived"):
        raise SubmissionError(f"{question.id} is already settled ({question.status})")
    closes = parse_utc(question.closes_at)
    if now_dt < closes + REVEAL_WINDOW:
        raise SubmissionError("reveal window is still open; nothing to finalize")
    changed = []
    for submission in store.list_submissions(question.id):
        if submission["probability"] is None and submission["valid"]:
            submission = {**submission, "valid": False}
            store.save_submission(submission, overwrite=True)
            store.journal_append(
                "reveal_timeout",
                question.id,
                {"miner_hotkey": submission["miner_hotkey"], "commit": submission["commit"]},
                at=now,
            )
            changed.append(submission)
    return changed


def check_commit_consistency(question: Question, submission: dict[str, Any]) -> list[str]:
    """Recompute the commit from the revealed fields; return human-readable errors."""
    errors: list[str] = []
    if submission["question_id"] != question.id:
        errors.append("submission.question_id does not match question")
    try:
        safe_hotkey(submission["miner_hotkey"])
    except Exception as exc:
        errors.append(f"bad hotkey: {exc}")
    if submission["probability"] is None:
        if submission["valid"]:
            errors.append("unrevealed submission is still marked valid")
        return errors
    try:
        expected = compute_commit(
            question.id,
            submission["miner_hotkey"],
            submission["probability"],
            submission["reason"],
            submission["nonce"],
        )
    except SubmissionError as exc:
        return errors + [f"revealed fields invalid: {exc}"]
    if expected != submission["commit"]:
        errors.append(f"commit mismatch: stored {submission['commit']} recomputes to {expected}")
    if submission["reason_hash"] != reason_hash(submission["reason"]):
        errors.append("reason_hash does not match reason")
    revealed_at = parse_utc(submission["revealed_at"])
    closes = parse_utc(question.closes_at)
    if not (closes <= revealed_at < closes + REVEAL_WINDOW):
        errors.append(f"revealed_at {submission['revealed_at']} is outside the reveal window")
    return errors
