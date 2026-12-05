"""Recompute a question end to end from primary artifacts.

``verify`` does not trust any derived file: it re-hashes the question, every
submission, the snapshot, the resolution, the scores and the journal, then
rebuilds the Brier table from Submission + Resolution and compares it to what
was stored. Any mismatch is reported, not fixed.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from .canonical import canonical_json, format_utc, now_utc, parse_utc
from .question import Question, compare
from .records import artifact_sha
from .resolution import (
    MAX_SNAPSHOT_DELAY,
    load_snapshot_artifact,
    snapshot_path_for,
)
from .scoring import compute_question_scores
from .store import Store, read_json, unseal, verify_journal
from .submission import REVEAL_WINDOW, check_commit_consistency, normalize_probability


class _Checks:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def add(self, name: str, ok: bool, detail: str = "") -> bool:
        self.items.append({"name": name, "ok": ok, "detail": detail})
        return ok


def _strip_seal(payload: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in payload.items() if key != "sha256"}


def verify_question(store: Store, question_id: str, *, now: str | None = None) -> dict[str, Any]:
    checked_at = now or format_utc(now_utc())
    try:
        return _verify_question(store, question_id, checked_at=checked_at)
    except Exception as exc:  # a broken seal is a verification result, not a crash
        return {
            "schema": 1,
            "question_id": question_id,
            "checked_at": checked_at,
            "ok": False,
            "checks": [{"name": "artifact_integrity", "ok": False, "detail": f"{type(exc).__name__}: {exc}"}],
            "errors": [f"{type(exc).__name__}: {exc}"],
        }


def _verify_question(store: Store, question_id: str, *, checked_at: str) -> dict[str, Any]:
    checks = _Checks()
    errors: list[str] = []

    journal_errors = verify_journal(store.journal_entries())
    checks.add("journal_chain", not journal_errors, "; ".join(journal_errors[:3]))
    errors.extend(journal_errors)

    raw_question = store.load_question(question_id)
    try:
        question = Question.from_dict(raw_question)
        checks.add("question_seal_and_model", True, f"status={question.status}")
    except Exception as exc:
        checks.add("question_seal_and_model", False, str(exc))
        errors.append(f"question: {exc}")
        return {"schema": 1, "question_id": question_id, "checked_at": checked_at, "ok": False, "checks": checks.items, "errors": errors}

    submissions = store.list_submissions(question_id)
    submission_ok = True
    submission_detail: list[str] = []
    for submission in submissions:
        problems = check_commit_consistency(question, submission)
        if submission["question_id"] != question_id:
            problems.append("submission.question_id mismatch")
        if submission["probability"] is not None:
            try:
                _, canonical_probability = normalize_probability(submission["probability"])
                if f"{Decimal(str(submission['probability'])):.2f}" != canonical_probability:
                    problems.append("probability is not stored with two decimals")
            except Exception as exc:
                problems.append(f"probability invalid: {exc}")
        revealed_at = submission.get("revealed_at")
        closes = parse_utc(question.closes_at)
        if revealed_at is None:
            if submission["valid"] and parse_utc(checked_at) >= closes + REVEAL_WINDOW:
                problems.append("unrevealed submission should be finalized invalid")
        else:
            moment = parse_utc(revealed_at)
            if not (closes <= moment < closes + REVEAL_WINDOW):
                problems.append(f"revealed_at {revealed_at} outside the 30 minute window")
        if problems:
            submission_ok = False
            submission_detail.extend(f"{submission['miner_hotkey']}: {p}" for p in problems)
    checks.add(
        "submissions_commit_and_window",
        submission_ok,
        f"{len(submissions)} submissions" + (("; " + "; ".join(submission_detail[:3])) if submission_detail else ""),
    )
    errors.extend(submission_detail)

    resolution = store.load_resolution(question_id)
    if resolution is None:
        checks.add("resolution_present", False, "no resolution file")
        errors.append("no resolution")
    else:
        checks.add("resolution_present", True, f"outcome={resolution['outcome']} void={resolution['void']}")
        checks.add(
            "resolution_only_when_due",
            parse_utc(resolution["resolved_at"]) >= parse_utc(question.resolves_at),
            f"resolved_at={resolution['resolved_at']}",
        )
        if parse_utc(resolution["resolved_at"]) < parse_utc(question.resolves_at):
            errors.append("resolution happened before resolves_at")

        snapshot_ok = True
        snapshot_note = ""
        snapshot = None
        try:
            snapshot_file = snapshot_path_for(store, resolution["source"]["path"])
            snapshot, snapshot_sha = load_snapshot_artifact(snapshot_file)
            if snapshot_sha != resolution["source"]["sha256"]:
                snapshot_ok = False
                snapshot_note = f"snapshot sha256 {snapshot_sha} != recorded {resolution['source']['sha256']}"
            elif snapshot["captured_at"] != resolution["source"]["captured_at"]:
                snapshot_ok = False
                snapshot_note = "snapshot captured_at differs from resolution source"
            else:
                captured = parse_utc(snapshot["captured_at"])
                resolves_at = parse_utc(question.resolves_at)
                if captured < resolves_at:
                    snapshot_ok = False
                    snapshot_note = f"snapshot captured before resolves_at ({snapshot['captured_at']})"
                if snapshot["date"] != resolves_at.date().isoformat():
                    snapshot_ok = False
                    snapshot_note = f"snapshot date {snapshot['date']} != resolves_at date"
                if captured > resolves_at + MAX_SNAPSHOT_DELAY and not resolution["void"]:
                    snapshot_ok = False
                    snapshot_note = "snapshot is more than 2h late but the question was not voided"
                snapshot_note = snapshot_note or f"captured_at={snapshot['captured_at']}"
        except Exception as exc:
            snapshot_ok = False
            snapshot_note = str(exc)
        checks.add("snapshot_integrity_and_timing", snapshot_ok, snapshot_note)
        if not snapshot_ok:
            errors.append(f"snapshot: {snapshot_note}")

        if snapshot is not None:
            observed_match = resolution["observed"] == snapshot_field(question, snapshot)
            checks.add("resolution_observed_matches_snapshot", observed_match, f"observed={resolution['observed']}")
            if not observed_match:
                errors.append("resolution.observed does not match the snapshot")
            expected_outcome = None
            expected_void = resolution["void"]
            if not expected_void:
                value = snapshot_field(question, snapshot)
                expected_outcome = 1 if compare(question.resolution_rule.op, value, question.resolution_rule.threshold) else 0
            checks.add(
                "resolution_outcome_recomputes",
                resolution["outcome"] == expected_outcome,
                f"stored={resolution['outcome']} recomputed={expected_outcome}",
            )
            if resolution["outcome"] != expected_outcome:
                errors.append("resolution.outcome does not recompute from the snapshot")
            if resolution["void"] and resolution["outcome"] is not None:
                checks.add("void_has_null_outcome", False, "void resolution must have outcome=null")
                errors.append("void resolution has a non-null outcome")
            else:
                checks.add("void_has_null_outcome", True)

        checks.add(
            "question_status_matches_resolution",
            question.status == ("void" if resolution["void"] else "resolved"),
            f"status={question.status}",
        )
        if question.status != ("void" if resolution["void"] else "resolved"):
            errors.append(f"question status {question.status} does not match resolution")

    scores = store.load_scores(question_id)
    if scores is None:
        checks.add("scores_present", False, "no scores file")
        errors.append("no scores")
    else:
        checks.add("scores_present", True, f"{len(scores['scores'])} scores")
        if resolution is not None:
            recomputed = compute_question_scores(
                question,
                _strip_seal(resolution),
                submissions,
                computed_at=scores["computed_at"],
                stake_cap_tao=scores["params"]["stake_cap_tao"],
            )
            stored = _strip_seal(scores)
            same = canonical_json(stored) == canonical_json(recomputed)
            checks.add("scores_recompute_from_primary", same, "" if same else "recomputed table differs")
            if not same:
                errors.append("scores do not recompute from Submission + Resolution")
            if scores["scores"]:
                weight_sum = sum(Decimal(str(row["weight"])) for row in scores["scores"])
                checks.add(
                    "score_weights_sum_to_one",
                    abs(weight_sum - Decimal(1)) <= Decimal("0.000001"),
                    f"sum={weight_sum}",
                )
                if abs(weight_sum - Decimal(1)) > Decimal("0.000001"):
                    errors.append(f"score weights sum to {weight_sum}")
            expected_n = 0 if resolution["void"] else len(
                [s for s in submissions if s.get("valid") and s.get("probability") is not None]
            )
            checks.add("score_count", len(scores["scores"]) == expected_n, f"n={len(scores['scores'])} expected={expected_n}")
            if len(scores["scores"]) != expected_n:
                errors.append("score count does not match valid reveals")

    record = store.load_record(question_id)
    if record is None:
        checks.add("record_present", False, "no record file")
        errors.append("no record")
    else:
        checks.add("record_present", True, f"recorded_at={record['recorded_at']}")
        expected = {
            "question": artifact_sha(store.question_path(question_id)),
            "resolution": artifact_sha(store.resolution_path(question_id))
            if store.resolution_path(question_id).exists()
            else None,
            "scores": artifact_sha(store.scores_path(question_id))
            if store.scores_path(question_id).exists()
            else None,
            "snapshot": (resolution or {}).get("source", {}).get("sha256"),
        }
        mismatches = [
            key
            for key, value in expected.items()
            if value is not None and record.get(f"{key}_sha256") != value
        ]
        checks.add("record_hashes_match_artifacts", not mismatches, ",".join(mismatches))
        errors.extend(f"record.{key}_sha256 does not match the artifact" for key in mismatches)
        record_sha = artifact_sha(store.record_path(question_id))
        record_events = [e for e in store.journal_for(question_id) if e["event"] == "recorded"]
        checks.add(
            "record_in_journal",
            bool(record_events) and record_events[-1]["data"].get("record_sha256") == record_sha,
            "",
        )
        if not record_events or record_events[-1]["data"].get("record_sha256") != record_sha:
            errors.append("record is not journaled with the same sha256")

    return {
        "schema": 1,
        "question_id": question_id,
        "checked_at": checked_at,
        "ok": not errors,
        "checks": checks.items,
        "errors": errors,
    }


def snapshot_field(question: Question, snapshot: dict[str, Any]) -> Any:
    """The raw value the question resolves against, or None when it cannot."""
    rule = question.resolution_rule
    if rule.kind == "chain_field":
        subnet = snapshot["subnets"].get(str(rule.netuid))
        if subnet is None or not subnet.get("exists"):
            return None
        return subnet.get(rule.field)
    entry = snapshot["prices"].get(rule.pair)
    if entry is None or not entry.get("window_closed") or entry.get("date") != rule.date:
        return None
    return entry.get("close")


def verify_all(store: Store, *, now: str | None = None) -> dict[str, Any]:
    questions = store.list_questions()
    reports = [verify_question(store, q["id"], now=now) for q in questions]
    skipped = store.count_question_files() - len(questions)
    return {
        "schema": 1,
        "checked_at": now or format_utc(now_utc()),
        "ok": all(report["ok"] for report in reports),
        "n_questions": len(reports),
        "skipped_unsealed": skipped,
        "note": "unsealed schema-2 registry files are validated by the questions-v2 command",
        "reports": reports,
    }


def verify_journal_only(store: Store) -> list[str]:
    return verify_journal(store.journal_entries())


def read_artifact_payload(path: str | Any) -> dict[str, Any]:
    return unseal(read_json(path))
