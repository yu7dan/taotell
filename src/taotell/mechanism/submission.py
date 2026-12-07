"""Commit and reveal using the contract v2 primitives.

There is no mechanism-specific hash here. A commit is exactly
:func:`taotell.subnet.protocol.build_commit`:

    commit = sha256(canonical_json({
      domain, chain_id, question_id, miner_hotkey, probability_bp, reason, nonce
    }))

and every commit/reveal is an sr25519-signed record envelope stored by
:class:`taotell.subnet.store.RecordStore`. See ``docs/interfaces.md`` §2
(Commit), §3 (Reveal) and §4 (Record envelope).

Times follow the question: commit before ``closes_at``, reveal in
``[closes_at, reveal_ends_at)``. Anything else is rejected by the protocol
module, not re-implemented here.
"""

from __future__ import annotations

import secrets
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from taotell.subnet.canonical import format_utc, parse_utc
from taotell.subnet.protocol import (
    ProtocolError,
    build_commit,
    build_reveal,
    commit_hash,
    new_nonce,
    verify_record,
    verify_reveal,
)

from .store import Store, safe_hotkey


class SubmissionError(ValueError):
    pass


class InvalidProbability(SubmissionError):
    pass


class InvalidReason(SubmissionError):
    pass


class NoSubmission(SubmissionError):
    pass


class AlreadyRevealed(SubmissionError):
    pass


def question_chain_id(question: dict[str, Any]) -> str:
    """The replay domain frozen in the question document (contract v2 §1/§7).

    Only fields of the question are read: the top-level ``chain_id`` a registry
    question declares, or — for a chain-sourced question that omits it —
    ``resolution_source.chain_id``. Nothing is derived from a venue name and no
    network is assumed: a question that declares no domain is refused. See
    ``reviews/001-price-question-chain-id.md``.
    """
    declared = question.get("chain_id")
    source = question.get("resolution_source") or {}
    source_chain = source.get("chain_id") if isinstance(source, dict) else None
    if declared:
        if source_chain and str(source_chain) != str(declared):
            raise SubmissionError(
                f"question chain_id {declared!r} disagrees with "
                f"resolution_source.chain_id {source_chain!r}"
            )
        return str(declared)
    if source_chain:
        return str(source_chain)
    raise SubmissionError("question has no chain_id; contract v2 needs one in every signature")


def protocol_question(question: dict[str, Any]) -> dict[str, Any]:
    """Question view with the top-level ``chain_id`` the protocol expects."""
    return {**question, "chain_id": question_chain_id(question)}


def probability_to_bp(value: Any) -> int:
    """Accept ``0.72`` or ``7200`` and return integer basis points."""
    if isinstance(value, bool) or value is None:
        raise InvalidProbability(f"probability must be a number, got {value!r}")
    if isinstance(value, int):
        if 0 <= value <= 10000:
            return value
        raise InvalidProbability(f"integer probabilities are basis points 0..10000, got {value!r}")
    try:
        parsed = Decimal(str(value))
    except InvalidOperation as exc:
        raise InvalidProbability(f"probability is not a number: {value!r}") from exc
    if not parsed.is_finite() or not 0 <= parsed <= 1:
        raise InvalidProbability(f"probability must be in [0, 1], got {value!r}")
    quantized = parsed.quantize(Decimal("0.0001"))
    if quantized != parsed:
        raise InvalidProbability(f"probability may have at most four decimals, got {value!r}")
    return int(quantized * 10000)


def normalize_probability(value: Any) -> tuple[int, str]:
    """Return ``(probability_bp, "0.72")`` for display and hashing."""
    bp = probability_to_bp(value)
    return bp, f"{bp // 100:02d}.{bp % 100:02d}"


def validate_reason(reason: Any) -> str:
    if not isinstance(reason, str) or not reason.strip():
        raise InvalidReason("reason must be a non-empty string")
    if len(reason) > 500:
        raise InvalidReason("reason must be at most 500 characters")
    return reason


def _moment(value: str | datetime | None) -> datetime:
    if value is None:
        from .canonical import now_utc

        return now_utc()
    if isinstance(value, datetime):
        if value.tzinfo is None:
            raise SubmissionError("naive datetimes are rejected; attach timezone.utc")
        return value
    return parse_utc(value)


def new_submission_id() -> str:
    """Opaque 32-hex-character handle chosen by the miner (contract §2)."""
    return secrets.token_hex(16)


