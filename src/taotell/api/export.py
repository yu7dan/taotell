"""Build-time JSON exporter: the data the Next.js site reads.

The Python side no longer owns the published page. It owns the numbers:

    build/questions.json        every board row, grouped into rounds (waves and daily dates)
    build/questions/<id>.json   one question: rules, window, forecasts, settlement
    build/scores.json           track record, calibration and leaderboard
    build/status.json           live state, network facts, evidence strip

``scripts/build_site.py --format json`` writes these files; ``taotell build-site``
does the same thing through the CLI. The old HTML build still exists
(``--format html``) so nothing breaks while the Next app takes over, but the
HTML is no longer the primary publish artifact.

Nothing here invents a value: every payload comes from ``taotell.api.views``, the
same view models the JSON API serves, so a page and an API response cannot drift.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from taotell.subnet.protocol import ProtocolError, question_domain

from . import facts as facts_module
from . import (
    server,
    views,  # imported as a module: views.generated_at() is call-time
)
from .dataset import Dataset

SCHEMA = 1
QUESTIONS_DIR = "questions"
API_DIR = "api"


def health_payload(dataset: Dataset) -> dict[str, Any]:
    """``build/api/health.json``: the frozen ``GET /health`` envelope.

    The live router builds the envelope, exactly as ``static_api`` does, so the
    deployed ``/api/health.json`` cannot drift from ``taotell serve /health``.
    """
    return server.route(dataset, "/health", {})[0]

# Commands a reader can run to check the numbers a page states. Both are real:
# the repository store and the published G1 evidence store.
VERIFY_COMMANDS = {
    "record_store": "uv run taotell verify --all --data data",
    "g1_sample": "uv run python -m taotell.cli verify --all --data docs/evidence/g1/data",
}


def settlements(dataset: Dataset, *, finalized_only: bool = True) -> list[dict[str, Any]]:
    """Every resolution in the store with an outcome, oldest first.

    A settlement line is built from the resolution record itself: outcome,
    anchor block, the pinned snapshot hash and the scores computed from it.
    ``finalized_only`` is the default: a proposed resolution is not a
    settlement, and scores exist only after finalization.
    """
    rows: list[dict[str, Any]] = []
    question_ids = dataset.settled() if finalized_only else dataset.question_ids()
    for question_id in question_ids:
        question = dataset.questions.get(question_id)
        resolution = dataset.resolutions.get(question_id)
        if question is None or resolution is None:
            continue
        if resolution.get("outcome") not in (0, 1) and not resolution.get("void"):
            continue
        scores = [row for row in dataset.scores.get(question_id, []) if row.get("outcome") in (0, 1)]
        anchor = resolution.get("anchor") or {}
        snapshot = resolution.get("source_snapshot") or {}
        outcome = resolution.get("outcome")
        label = (
            "VOID"
            if resolution.get("void")
            else "YES"
            if outcome == 1
            else "NO"
            if outcome == 0
            else "not final"
        )
        rows.append(
            {
                "question_id": question_id,
                "title": question["title"],
                "outcome": outcome,
                "outcome_label": label,
                "status": resolution.get("status"),
                "finalized_at": resolution.get("finalized_at"),
                "proposed_at": resolution.get("proposed_at"),
                "dispute_window_ends_at": resolution.get("dispute_window_ends_at"),
                "anchor_block": anchor.get("block_number"),
                "anchor_hash": anchor.get("block_hash"),
                "snapshot_sha256": snapshot.get("sha256"),
                "observed": (resolution.get("observed") or {}).get("raw"),
                "n_scores": len(scores),
                "mean_brier": _mean_field(scores, "brier"),
                "mean_score": _mean_field(scores, "score"),
            }
        )
    rows.sort(key=lambda row: str(row.get("finalized_at") or ""))
    return rows


def _raw_records(dataset: Dataset, question_id: str, record_type: str) -> list[dict[str, Any]]:
    """Signed records of one type for a question, exactly as stored (nonce included)."""
    return [
        record
        for record in dataset.records.get(question_id, [])
        if record.get("type") == record_type
    ]


def sample_settlement(sample_data: Path | None, warnings: list[str] | None = None) -> dict[str, Any] | None:
    """A published, verifiable settlement shown as the worked example.

    Read from the G1 evidence store (``docs/evidence/g1/data``), never from
    ``data/``: the public board shows production records only, and the worked
    example is labelled with the store it came from.
    """
    if sample_data is None or not Path(sample_data).is_dir():
        return None
    try:
        dataset = Dataset.load(sample_data)
    except Exception as error:  # noqa: BLE001 - a missing sample is not a build failure
        if warnings is not None:
            warnings.append(f"sample settlement skipped: {type(error).__name__}: {error}")
        return None
    rows = settlements(dataset)
    if not rows:
        return None
    settled = rows[-1]
    view = views.question_view(dataset, settled["question_id"])
    if view is None:
        return None
    sample = {
        "source": "docs/evidence/g1/data",
        "verify": VERIFY_COMMANDS["g1_sample"],
        "settlement": settled,
        "question": view["question"],
        "rules": view["rules"],
        "timeline": view["timeline"],
        "histogram": view["histogram"],
        "consensus": view["consensus"],
        "revealed_total": view["revealed_total"],
        "commits": [
            {
                "miner_hotkey": record.get("miner_hotkey"),
                "submission_id": record.get("submission_id"),
                "commit": record.get("commit"),
                "committed_at": record.get("created_at"),
                "version": record.get("version"),
            }
            for record in sorted(_raw_records(dataset, settled["question_id"], "commit"), key=lambda r: str(r.get("created_at")))
        ],
        "reveals": [
            {
                "miner_hotkey": record.get("miner_hotkey"),
                "probability_bp": record.get("probability_bp"),
                "probability": (
                    record["probability_bp"] / 10_000
                    if isinstance(record.get("probability_bp"), int)
                    else None
                ),
                "submission_id": record.get("submission_id"),
                "nonce": record.get("nonce"),
                "reason": record.get("reason"),
                "revealed_at": record.get("created_at"),
            }
            for record in sorted(_raw_records(dataset, settled["question_id"], "reveal"), key=lambda r: str(r.get("created_at")))
        ],
        "score_records": sorted(
            (
                {
                    "miner_hotkey": row.get("miner_hotkey"),
                    "probability": row.get("probability"),
                    "brier": row.get("brier"),
                    "score": row.get("score"),
                    "stake_tao": row.get("stake_tao"),
                    "weight": row.get("weight"),
                    "computed_at": row.get("computed_at"),
                }
                for row in dataset.scores.get(settled["question_id"], [])
            ),
            key=lambda row: str(row.get("miner_hotkey")),
        ),
    }
    return sample


def record_domain(question: dict[str, Any]) -> tuple[str | None, str]:
    """``(domain, "")`` or ``(None, reason)``, resolved by the protocol's one rule."""
    try:
        return question_domain(question), ""
    except ProtocolError as error:
        return None, error.message


