"""Recompute a question from its signed records (contract v2 §11).

The verifier trusts neither the derived resolution/scores JSON nor the operator
log. It re-verifies every sr25519 signature, rebuilds the score table from the
Commit/Reveal/Resolution records, and checks that scores exist only after a
finalized resolution.
"""

from __future__ import annotations

from typing import Any

from taotell.subnet.canonical import digest, format_utc, parse_utc
from taotell.subnet.protocol import verify_record

from .eligibility import annotate
from .questions_v2 import (
    QuestionSchemaError,
    state_from_snapshot,
    validate_question_document,
)
from .records import load_question_document
from .resolution import (
    latest_resolution,
    load_snapshot_artifact,
    snapshot_path_for,
    verify_attestations,
)
from .scoring import compute_question_scores
from .store import Store, latest_score_records
from .submission import (
    SubmissionError,
    check_commit_consistency,
    question_chain_id,
    revealed_submissions,
    unrevealed_submissions,
)


class _Checks:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = []

    def add(self, name: str, ok: bool, detail: str = "", *, pending: bool = False) -> bool:
        item = {"name": name, "ok": ok, "detail": detail}
        if pending:
            item["pending"] = True
        self.items.append(item)
        return ok


def verify_question(store: Store, question_id: str, *, now: str | None = None) -> dict[str, Any]:
    checked_at = now or format_utc(__import__("datetime").datetime.now().astimezone())
    try:
        return _verify_question(store, question_id, checked_at=checked_at)
    except Exception as exc:  # noqa: BLE001 - a broken artifact is a result, not a crash
        return {
            "schema": 2,
            "question_id": question_id,
            "checked_at": checked_at,
            "ok": False,
            "pending": False,
            "checks": [{"name": "artifact_integrity", "ok": False, "detail": f"{type(exc).__name__}: {exc}"}],
            "errors": [f"{type(exc).__name__}: {exc}"],
        }