def commit(
    store: Store,
    question: dict[str, Any],
    keypair: Any,
    probability: Any,
    reason: str,
    nonce: str | None = None,
    *,
    now: str | datetime | None = None,
    anchor: str = "validator_log",
    tx_hash: str | None = None,
    submission_id: str | None = None,
) -> dict[str, Any]:
    """Build, sign and append the next Commit version.

    ``submission_id`` is stable across versions: omit it and the previous
    version's handle is reused (or a new handle is minted on the first commit).
    """
    protocol_q = protocol_question(question)
    miner_hotkey = safe_hotkey(keypair.ss58_address)
    probability_bp = probability_to_bp(probability)
    validate_reason(reason)
    nonce = nonce or new_nonce()
    moment = _moment(now)
    closes = parse_utc(protocol_q["closes_at"])
    if moment >= closes:
        raise ProtocolError("question_closed", "question is closed", question_id=question["id"])

    latest = store.records.latest_commit(question["id"], miner_hotkey, closes)
    commit_hash_value = commit_hash(
        chain_id=protocol_q["chain_id"],
        question_id=question["id"],
        miner_hotkey=miner_hotkey,
        probability_bp=probability_bp,
        reason=reason,
        nonce=nonce,
    )
    submission_id = submission_id or (latest["submission_id"] if latest else None) or new_submission_id()
    for existing in commits(store, question["id"]):
        if (
            existing.get("submission_id") == submission_id
            and existing.get("commit") == commit_hash_value
            and existing.get("miner_hotkey") == miner_hotkey
        ):
            return existing
    version = 1 if latest is None else int(latest["version"]) + 1
    replaces_id = None if latest is None else latest["id"]
    record = build_commit(
        question=protocol_q,
        miner_hotkey=miner_hotkey,
        probability_bp=probability_bp,
        reason=reason,
        nonce=nonce,
        created_at=moment,
        version=version,
        replaces_id=replaces_id,
        submission_id=submission_id,
        keypair=keypair,
        anchor=anchor,
        tx_hash=tx_hash,
    )
    store.records.append(record)
    store.journal_append(
        "commit",
        question["id"],
        {"miner_hotkey": miner_hotkey, "submission_id": submission_id, "version": version},
        at=format_utc(moment),
    )
    return record


def reveal(
    store: Store,
    question: dict[str, Any],
    keypair: Any,
    submission_id: str,
    probability: Any,
    reason: str,
    nonce: str,
    *,
    now: str | datetime | None = None,
) -> dict[str, Any]:
    """Build, sign and append a Reveal for ``submission_id``."""
    protocol_q = protocol_question(question)
    miner_hotkey = safe_hotkey(keypair.ss58_address)
    candidates = [
        record
        for record in commits(store, question["id"])
        if record.get("submission_id") == submission_id
        and record.get("miner_hotkey") == miner_hotkey
    ]
    if not candidates:
        raise NoSubmission(f"no commit {submission_id} for {question['id']}")
    commit_record = max(candidates, key=lambda record: (int(record["version"]), record["created_at"]))
    if commit_record.get("schema") != 2:
        raise SubmissionError("only schema-2 commits can be revealed")
    closes = parse_utc(question["closes_at"])
    latest = store.records.latest_commit(question["id"], miner_hotkey, closes)
    if latest is None or latest["id"] != commit_record["id"]:
        raise SubmissionError("reveal must target the latest commit version before closes_at")
    existing = store.records.reveal_for_submission(question["id"], submission_id)
    if existing is not None:
        return existing
    moment = _moment(now)
    if moment < closes:
        raise SubmissionError(f"reveal is not open until closes_at {question['closes_at']}")
    record = build_reveal(
        commit_record=commit_record,
        probability_bp=probability_to_bp(probability),
        reason=validate_reason(reason),
        nonce=nonce,
        created_at=moment,
        miner_hotkey=miner_hotkey,
        keypair=keypair,
    )
    verify_reveal(commit_record=commit_record, reveal_record=record, question=protocol_q)
    store.records.append(record)
    store.journal_append(
        "reveal",
        question["id"],
        {"miner_hotkey": miner_hotkey, "submission_id": submission_id},
        at=format_utc(moment),
    )
    return record


def commits(store: Store, question_id: str) -> list[dict[str, Any]]:
    return store.records.records(question_id, {"commit"})


def reveals(store: Store, question_id: str) -> list[dict[str, Any]]:
    return store.records.records(question_id, {"reveal"})