def question_network(question: dict[str, Any]) -> dict[str, Any]:
    """Where a question's data comes from, and the network its signatures name.

    Two different networks appear on the site and they are never merged:

    * the scoring subnet — Bittensor testnet, NetUID 674;
    * the question's record domain — ``question.chain_id`` (contract v2 §1),
      shown with that chain's genesis hash.

    The observation source is always ``resolution_source``: a storage item on the
    chain, or a named exchange candle. A price question declares the network its
    signed records belong to but still reads its value from the venue, so the
    card shows both. A question that declares no ``chain_id`` cannot be signed
    under contract v2; that is reported, not papered over.

    The domain itself comes from :func:`taotell.subnet.protocol.question_domain`,
    the rule every signing and verifying path uses, so the export cannot invent a
    precedence of its own. A refusal is rendered as an unsignable question with
    the protocol's own reason.
    """
    source = question.get("resolution_source") or {}
    domain, problem = record_domain(question)
    chain = facts_module.chain_facts(domain)
    if isinstance(source, dict) and source.get("kind") == "exchange":
        network: dict[str, Any] = {
            "kind": "exchange",
            "chain_id": chain["chain_id"] if chain else None,
            "label": f"{source.get('exchange', 'exchange')} {source.get('pair', '')} "
            f"{source.get('interval', '')} candle".replace("  ", " ").strip(),
            "genesis_hash": chain["genesis_hash"] if chain else None,
            "explorer": chain.get("explorer") if chain else None,
            "rpc": chain.get("rpc") if chain else None,
            "source": "exchange candle close",
            "signable": chain is not None,
        }
        if chain is None:
            network["signable_note"] = (
                f"{problem}. Contract v2 signs a chain_id in every record, so there is "
                "nothing to sign here."
            )
        return network
    if chain is not None:
        return {
            "kind": "chain",
            "chain_id": chain["chain_id"],
            "label": chain["label"],
            "genesis_hash": chain["genesis_hash"],
            "explorer": chain.get("explorer"),
            "rpc": chain.get("rpc"),
            "source": f"{source.get('pallet', 'chain')}.{source.get('item', 'state')}"
            + (f" · netuid {source['netuid']}" if source.get("netuid") is not None else ""),
            "signable": True,
        }
    return {
        "kind": "unknown",
        "chain_id": None,
        "label": "unresolved source",
        "genesis_hash": None,
        "explorer": None,
        "rpc": None,
        "source": "",
        "signable": False,
        "signable_note": f"{problem}. Contract v2 signs a chain_id in every record.",
    }


