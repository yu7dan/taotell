"""Persist scores, records, and the aggregate views built from them."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .aggregate import cluster_hotkeys, miner_aggregates, validator_weights
from .canonical import format_utc, now_utc, parse_utc
from .question import Question
from .scoring import DEFAULT_STAKE_CAP_TAO, compute_question_scores
from .store import AlreadyExists, Store, read_json


class RecordError(RuntimeError):
    pass


def artifact_sha(path: str | Path) -> str:
    path = Path(path)
    if not path.exists():
        raise RecordError(f"missing artifact {path}")
    sealed = read_json(path)
    if "sha256" not in sealed:
        raise RecordError(f"artifact {path} has no sha256")
    return sealed["sha256"]


def load_question(store: Store, question_id: str) -> Question:
    return Question.from_dict(store.load_question(question_id))


def score_question(
    store: Store,
    question_id: str,
    *,
    now: str | None = None,
    stake_cap_tao: float = DEFAULT_STAKE_CAP_TAO,
    force: bool = False,
) -> dict[str, Any]:
    question = load_question(store, question_id)
    resolution = store.load_resolution(question_id)
    if resolution is None:
        raise RecordError(f"{question_id} has no resolution")
    submissions = store.list_submissions(question_id)
    computed_at = now or format_utc(now_utc())
    payload = compute_question_scores(
        question, resolution, submissions, computed_at=computed_at, stake_cap_tao=stake_cap_tao
    )
    try:
        sha = store.save_scores(question_id, payload, overwrite=force)
    except AlreadyExists as exc:
        raise RecordError(f"{question_id} already has scores; use force to recompute") from exc
    store.journal_append(
        "scored",
        question_id,
        {
            "n_scores": len(payload["scores"]),
            "void": payload["void"],
            "scores_sha256": sha,
            "stake_cap_tao": float(stake_cap_tao),
        },
        at=computed_at,
    )
    payload["sha256"] = sha
    return payload


def record_question(store: Store, question_id: str, *, now: str | None = None, force: bool = False) -> dict[str, Any]:
    scores = store.load_scores(question_id)
    resolution = store.load_resolution(question_id)
    if scores is None:
        raise RecordError(f"{question_id} has no scores; run score first")
    if resolution is None:
        raise RecordError(f"{question_id} has no resolution")
    question = load_question(store, question_id)

    recorded_at = now or format_utc(now_utc())
    parse_utc(recorded_at)
    artifacts = {
        "question": artifact_sha(store.question_path(question_id)),
        "snapshot": resolution["source"]["sha256"],
        "resolution": artifact_sha(store.resolution_path(question_id)),
        "scores": artifact_sha(store.scores_path(question_id)),
    }
    payload = {
        "schema": 1,
        "question_id": question_id,
        "recorded_at": recorded_at,
        "question_sha256": artifacts["question"],
        "snapshot_sha256": artifacts["snapshot"],
        "resolution_sha256": artifacts["resolution"],
        "scores_sha256": artifacts["scores"],
        "outcome": resolution["outcome"],
        "void": resolution["void"],
        "observed": resolution["observed"],
        "n_scores": len(scores["scores"]),
        "summary": scores["summary"],
        "resolution": resolution,
        "scores": scores["scores"],
        "question": question.to_dict(),
    }
    try:
        sha = store.save_record(question_id, payload, overwrite=force)
    except AlreadyExists as exc:
        raise RecordError(f"{question_id} already has a record; use force to rewrite it") from exc
    store.journal_append(
        "recorded",
        question_id,
        {
            "record_sha256": sha,
            "question_sha256": artifacts["question"],
            "snapshot_sha256": artifacts["snapshot"],
            "resolution_sha256": artifacts["resolution"],
            "scores_sha256": artifacts["scores"],
            "n_scores": len(scores["scores"]),
        },
        at=recorded_at,
    )
    payload["sha256"] = sha
    return payload


def settled_rows(store: Store) -> list[dict[str, Any]]:
    """Flat rows (one per scored submission) across every recorded question."""
    rows: list[dict[str, Any]] = []
    scores_dir = store.root / "scores"
    if not scores_dir.exists():
        return rows
    for path in sorted(scores_dir.glob("*.json")):
        scores = store.load_scores(path.stem)
        if scores is None or scores.get("void"):
            continue
        resolution = store.load_resolution(path.stem)
        if resolution is None or resolution.get("void"):
            continue
        for row in scores["scores"]:
            rows.append(
                {
                    "miner_hotkey": row["miner_hotkey"],
                    "question_id": row["question_id"],
                    "probability": row["probability"],
                    "outcome": row["outcome"],
                    "brier": row["brier"],
                    "score": row["score"],
                    "stake": row["stake"],
                    "resolved_at": resolution["resolved_at"],
                    "void": bool(resolution.get("void")),
                }
            )
    return rows


def weights_report(
    store: Store,
    *,
    now: str | None = None,
    halflife_days: float = 30.0,
    min_questions: int = 5,
    stake_cap_tao: float = DEFAULT_STAKE_CAP_TAO,
    stake_exponent: float = 0.5,
    apply_sybil_cap: bool = True,
) -> dict[str, Any]:
    at = now or format_utc(now_utc())
    rows = settled_rows(store)
    aggregates = miner_aggregates(rows, now=at, halflife_days=halflife_days, min_questions=min_questions)
    clusters = cluster_hotkeys(rows) if apply_sybil_cap else []
    weights = validator_weights(
        aggregates,
        min_questions=min_questions,
        stake_cap_tao=stake_cap_tao,
        stake_exponent=stake_exponent,
        clusters=clusters,
    )
    return {
        "schema": 1,
        "computed_at": at,
        "rows": len(rows),
        "aggregates": aggregates,
        "clusters": clusters,
        "weights": weights,
    }
