"""Score sets, evidence joins and validator weights for finalized questions."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

from taotell.subnet.canonical import digest, format_utc, parse_utc
from taotell.subnet.protocol import seal
from taotell.subnet.scoring import ScoreRow, aggregate_weights

from .eligibility import annotate
from .resolution import finalized_resolution, latest_resolution
from .scoring import compute_question_scores
from .store import Store, StoreError, read_json
from .submission import revealed_submissions


class RecordError(RuntimeError):
    pass


def load_question_document(store: Store, question_id: str) -> dict[str, Any]:
    try:
        return store.load_question(question_id)
    except StoreError as exc:
        raise RecordError(str(exc)) from exc


def artifact_sha(path: str | Path) -> str:
    path = Path(path)
    if not path.exists():
        raise RecordError(f"missing artifact {path}")
    sealed = read_json(path)
    if "sha256" not in sealed:
        raise RecordError(f"artifact {path} has no sha256")
    return sealed["sha256"]


def score_question(
    store: Store,
    question_id: str,
    keypair: Any,
    *,
    now: str | None = None,
    stakes_rao: dict[str, int] | None = None,
) -> dict[str, Any]:
    """Sign and append one Score per valid reveal; requires a finalized resolution."""
    question = load_question_document(store, question_id)
    resolution = finalized_resolution(store, question_id)
    if resolution is None:
        pending = latest_resolution(store, question_id)
        state = "no resolution" if pending is None else f"resolution is {pending.get('status')}"
        raise RecordError(f"{question_id} is not finalized ({state}); scores are frozen until it is")
    computed_at = now or format_utc(datetime.now().astimezone())
    stakes = stakes_rao or {}
    rows = [
        {
            "miner_hotkey": item["reveal"]["miner_hotkey"],
            "probability_bp": int(item["reveal"]["probability_bp"]),
            "stake_rao": int(stakes.get(item["reveal"]["miner_hotkey"], 0)),
        }
        for item in revealed_submissions(store, question)
    ]
    audit = annotate(store, question, rows)
    eligible = [row for row in audit if row["eligible"]]
    excluded = [row for row in audit if not row["eligible"]]
    payload = compute_question_scores(question, resolution, eligible, computed_at=computed_at)
    payload["eligibility"] = audit
    payload["excluded"] = excluded
    signed_rows = []
    for row in payload["scores"]:
        record = seal({**row, "type": "score", "schema": 2}, keypair)
        store.records.append(record)
        signed_rows.append(record)
    payload["scores"] = signed_rows
    sha = store.save_scores(question_id, payload)
    store.journal_append(
        "scored", question_id, {"n_scores": len(signed_rows), "resolution_id": resolution["id"]}, at=computed_at
    )
    payload["sha256"] = sha
    return payload


def record_question(store: Store, question_id: str, *, now: str | None = None) -> dict[str, Any]:
    """Build the evidence join from primary records; no mutation, no hashing magic."""
    question = load_question_document(store, question_id)
    resolution = latest_resolution(store, question_id)
    scores = store.load_scores(question_id)
    if resolution is None:
        raise RecordError(f"{question_id} has no resolution")
    if scores is None:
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
        # A finalized question with no revealed submissions, or whose only
        # revealed submissions are cooled out by eligibility, has a truthful
        # empty score set. Revealed eligible submissions without scores are
        # still an error.
        if resolution.get("status") in ("finalized", "settled") and (
            resolution.get("void") or not eligible
        ):
            scores = compute_question_scores(
                question,
                resolution,
                [],
                computed_at=now or format_utc(datetime.now().astimezone()),
            )
            scores["eligibility"] = audit
            scores["excluded"] = [row for row in audit if not row["eligible"]]
        else:
            raise RecordError(f"{question_id} has no scores; run score first")
    recorded_at = now or format_utc(datetime.now().astimezone())
    parse_utc(recorded_at)
    payload = {
        "schema": 2,
        "question_id": question_id,
        "recorded_at": recorded_at,
        "question_sha256": digest(question),
        "snapshot_sha256": resolution["source_snapshot"]["sha256"],
        "resolution_id": resolution["id"],
        "resolution_status": resolution["status"],
        "scores_sha256": (
            artifact_sha(store.scores_path(question_id))
            if store.scores_path(question_id).exists()
            else digest(scores)
        ),
        "outcome": resolution["outcome"],
        "void": resolution["void"],
        "observed": resolution["observed"],
        "n_scores": len(scores["scores"]),
        "summary": scores["summary"],
        "eligibility": scores.get("eligibility", []),
        "excluded": scores.get("excluded", []),
        "resolution": resolution,
        "scores": scores["scores"],
        "question": question,
    }
    sha = store.save_record(question_id, payload)
    store.journal_append("recorded", question_id, {"record_sha256": sha}, at=recorded_at)
    payload["sha256"] = sha
    return payload


def settled_rows(store: Store) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    scores_dir = store.root / "scores"
    if not scores_dir.exists():
        return rows
    for path in sorted(scores_dir.glob("*.json")):
        question_id = path.stem
        scores = store.load_scores(question_id)
        if scores is None or scores.get("void"):
            continue
        resolution = latest_resolution(store, question_id)
        if resolution is None or resolution.get("status") != "finalized" or resolution.get("void"):
            continue
        for row in scores["scores"]:
            rows.append(
                {
                    "miner_hotkey": row["miner_hotkey"],
                    "question_id": row["question_id"],
                    "probability_bp": row["probability_bp"],
                    "outcome": row["outcome"],
                    "brier_bp": row["brier_bp"],
                    "score_bp": row["score_bp"],
                    "stake_rao": int(row["stake_rao"]),
                    "finalized_at": resolution["finalized_at"],
                    "resolution_id": resolution["id"],
                }
            )
    return rows


def weights_report(
    store: Store,
    *,
    now: str | None = None,
    coldkeys: dict[str, str] | None = None,
    burn_hotkey: str | None = None,
) -> dict[str, Any]:
    """Contract v2 §6 weights: 14-day half-life, strict skill floor, linear stake."""
    at = now or format_utc(datetime.now().astimezone())
    moment = parse_utc(at)
    coldkey_of = coldkeys or {}
    rows = [
        ScoreRow(
            question_id=row["question_id"],
            miner_hotkey=row["miner_hotkey"],
            coldkey=coldkey_of.get(row["miner_hotkey"], row["miner_hotkey"]),
            score_bp=int(row["score_bp"]),
            finalized_at=parse_utc(row["finalized_at"]),
            stake_rao=int(row["stake_rao"]),
        )
        for row in settled_rows(store)
    ]
    result = aggregate_weights(rows, moment, burn_hotkey=burn_hotkey)
    return {
        "schema": 2,
        "computed_at": at,
        "rows": len(rows),
        "weights_bp": result.weights_bp,
        "u16": result.u16,
        "eligible": sorted(result.eligible),
        "not_ranked": sorted(result.not_ranked),
        "decayed_score_bp": result.decayed_score_bp,
        "clusters": result.clusters,
        "burn_bp": result.burn_bp,
        "burn_target": result.burn_target,
    }