def _mean_field(rows: list[dict[str, Any]], field: str) -> float | None:
    values = [float(row[field]) for row in rows if row.get(field) is not None]
    return round(sum(values) / len(values), 6) if values else None


def _network_block(network: dict[str, Any]) -> dict[str, Any]:
    """The chain facts a page may print as block numbers, and where they came from."""
    keys = (
        "network",
        "netuid",
        "registered_block",
        "registration_extrinsic",
        "subnet_started_extrinsic",
        "miner_uid",
        "miner_extrinsic",
        "weights_state",
        "weights_extrinsic",
        "weights_reveal_block",
        "weights_reveal_block_hash",
        "weights_revealed_at",
        "weights_revealed_row",
    )
    return {key: network.get(key) for key in keys if network.get(key) is not None}


def status_payload(
    dataset: Dataset,
    *,
    now: str | None = None,
    label: str | None = None,
    sample_data: Path | None = None,
    warnings: list[str] | None = None,
) -> dict[str, Any]:
    """``build/status.json``: what the first screen and /how-it-works need."""
    board = views.board(dataset, now=now)
    published = facts_module.load_facts(dataset.root)
    network = published["network"]
    settled = settlements(dataset)
    scores = views.track_record(dataset, now=now)
    return {
        "schema": SCHEMA,
        "generated_at": views.generated_at(now),
        "label": label,
        "updated_at": dataset.updated_at(),
        "now": now,
        "counts": board["counts"],
        "waves": board["waves"],
        "next_event": board["next_event"],
        "first_scores": board["first_scores"],
        "last_settlement": settled[-1] if settled else None,
        "settlements": len(settled),
        "sample_settlement": sample_settlement(sample_data, warnings),
        "network": _network_block(network),
        "chains": {
            "scoring": {
                **facts_module.CHAINS["test"],
                "role": "scoring subnet (weights, records)",
                "checked_at": facts_module.CHAIN_CHECKS_AT,
            },
            "data": facts_module.CHAINS["mainnet"],
            "checked_at": facts_module.CHAIN_CHECKS_AT,
        },
        "weights": views.weights_state(network),
        "evidence": board["evidence"],
        "scoreboard": {
            "settled_questions": scores["settled_questions"],
            "scored_questions": scores["scored_questions"],
            "scores": scores["scores"],
            "first_settlement": scores["first_settlement"],
        },
        "verify": dict(VERIFY_COMMANDS),
        "limits": published["limits"],
        "sources": published["sources"],
        "attacks": {
            "checks": published["attack_checks"],
            "source": published.get("attacks_source"),
            "generated_at": published.get("attacks_generated_at"),
        },
        "warnings": list(warnings or []),
    }


def questions_payload(
    dataset: Dataset, *, now: str | None = None, label: str | None = None
) -> dict[str, Any]:
    """``build/questions.json``: every board row, once."""
    board = views.board(dataset, now=now)
    return {
        "schema": SCHEMA,
        "generated_at": views.generated_at(now),
        "label": label,
        "updated_at": dataset.updated_at(),
        "now": now,
        "counts": board["counts"],
        "waves": board["waves"],
        "next_event": board["next_event"],
        "questions": [
            {**row, "network": question_network(dataset.questions[row["id"]])}
            for row in board["rows"]
        ],
    }