def _verify_question(store: Store, question_id: str, *, checked_at: str) -> dict[str, Any]:
    checks = _Checks()
    errors: list[str] = []

    journal = store.records.verify()
    checks.add("record_store_and_journal", journal["ok"], "; ".join(journal["problems"][:3]))
    errors.extend(journal["problems"])

    question = load_question_document(store, question_id)
    # A sealed question is published evidence signed under an earlier revision;
    # it is immutable, so a field the current schema requires is not an error in
    # the record set. Runtime (plain) stores must satisfy the current schema.
    sealed_evidence = store.is_question_sealed(question_id)
    domain_problems: list[str] = []
    try:
        validate_question_document(question)
    except QuestionSchemaError as exc:
        checks.add("question_document", False, "; ".join(exc.errors[:3]))
        errors.extend(exc.errors)
        return {
            "schema": 2,
            "question_id": question_id,
            "checked_at": checked_at,
            "ok": False,
            "pending": False,
            "checks": checks.items,
            "errors": errors,
            "unrevealed": [],
        }
    try:
        question_domain = question_chain_id(question)
    except SubmissionError as exc:
        question_domain = None
        if not sealed_evidence:
            domain_problems.append(str(exc))
    checks.add("question_document", True, f"chain_id={question_domain}")

    commits = store.records.records(question_id, {"commit"})
    reveals = {record["submission_id"]: record for record in store.records.records(question_id, {"reveal"})}
    record_errors: list[str] = []
    for commit in commits:
        problems = check_commit_consistency(question, commit, reveals.get(commit["submission_id"]))
        record_errors.extend(f"{commit['miner_hotkey']}: {problem}" for problem in problems)
    checks.add("commit_and_reveal_signatures", not record_errors, "; ".join(record_errors[:3]))
    errors.extend(record_errors)

    unrevealed = [
        {
            "miner_hotkey": record["miner_hotkey"],
            "commit_id": record["id"],
            "status": "unrevealed",
        }
        for record in unrevealed_submissions(store, question)
    ]
    checks.add(
        "unrevealed_commits",
        True,
        f"{len(unrevealed)} invalid/unrevealed commit(s); no score, next-round cooldown",
    )

    resolution = latest_resolution(store, question_id)
    snapshot = None
    checked_at_dt = parse_utc(checked_at)
    resolves_at_dt = parse_utc(question.get("resolves_at"))
    pending = False
    pending_reason = ""
    if resolution is None:
        if resolves_at_dt is not None and checked_at_dt is not None and checked_at_dt < resolves_at_dt:
            pending = True
            pending_reason = f"before resolves_at ({question['resolves_at']}); not settled yet"
            checks.add("resolution_present", True, pending_reason, pending=True)
        else:
            checks.add("resolution_present", False, "no resolution record")
            errors.append("no resolution")
    else:
        checks.add("resolution_present", True, f"status={resolution.get('status')}")
        if question_domain is not None and resolution.get("chain_id") != question_domain:
            domain_problems.append(
                f"resolution chain_id {resolution.get('chain_id')!r} != "
                f"question domain {question_domain!r}"
            )
        try:
            verify_record(resolution)
            checks.add("resolution_signature", True, resolution["id"])
        except Exception as exc:  # noqa: BLE001
            checks.add("resolution_signature", False, str(exc))
            errors.append(f"resolution signature: {exc}")
        if not verify_attestations(resolution):
            checks.add("resolution_attestation", False, "no valid attestation")
            errors.append("resolution has no valid validator attestation")
        else:
            checks.add("resolution_attestation", True)
        checks.add(
            "resolution_only_after_resolves_at",
            parse_utc(resolution["proposed_at"]) >= parse_utc(question["resolves_at"]),
            resolution["proposed_at"],
        )
        try:
            snapshot_path = snapshot_path_for(store, resolution["source_snapshot"]["path"])
            snapshot, snapshot_sha, snapshot_state_hash = load_snapshot_artifact(snapshot_path)
            snapshot_domain = snapshot.get("chain_id") or snapshot.get("network")
            if question_domain is not None and str(snapshot_domain) != question_domain:
                domain_problems.append(
                    f"snapshot chain_id {snapshot_domain!r} != question domain {question_domain!r}"
                )
            state = state_from_snapshot(snapshot)
            source_ok = snapshot_sha == resolution["source_snapshot"]["sha256"]
            checks.add("snapshot_integrity", source_ok, snapshot_sha if source_ok else "sha256 mismatch")
            if not source_ok:
                errors.append("snapshot sha256 differs from the resolution")
            state_ok = snapshot_state_hash == resolution["source_snapshot"]["state_hash"]
            checks.add("snapshot_state_hash", state_ok)
            if not state_ok:
                errors.append("snapshot state hash differs from the resolution")
            from .questions_v2 import settle

            recomputed = settle(question, state, validate=False)
            observed_ok = (
                recomputed["observed_value"] == resolution["observed"]["value"]
                and recomputed["outcome"] == resolution["outcome"]
                and recomputed["void"] == resolution["void"]
            )
            checks.add("resolution_recomputes", observed_ok)
            if not observed_ok:
                errors.append("resolution does not recompute from the source snapshot")
        except Exception as exc:  # noqa: BLE001
            checks.add("snapshot_integrity", False, str(exc))
            errors.append(f"snapshot: {exc}")

        if resolution.get("status") == "finalized":
            checks.add("resolution_has_finalized_at", bool(resolution.get("finalized_at")))
            if not resolution.get("finalized_at"):
                errors.append("finalized resolution has no finalized_at")
        elif resolution.get("status") == "proposed":
            dispute_end = parse_utc(resolution.get("dispute_window_ends_at"))
            if dispute_end is not None and checked_at_dt is not None and checked_at_dt < dispute_end:
                pending = True
                pending_reason = (
                    f"proposed; dispute window ends {resolution['dispute_window_ends_at']}"
                )

    scores_view = store.load_scores(question_id)
    score_records_all = store.records.records(question_id, {"score"})
    score_records = latest_score_records(score_records_all)
    if scores_view is None and not score_records:
        if pending:
            checks.add(
                "scores_present",
                True,
                "pending: scores are written only after the resolution is finalized",
                pending=True,
            )
        else:
            revealed = revealed_submissions(store, question)
            audit = annotate(
                store,
                question,
                [
                    {
                        "miner_hotkey": item["reveal"]["miner_hotkey"],
                        "probability_bp": int(item["reveal"]["probability_bp"]),
                        "stake_rao": 0,
                    }
                    for item in revealed
                ],
            )
            eligible = [row for row in audit if row["eligible"]]
            if (
                resolution is not None
                and resolution.get("status") in ("finalized", "settled")
                and (resolution.get("void") or not eligible)
            ):
                # A finalized question with zero revealed submissions, or only
                # cooled/eliminated revealed submissions (or VOID), legitimately
                # has zero Score records. Revealed-eligible-but-unscored fails.
                detail = (
                    "finalized with 0 eligible revealed submissions; no scores exist"
                    if revealed
                    else "finalized with 0 revealed submissions; no scores exist"
                )
                checks.add("scores_present", True, detail)
            else:
                checks.add("scores_present", False, "no scores")
                errors.append("no scores")
    else:
        checks.add(
            "scores_present",
            True,
            f"{len(score_records)} latest per miner from {len(score_records_all)} signed scores",
        )
        if resolution is None or resolution.get("status") != "finalized":
            checks.add("scores_after_finalization", False, "scores exist without a finalized resolution")
            errors.append("scores exist before the resolution is finalized")
        else:
            checks.add("scores_after_finalization", True)
            revealed = revealed_submissions(store, question)
            stakes = {record["miner_hotkey"]: int(record["stake_rao"]) for record in score_records}
            submissions = [
                {
                    "miner_hotkey": item["reveal"]["miner_hotkey"],
                    "probability_bp": int(item["reveal"]["probability_bp"]),
                    "stake_rao": stakes.get(item["reveal"]["miner_hotkey"], 0),
                }
                for item in revealed
            ]
            submissions = [row for row in annotate(store, question, submissions) if row["eligible"]]
            computed_at = (
                scores_view["computed_at"]
                if scores_view is not None
                else score_records[0]["computed_at"]
            )
            recomputed = compute_question_scores(
                question, resolution, submissions, computed_at=computed_at
            )
            stored = [
                {
                    "type": "score",
                    "schema": 2,
                    **{
                        key: value
                        for key, value in row.items()
                        if key not in ("id", "signature")
                    },
                }
                for row in score_records
            ]
            fields = ("question_id", "miner_hotkey", "probability_bp", "outcome", "brier_bp", "score_bp", "stake_rao", "resolution_id")
            same = sorted(
                ({key: row[key] for key in fields} for row in stored),
                key=lambda row: row["miner_hotkey"],
            ) == sorted(
                ({key: row[key] for key in fields} for row in recomputed["scores"]),
                key=lambda row: row["miner_hotkey"],
            )
            checks.add(
                "scores_recompute_from_records",
                same,
                "" if same else f"stored={stored} recomputed={recomputed['scores']}",
            )
            if not same:
                errors.append("score records do not recompute from commits, reveals and the resolution")
            for record in score_records_all:
                try:
                    verify_record(record)
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"score signature {record.get('id')}: {exc}")
                recorded_domain = record.get("chain_id")
                if recorded_domain is None:
                    if not sealed_evidence:
                        domain_problems.append(
                            f"score {record.get('id')} has no chain_id"
                        )
                elif question_domain is not None and str(recorded_domain) != question_domain:
                    domain_problems.append(
                        f"score {record.get('id')} chain_id {recorded_domain!r} != "
                        f"question domain {question_domain!r}"
                    )

    legacy_missing = (
        sealed_evidence
        and not domain_problems
        and any(record.get("chain_id") is None for record in score_records_all)
    )
    checks.add(
        "record_domain",
        not domain_problems,
        "; ".join(domain_problems[:3])
        if domain_problems
        else (
            "legacy sealed evidence: score records predate chain_id"
            if legacy_missing
            else ""
        ),
    )
    errors.extend(domain_problems)

    record = store.load_record(question_id)
    if record is None:
        if store.is_question_sealed(question_id):
            checks.add("evidence_record_present", True, "legacy sealed question; join not required")
        elif pending:
            checks.add(
                "evidence_record_present",
                True,
                "pending: the evidence join is written with the settlement",
                pending=True,
            )
        else:
            checks.add("evidence_record_present", False, "runtime store has no evidence join")
            errors.append("no evidence record for plain runtime question")
    elif resolution is not None:
        matches = (
            record.get("resolution_id") == resolution.get("id")
            and record.get("question_sha256") == digest(question)
        )
        checks.add("evidence_record_matches", matches)
        if not matches:
            errors.append("evidence record does not point at the current resolution/question")

    pending = pending and not errors
    return {
        "schema": 2,
        "question_id": question_id,
        "checked_at": checked_at,
        "ok": not errors,
        "pending": pending,
        "pending_reason": pending_reason or None,
        "checks": checks.items,
        "errors": errors,
        "unrevealed": unrevealed,
    }


def verify_all(store: Store, *, now: str | None = None) -> dict[str, Any]:
    questions = store.list_questions()
    reports = [verify_question(store, question["id"], now=now) for question in questions]
    pending = [report for report in reports if report.get("pending")]
    failed = [report for report in reports if not report["ok"]]
    return {
        "schema": 2,
        "checked_at": now or format_utc(__import__("datetime").datetime.now().astimezone()),
        "ok": all(report["ok"] for report in reports),
        "n_questions": len(reports),
        "n_pending": len(pending),
        "n_failed": len(failed),
        "pending": [report["question_id"] for report in pending],
        "reports": reports,
    }
