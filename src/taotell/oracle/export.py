"""Export the oracle bundle as the public read model.

    taotell oracle export --data <data> --out <dir>

writes, under ``<dir>``:

    summary.json            status, latest epoch, miners, families, rounds, history
    rounds/<k>.json         one round: questions with reference, published
                            forecast and outcome, grouped into ladders
    miners/<hotkey>.json    one miner: per-round sheets and scores
    history.jsonl           every resolved question on one line: reference,
                            published forecast, outcome (the bulk dataset)
    bundle/...              the evidence bundle itself, byte for byte

The bundle copy is what a miner on another machine reads to learn a round's
questions, and what ``taotell oracle recompute`` checks. Everything else here
is derived from it and can be rebuilt by anyone.

A published forecast is *prospective*: for a round it uses the coefficients of
the latest epoch scored before that round's sheets unlocked, so the forecast
shown for a resolved question is the one that existed before its outcome did.
"""

from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from taotell.oracle import engine, factory
from taotell.oracle.contribution import BP, brier_units
from taotell.oracle.rounds import iso
from taotell.oracle.store import Bundle, Config

CALIBRATION_BINS = 10


def _epoch_before(bundle: Bundle, moment: int) -> dict | None:
    times = [t for t in bundle.epoch_times() if t <= moment]
    return bundle.read(bundle.epoch_path(times[-1])) if times else None


def _mean_brier(pairs: list[tuple[int, int]]) -> float | None:
    if not pairs:
        return None
    return sum(brier_units(p, y) for p, y in pairs) / len(pairs) / (BP * BP)


def round_view(bundle: Bundle, config: Config, index: int, now: int) -> dict | None:
    schedule = config.schedule
    round_doc = bundle.read(bundle.round_path(index, "round"))
    if round_doc is None:
        return None
    sealed_doc = bundle.read(bundle.round_path(index, "sealed"))
    sheets_doc = bundle.read(bundle.round_path(index, "sheets"))
    outcomes: dict[str, int | None] = {}
    anchors: dict[str, dict] = {}
    for horizon in schedule.horizons:
        resolution = bundle.read(bundle.resolution_path(index, horizon))
        if resolution:
            outcomes.update(resolution["outcomes"])
            anchors[str(horizon)] = resolution["anchor"]
    forecasts: dict[str, int] = {}
    oracle_active = False
    if sheets_doc is not None:
        prior = _epoch_before(bundle, schedule.reveals_at(index))
        oracle_active = bool(
            prior and any(int(report.get("coefficient") or 0) > 0 for report in prior.get("miners", {}).values())
        )
        forecasts = engine.oracle_forecasts(round_doc, sheets_doc, prior)
    answers = engine.answers_of(round_doc, sheets_doc)
    ladders: dict[str, dict] = {}
    for raw in round_doc["questions"]:
        question = factory.Question.from_json(raw)
        key = f"{question.netuid}:{question.family}"
        ladder = ladders.setdefault(
            key,
            {
                "netuid": question.netuid,
                "metric": question.metric,
                "horizon": question.horizon,
                "base_value": str(question.base_value),
                "scale_ppm": question.scale_ppm,
                "resolves_at": iso(question.resolves_at),
                "rungs": [],
            },
        )
        ladder["rungs"].append(
            {
                "id": question.id,
                "rung": question.rung,
                "title": factory.title(question),
                "threshold": str(question.threshold),
                "reference_bp": question.reference_bp,
                "oracle_bp": forecasts.get(question.id),
                "answers": sum(1 for sheet in answers.values() if question.id in sheet),
                "outcome": outcomes.get(question.id),
                "resolved": question.id in outcomes,
            }
        )
    return {
        "index": index,
        "phase": schedule.phase(index, now),
        "opens_at": iso(schedule.opens_at(index)),
        "closes_at": iso(schedule.closes_at(index)),
        "reveals_at": iso(schedule.reveals_at(index)),
        "reveal_round": round_doc["reveal_round"],
        "open_anchor": round_doc["open_anchor"],
        "close_anchor": None if sealed_doc is None else sealed_doc["close_anchor"],
        "resolve_anchors": anchors,
        "questions": len(round_doc["questions"]),
        "sealed": None if sealed_doc is None else sorted(sealed_doc["sealed"]),
        "admitted": None if sheets_doc is None else sorted(sheets_doc["sheets"]),
        "rejected": None if sheets_doc is None else sheets_doc["rejected"],
        "drand_signature": None if sheets_doc is None else sheets_doc["drand_signature"],
        "oracle_active": oracle_active,
        "ladders": [ladders[key] for key in sorted(ladders, key=lambda k: (int(k.split(":")[0]), k))],
    }