def scores_payload(
    dataset: Dataset, *, now: str | None = None, label: str | None = None
) -> dict[str, Any]:
    """``build/scores.json``: the public scoreboard, empty states included."""
    track = views.track_record(dataset, now=now)
    return {
        "schema": SCHEMA,
        "generated_at": views.generated_at(now),
        "label": label,
        "updated_at": dataset.updated_at(),
        "now": now,
        "settled_questions": track["settled_questions"],
        "scored_questions": track["scored_questions"],
        "scores": track["scores"],
        "min_ranked_questions": track["min_ranked_questions"],
        "first_settlement": track["first_settlement"],
        "calibration": track["calibration"],
        "per_question": track["per_question"],
        "categories": track["categories"],
        "leaderboard": track["leaderboard"],
        # cumulative mean Brier, one point per scored question, so a chart can
        # be drawn from the file without recomputing the arithmetic in the page
        "cumulative": _cumulative(track["per_question"]),
    }


def _cumulative(per_question: list[dict[str, Any]]) -> list[dict[str, Any]]:
    points: list[dict[str, Any]] = []
    total = 0.0
    for index, row in enumerate(per_question, start=1):
        total += float(row["mean_brier"])
        points.append(
            {
                "index": index,
                "question_id": row["id"],
                "at": row["at"],
                "mean_brier": round(total / index, 6),
            }
        )
    return points


def question_payload(
    dataset: Dataset, question_id: str, *, generated_at: str
) -> dict[str, Any] | None:
    view = views.question_view(dataset, question_id)
    if view is None:
        return None
    question = dataset.questions.get(question_id)
    network = question_network(question) if question is not None else None
    return {
        "schema": SCHEMA,
        "generated_at": generated_at,
        "id": question_id,
        "network": network,
        "scoring_chain": {
            **facts_module.CHAINS["test"],
            "role": "scoring subnet",
            "checked_at": facts_module.CHAIN_CHECKS_AT,
        },
        **view,
    }


def export_files(
    dataset: Dataset,
    *,
    now: str | None = None,
    label: str | None = None,
    sample_data: Path | None = None,
    warnings: list[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Every exported JSON file, keyed by its path under the output directory."""
    generated = views.generated_at(now)
    files: dict[str, dict[str, Any]] = {
        "questions.json": questions_payload(dataset, now=now, label=label),
        "scores.json": scores_payload(dataset, now=now, label=label),
        "status.json": status_payload(
            dataset, now=now, label=label, sample_data=sample_data, warnings=warnings
        ),
        # The only frozen API file the deploy serves: the live router's /health
        # envelope, wired in here so the static host has no second projection.
        f"{API_DIR}/health.json": health_payload(dataset),
    }
    for question_id in dataset.question_ids():
        payload = question_payload(dataset, question_id, generated_at=generated)
        if payload is not None:
            files[f"{QUESTIONS_DIR}/{question_id}.json"] = payload
    return files


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )


def write_export(
    data_dir: str | Path,
    out_dir: str | Path,
    *,
    now: str | None = None,
    label: str | None = None,
    sample_data: str | Path | None = None,
) -> dict[str, Any]:
    """Write ``build/`` and return a summary.

    Stale question files are removed, so a question taken off the board cannot
    keep a page on the site; unrelated files in the output directory are left
    alone (the Next app owns them, not this writer).
    """
    warnings: list[str] = []
    dataset = Dataset.load(Path(data_dir), now=now)
    sample_path = Path(sample_data) if sample_data is not None else None
    files = export_files(
        dataset, now=now, label=label, sample_data=sample_path, warnings=warnings
    )
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for relative, payload in files.items():
        _write_json(out / relative, payload)

    removed = 0
    questions_dir = out / QUESTIONS_DIR
    if questions_dir.is_dir():
        wanted = {Path(relative).name for relative in files if relative.startswith(f"{QUESTIONS_DIR}/")}
        for path in sorted(questions_dir.glob("*.json")):
            if path.name not in wanted:
                path.unlink()
                removed += 1

    return {
        "out": str(out),
        "files": sorted(files),
        "question_files": sum(1 for relative in files if relative.startswith(f"{QUESTIONS_DIR}/")),
        "questions": len(dataset.questions),
        "settled": len(dataset.settled()),
        "records": sum(len(rows) for rows in dataset.records.values()),
        "skipped_files": len(dataset.problems),
        "removed_files": removed,
        "generated_at": views.generated_at(now),
        "label": label,
        "sample_settlement": bool(files["status.json"]["sample_settlement"]),
        "warnings": warnings,
    }