def pair_problem(
    question: dict[str, Any], commit_record: dict[str, Any], reveal_record: dict[str, Any]
) -> str | None:
    """Why a reveal does not pair with a commit, or ``None`` when it does.

    The pair must agree on ``submission_id``, ``version`` (when the reveal
    carries it) and ``schema``, and the reveal must recompute the commit
    preimage. A schema-1 reveal therefore cannot score a schema-2 commit.
    """
    if commit_record.get("schema") != 2 or reveal_record.get("schema") != 2:
        return "commit/reveal schema mismatch"
    try:
        expected_domain = question_chain_id(question)
    except SubmissionError:
        return "question has no chain_id"
    if commit_record.get("chain_id") != expected_domain:
        return "commit signed for another chain"
    for field in ("question_id", "submission_id", "miner_hotkey"):
        if reveal_record.get(field) != commit_record.get(field):
            return f"reveal {field} does not match the commit"
    if reveal_record.get("version") not in (None, commit_record.get("version")):
        return "reveal version does not match the commit"
    if reveal_record.get("commit_id") not in (None, commit_record.get("id")):
        return "reveal commit_id does not match the commit"
    expected = commit_hash(
        chain_id=commit_record["chain_id"],
        question_id=commit_record["question_id"],
        miner_hotkey=commit_record["miner_hotkey"],
        probability_bp=int(reveal_record["probability_bp"]),
        reason=reveal_record["reason"],
        nonce=reveal_record["nonce"],
    )
    if expected != commit_record.get("commit"):
        return "reveal preimage does not match the commit"
    return None


def revealed_submissions(store: Store, question: dict[str, Any]) -> list[dict[str, Any]]:
    """Latest commit per hotkey with a valid, same-version reveal in the window."""
    closes = parse_utc(question["closes_at"])
    reveal_ends = parse_utc(question["reveal_ends_at"])
    by_submission = {record["submission_id"]: record for record in reveals(store, question["id"])}
    latest_commits: dict[str, dict[str, Any]] = {}
    for commit_record in commits(store, question["id"]):
        if parse_utc(commit_record["created_at"]) >= closes:
            continue
        hotkey = commit_record["miner_hotkey"]
        current = latest_commits.get(hotkey)
        if current is None or int(commit_record["version"]) > int(current["version"]):
            latest_commits[hotkey] = commit_record
    found: list[dict[str, Any]] = []
    for commit_record in latest_commits.values():
        reveal_record = by_submission.get(commit_record["submission_id"])
        if reveal_record is None:
            continue
        revealed_at = parse_utc(reveal_record["created_at"])
        if revealed_at < closes or revealed_at >= reveal_ends:
            continue
        if pair_problem(question, commit_record, reveal_record) is not None:
            continue
        found.append({"commit": commit_record, "reveal": reveal_record})
    return sorted(found, key=lambda item: item["commit"]["miner_hotkey"])


def unrevealed_submissions(store: Store, question: dict[str, Any]) -> list[dict[str, Any]]:
    """Latest commit per hotkey with no valid reveal; these score nothing."""
    revealed = {item["commit"]["miner_hotkey"] for item in revealed_submissions(store, question)}
    closes = parse_utc(question["closes_at"])
    latest: dict[str, dict[str, Any]] = {}
    for commit_record in commits(store, question["id"]):
        if parse_utc(commit_record["created_at"]) >= closes:
            continue
        hotkey = commit_record["miner_hotkey"]
        current = latest.get(hotkey)
        if current is None or int(commit_record["version"]) > int(current["version"]):
            latest[hotkey] = commit_record
    return [record for hotkey, record in latest.items() if hotkey not in revealed]


def check_commit_consistency(
    question: dict[str, Any], commit_record: dict[str, Any], reveal_record: dict[str, Any] | None
) -> list[str]:
    """Recompute a signed commit/reveal pair; return human-readable problems."""
    errors: list[str] = []
    try:
        verify_record(commit_record)
    except ProtocolError as exc:
        errors.append(f"commit record: {exc}")
    if commit_record.get("question_id") != question["id"]:
        errors.append("commit.question_id mismatch")
    try:
        expected_domain = question_chain_id(question)
    except SubmissionError as exc:
        errors.append(str(exc))
        expected_domain = None
    if expected_domain is not None and commit_record.get("chain_id") != expected_domain:
        errors.append(
            "commit signed for another chain: "
            f"{commit_record.get('chain_id')!r} != {expected_domain!r}"
        )
    if reveal_record is None:
        # A commit without a reveal is a legal lifecycle state: the submission
        # is invalid, scores nothing and triggers the next-round cooldown.
        # Verification reports it as a note, not an integrity error.
        return errors
    try:
        verify_record(reveal_record)
        verify_reveal(
            commit_record=commit_record,
            reveal_record=reveal_record,
            question=protocol_question(question),
        )
        if parse_utc(reveal_record["created_at"]) < parse_utc(question["closes_at"]):
            errors.append("reveal created before closes_at")
        problem = pair_problem(question, commit_record, reveal_record)
        if problem:
            errors.append(problem)
    except ProtocolError as exc:
        errors.append(f"reveal: {exc}")
    return errors