def build(bundle: Bundle, config: Config, now: int | None = None, roles: dict | None = None) -> dict:
    """``{"summary": ..., "rounds": {k: ...}, "miners": {hotkey: ...}}``."""
    now = int(time.time()) if now is None else int(now)
    schedule = config.schedule
    # an operator may declare its own fleet: {hotkey: role} or {hotkey: {"label": ..., "role": ...}}
    declared = roles or {}
    roles = {key: value.get("role") if isinstance(value, dict) else value for key, value in declared.items()}
    labels = {key: value.get("label") for key, value in declared.items() if isinstance(value, dict)}
    rounds: dict[int, dict] = {}
    for index in bundle.round_indices():
        view = round_view(bundle, config, index, now)
        if view is not None:
            rounds[index] = view

    latest = bundle.latest_epoch()
    registry: dict[str, dict] = {}
    for index in sorted(rounds, reverse=True):
        sealed_doc = bundle.read(bundle.round_path(index, "sealed"))
        if sealed_doc:
            registry = sealed_doc["registry"]
            break

    # per-miner and per-family tallies over every resolved question
    miner_rows: dict[str, dict] = {}
    family_rows: dict[str, dict] = {}
    calibration = [{"n": 0, "forecast_sum": 0, "yes": 0} for _ in range(CALIBRATION_BINS)]
    resolved_total = 0
    history_rows: list[dict] = []
    for index, view in rounds.items():
        round_doc = bundle.read(bundle.round_path(index, "round"))
        sheets_doc = bundle.read(bundle.round_path(index, "sheets"))
        answers = engine.answers_of(round_doc, sheets_doc)
        for hotkey in view["sealed"] or []:
            row = miner_rows.setdefault(hotkey, _blank_miner())
            row["sealed"] += 1
        for hotkey in view["admitted"] or []:
            miner_rows.setdefault(hotkey, _blank_miner())["admitted"] += 1
        for hotkey, reason in (view["rejected"] or {}).items():
            row = miner_rows.setdefault(hotkey, _blank_miner())
            row["rejected"] += 1
            row["last_rejection"] = {"round": index, "reason": reason}
        for ladder in view["ladders"]:
            family = factory.family_key(ladder["metric"], ladder["horizon"])
            slot = family_rows.setdefault(family, {"reference": [], "oracle": [], "questions": 0, "scored_questions": 0})
            for rung in ladder["rungs"]:
                if rung["outcome"] is None:
                    continue
                outcome = int(rung["outcome"])
                resolved_total += 1
                slot["questions"] += 1
                history_rows.append(
                    {
                        "id": rung["id"],
                        "round": index,
                        "netuid": ladder["netuid"],
                        "metric": ladder["metric"],
                        "horizon": ladder["horizon"],
                        "rung": rung["rung"],
                        "threshold": int(rung["threshold"]),
                        "resolves_at": ladder["resolves_at"],
                        "reference_bp": rung["reference_bp"],
                        "oracle_bp": rung["oracle_bp"],
                        "outcome": outcome,
                    }
                )
                published = rung["oracle_bp"] if rung["oracle_bp"] is not None else rung["reference_bp"]
                if view.get("oracle_active"):
                    slot["scored_questions"] += 1
                    slot["reference"].append((rung["reference_bp"], outcome))
                    slot["oracle"].append((published, outcome))
                bucket = min(CALIBRATION_BINS - 1, published * CALIBRATION_BINS // BP)
                calibration[bucket]["n"] += 1
                calibration[bucket]["forecast_sum"] += published
                calibration[bucket]["yes"] += outcome
                for hotkey, sheet in answers.items():
                    if rung["id"] in sheet:
                        row = miner_rows.setdefault(hotkey, _blank_miner())
                        row["pairs"].append((sheet[rung["id"]], outcome))
                        row["reference_pairs"].append((rung["reference_bp"], outcome))

    # what the walk paid in the latest epoch, as shares of the miners' total
    pay_total = sum(int(report.get("pay") or 0) for report in (latest or {}).get("miners", {}).values())
    miners = []
    for hotkey in sorted(set(miner_rows) | set(registry)):
        row = miner_rows.get(hotkey, _blank_miner())
        report = (latest or {}).get("miners", {}).get(hotkey, {})
        epoch_reference = int(report.get("reference_brier_sum") or 0)
        own, reference = _mean_brier(row["pairs"]), _mean_brier(row["reference_pairs"])
        miners.append(
            {
                "hotkey": hotkey,
                "uid": registry.get(hotkey, {}).get("uid"),
                "registered_at": registry.get(hotkey, {}).get("registered_at"),
                "label": labels.get(hotkey),
                "role": roles.get(hotkey),
                "sealed": row["sealed"],
                "admitted": row["admitted"],
                "rejected": row["rejected"],
                "last_rejection": row["last_rejection"],
                "scored_answers": len(row["pairs"]),
                "brier": own,
                "reference_brier": reference,
                "skill": None if not own or not reference else 1 - own / reference,
                "gate": report.get("reason"),
                "eligible": bool(report.get("eligible")),
                "coefficient": int(report.get("coefficient") or 0),
                "weight_bp": int(report.get("weight_bp") or 0),
                # the same miner inside the latest epoch's scoring window
                "rank": int(report.get("rank") or 0),
                "epoch_answered": int(report.get("answered") or 0),
                "epoch_skill": None if not epoch_reference else int(report.get("skill_sum") or 0) / epoch_reference,
                "pay_bp": 0 if not pay_total else int(report.get("pay") or 0) * BP // pay_total,
            }
        )

    families = []
    for family, slot in sorted(family_rows.items()):
        metric, horizon = family.split(":")
        reference, oracle = _mean_brier(slot["reference"]), _mean_brier(slot["oracle"])
        families.append(
            {
                "family": family,
                "metric": metric,
                "horizon": int(horizon),
                "questions": slot["questions"],
                "scored_questions": slot["scored_questions"],
                "reference_brier": reference,
                "oracle_brier": oracle,
            }
        )

    history = []
    for moment in bundle.epoch_times():
        epoch = bundle.read(bundle.epoch_path(moment))
        history.append(
            {
                "batch": iso(moment),
                "questions": epoch["questions"],
                "batches": epoch["batches"],
                "skill_bp": epoch["skill_bp"],
                "burn_bp": epoch["burn_bp"],
                "weights_bp": epoch["weights_bp"],
                "eligible": sorted(h for h, r in epoch["miners"].items() if r["eligible"]),
            }
        )

    open_round = schedule.round_open_at(now)
    latest_opened = schedule.latest_opened(now)
    next_index = 0 if latest_opened is None else latest_opened + 1
    summary = {
        "updated_at": iso(now),
        "netuid": config.netuid,
        "scoring_network": config.scoring_network,
        "data_network": config.data_network,
        "schedule": {
            "genesis": iso(schedule.genesis),
            "period_hours": schedule.period // 3600,
            "commit_window_minutes": schedule.commit_window // 60,
            "horizons_hours": [h // 3600 for h in schedule.horizons],
        },
        "scoring": config.document["scoring"],
        "status": {
            "open_round": open_round,
            "open_round_closes_at": None if open_round is None else iso(schedule.closes_at(open_round)),
            "next_round": next_index,
            "next_round_opens_at": iso(schedule.opens_at(next_index)),
            "rounds": len(rounds),
            "questions": sum(view["questions"] for view in rounds.values()),
            "resolved": resolved_total,
            "sheets_admitted": sum(len(view["admitted"] or []) for view in rounds.values()),
            "sheets_rejected": sum(len(view["rejected"] or {}) for view in rounds.values()),
        },
        "epoch": None
        if latest is None
        else {
            "batch": iso(latest["batch_time"]),
            "window_from": iso(latest["window"]["from"]),
            "questions": latest["questions"],
            "batches": latest["batches"],
            "skill_bp": latest["skill_bp"],
            "miners_total_bp": latest["miners_total_bp"],
            "burn_bp": latest["burn_bp"],
            "burn_hotkey": latest["burn_hotkey"],
            "weights_bp": latest["weights_bp"],
            "weights_u16": engine.weights_u16(latest),
            "inputs_digest": latest["inputs_digest"],
            "inputs": len(latest["inputs"]),
        },
        "weights_on_chain": bundle.read("validator/weights.json"),
        "miners": miners,
        "families": families,
        "calibration": [
            {
                "from_bp": index * BP // CALIBRATION_BINS,
                "to_bp": (index + 1) * BP // CALIBRATION_BINS,
                "n": bucket["n"],
                "mean_forecast_bp": None if not bucket["n"] else bucket["forecast_sum"] // bucket["n"],
                "observed_bp": None if not bucket["n"] else bucket["yes"] * BP // bucket["n"],
            }
            for index, bucket in enumerate(calibration)
        ],
        "history": history,
        "history_rows": len(history_rows),
        "rounds": [
            {key: view[key] for key in ("index", "phase", "opens_at", "closes_at", "reveals_at", "questions")}
            | {
                "sealed": None if view["sealed"] is None else len(view["sealed"]),
                "admitted": None if view["admitted"] is None else len(view["admitted"]),
                "rejected": view["rejected"],
                "resolved_horizons": sorted(int(h) // 3600 for h in view["resolve_anchors"]),
            }
            for _, view in sorted(rounds.items())
        ],
    }
    miner_views = {
        hotkey: {
            "hotkey": hotkey,
            "role": roles.get(hotkey),
            "rounds": [
                {
                    "index": index,
                    "sealed": hotkey in (view["sealed"] or []),
                    "admitted": hotkey in (view["admitted"] or []),
                    "rejection": (view["rejected"] or {}).get(hotkey),
                }
                for index, view in sorted(rounds.items())
            ],
            "receipts": _receipts(bundle, hotkey),
        }
        for hotkey in sorted(set(miner_rows) | set(registry))
    }
    subnet_index, subnet_details = subnet_views(rounds)
    return {
        "summary": summary,
        "rounds": rounds,
        "miners": miner_views,
        "subnets": subnet_index,
        "subnet_details": subnet_details,
        "history_rows": history_rows,
    }


def subnet_views(rounds: dict[int, dict]) -> tuple[list[dict], dict[int, dict]]:
    """Per-subnet read models: an index row for the latest round each subnet
    appears in, and its full history (one entry per round and family)."""
    history: dict[int, list[dict]] = {}
    latest: dict[int, dict] = {}
    for index in sorted(rounds):
        view = rounds[index]
        for ladder in view["ladders"]:
            netuid = int(ladder["netuid"])
            entry = {
                "round": index,
                "opens_at": view["opens_at"],
                "phase": view["phase"],
                "oracle_active": bool(view.get("oracle_active")),
                "metric": ladder["metric"],
                "horizon": ladder["horizon"],
                "base_value": ladder["base_value"],
                "scale_ppm": ladder["scale_ppm"],
                "resolves_at": ladder["resolves_at"],
                "rungs": [
                    {
                        "rung": rung["rung"],
                        "threshold": rung["threshold"],
                        "reference_bp": rung["reference_bp"],
                        "oracle_bp": rung["oracle_bp"],
                        "outcome": rung["outcome"],
                    }
                    for rung in ladder["rungs"]
                ],
            }
            history.setdefault(netuid, []).append(entry)
            slot = latest.setdefault(netuid, {"netuid": netuid, "round": index, "families": {}})
            if slot["round"] != index:
                slot["round"] = index
                slot["families"] = {}
            middle = next((r for r in ladder["rungs"] if r["rung"] == "z00"), ladder["rungs"][len(ladder["rungs"]) // 2])
            slot["families"][factory.family_key(ladder["metric"], ladder["horizon"])] = {
                "base_value": ladder["base_value"],
                "scale_ppm": ladder["scale_ppm"],
                "oracle_bp": middle["oracle_bp"],
                "reference_bp": middle["reference_bp"],
            }
    index_rows = []
    details: dict[int, dict] = {}
    for netuid in sorted(history):
        resolved_count = sum(
            1
            for entry in history[netuid]
            for rung in entry["rungs"]
            if rung["outcome"] is not None
        )
        scored = [
            (rung["oracle_bp"] if rung["oracle_bp"] is not None else rung["reference_bp"], rung["reference_bp"], rung["outcome"])
            for entry in history[netuid]
            if entry.get("oracle_active")
            for rung in entry["rungs"]
            if rung["outcome"] is not None
        ]
        row = {
            **latest[netuid],
            "rounds": len({entry["round"] for entry in history[netuid]}),
            "resolved": resolved_count,
            "scored_resolved": len(scored),
            "oracle_brier": _mean_brier([(p, y) for p, _, y in scored]),
            "reference_brier": _mean_brier([(r, y) for _, r, y in scored]),
        }
        index_rows.append(row)
        details[netuid] = {**row, "history": history[netuid]}
    return index_rows, details


def _blank_miner() -> dict:
    return {
        "sealed": 0,
        "admitted": 0,
        "rejected": 0,
        "last_rejection": None,
        "pairs": [],
        "reference_pairs": [],
    }


def _receipts(bundle: Bundle, hotkey: str) -> list[dict]:
    directory = bundle.root / "miners" / hotkey
    if not directory.exists():
        return []
    return [bundle.read(f"miners/{hotkey}/{path.name}") for path in sorted(directory.glob("*.json"))]


def write(
    bundle: Bundle,
    config: Config,
    out: Path,
    roles: dict | None = None,
    now: int | None = None,
    copy_bundle: bool = True,
    sections: bool = True,
) -> dict:
    document = build(bundle, config, now=now, roles=roles)
    document["summary"]["replay"] = bool(config.document.get("replay"))
    target = Bundle(out)
    target.write("summary.json", document["summary"])
    for index, view in document["rounds"].items():
        target.write(f"rounds/{index:05d}.json", view)
    for hotkey, view in document["miners"].items():
        target.write(f"miners/{hotkey}.json", view)
    target.write("subnets.json", {"updated_at": document["summary"]["updated_at"], "subnets": document["subnets"]})
    for netuid, view in document["subnet_details"].items():
        target.write(f"subnets/{netuid}.json", view)
    with open(out / "history.jsonl", "w", encoding="utf-8") as handle:
        handle.writelines(
            json.dumps(row, sort_keys=True, separators=(",", ":")) + "\n" for row in document["history_rows"]
        )
    public = out / "bundle"
    if public.exists():
        shutil.rmtree(public)
    archive = out / "bundle.tar.gz"
    if copy_bundle:
        skip = ["validator", "miners", ".*"] + ([] if sections else ["sections"])
        shutil.copytree(bundle.root, public, ignore=shutil.ignore_patterns(*skip))
        if sections:
            # the whole bundle as one download: unpacks to ./oracle, ready for
            # `taotell oracle recompute --data .` and `taotell oracle miner --data .`
            import tarfile

            with tarfile.open(archive, "w:gz") as tar:
                tar.add(public, arcname="oracle")
    elif archive.exists():
        archive.unlink()
    return {
        "summary": str(out / "summary.json"),
        "rounds": len(document["rounds"]),
        "miners": len(document["miners"]),
        "subnets": len(document["subnets"]),
        "history_rows": len(document["history_rows"]),
        "bundle": str(public),
    }
