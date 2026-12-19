"""The oracle engine: pure steps from pinned chain reads to a weight vector.

Each function here turns documents into a document. None of them talks to a
chain or reads a clock: the validator loop (``validator.py``) fetches the
pinned inputs and calls these, and ``taotell oracle recompute`` calls the same
functions on a stored bundle to check that the outputs follow from the inputs.
"""

from __future__ import annotations

from dataclasses import asdict

from taotell.oracle import chainio, factory
from taotell.oracle.contribution import (
    COEF_ONE,
    EpochResult,
    Resolved,
    compute_epoch,
    monotone,
    oracle_forecast_bp,
)
from taotell.oracle.store import Bundle, Config, digest

DAY = 86400


def base_rates_before(bundle: Bundle, config: Config, unix_seconds: int) -> dict[str, tuple[int, int]]:
    """Rung base rates from every question that resolved strictly before a time."""
    rates: dict[str, tuple[int, int]] = {}
    schedule = config.schedule
    for index in bundle.round_indices():
        document = None
        for horizon in schedule.horizons:
            if schedule.resolves_at(index, horizon) >= unix_seconds:
                continue
            resolution = bundle.read(bundle.resolution_path(index, horizon))
            if resolution is None:
                continue
            if document is None:
                document = bundle.read(bundle.round_path(index, "round"))
            questions = {q["id"]: factory.Question.from_json(q) for q in document["questions"]}
            for question_id, outcome in resolution["outcomes"].items():
                if outcome is not None:
                    factory.add_base_rates(rates, questions[question_id], int(outcome))
    return rates


def history_sections(bundle: Bundle, config: Config, index: int) -> list[dict]:
    """Open-time sections of the rounds leading to ``index``, oldest first.

    Rounds before the first one are virtual: their open times are still on the
    schedule grid, and their sections exist only to estimate volatility.
    """
    schedule = config.schedule
    sections = []
    for offset in range(config.factory.lookback_rounds, -1, -1):
        moment = schedule.genesis + (index - offset) * schedule.period
        document = bundle.read(bundle.section_path(moment))
        if document is not None:
            sections.append(document)
    return sections


def build_round_document(bundle: Bundle, config: Config, index: int, open_section: dict) -> dict:
    schedule = config.schedule
    sections = history_sections(bundle, config, index)
    if not sections or sections[-1]["block"] != open_section["block"]:
        raise ValueError("the open section must be stored before the round is built")
    rates = base_rates_before(bundle, config, schedule.opens_at(index))
    questions = factory.build_round(schedule, index, sections, rates, config.factory)
    return {
        "index": index,
        "opens_at": schedule.opens_at(index),
        "closes_at": schedule.closes_at(index),
        "reveal_round": schedule.reveal_round(index),
        "reveals_at": schedule.reveals_at(index),
        "open_anchor": {key: open_section[key] for key in ("chain", "block", "hash", "timestamp_ms")},
        "history_blocks": [section["block"] for section in sections],
        "base_rates": {key: list(value) for key, value in sorted(rates.items())},
        "questions": [question.to_json() for question in questions],
    }


def sealed_document(index: int, close_anchor: dict, registry: dict, sealed: dict, reveal_round: int) -> dict:
    """Only commitments sealed to this round's drand round are kept."""
    return {
        "index": index,
        "close_anchor": {key: close_anchor[key] for key in ("chain", "block", "hash", "timestamp_ms")},
        "reveal_round": reveal_round,
        "registry": registry,
        "sealed": {
            hotkey: {
                "commit_block": entry.commit_block,
                "reveal_round": entry.reveal_round,
                "ciphertext": entry.ciphertext.hex(),
            }
            for hotkey, entry in sorted(sealed.items())
            if entry.reveal_round == reveal_round
        },
    }


def sheets_document(round_document: dict, sealed_doc: dict, drand_signature_hex: str) -> dict:
    """Open the sealed commitments of a round with its drand signature."""
    sealed = {
        hotkey: chainio.Sealed(
            hotkey=hotkey,
            commit_block=int(entry["commit_block"]),
            reveal_round=int(entry["reveal_round"]),
            ciphertext=bytes.fromhex(entry["ciphertext"]),
        )
        for hotkey, entry in sealed_doc["sealed"].items()
    }
    public_keys = {hotkey: chainio.public_key_of(hotkey) for hotkey in sealed_doc["registry"]}
    sheets, rejected = chainio.admit(
        sealed,
        reveal_round=int(round_document["reveal_round"]),
        round_index=int(round_document["index"]),
        questions=len(round_document["questions"]),
        drand_signature_hex=drand_signature_hex,
        public_keys=public_keys,
    )
    return {
        "index": round_document["index"],
        "reveal_round": round_document["reveal_round"],
        "drand_signature": drand_signature_hex,
        "sheets": {hotkey: list(sheet.values) for hotkey, sheet in sorted(sheets.items())},
        "rejected": dict(sorted(rejected.items())),
    }


def resolution_document(round_document: dict, horizon: int, batch: str, section: dict) -> dict:
    outcomes: dict[str, int | None] = {}
    values: dict[str, int | None] = {}
    for raw in round_document["questions"]:
        question = factory.Question.from_json(raw)
        if question.horizon != horizon:
            continue
        outcomes[question.id] = factory.resolve(question, section)
        row = section["subnets"].get(str(question.netuid))
        values[f"{question.netuid}:{question.metric}"] = factory.metric_value(question.metric, row)
    return {
        "index": round_document["index"],
        "horizon": horizon,
        "batch": batch,
        "anchor": {key: section[key] for key in ("chain", "block", "hash", "timestamp_ms")},
        "values": dict(sorted(values.items())),
        "outcomes": dict(sorted(outcomes.items())),
    }


def answers_of(round_document: dict, sheets_doc: dict | None) -> dict[str, dict[str, int]]:
    """``{hotkey: {question_id: probability_bp}}`` for one round."""
    if not sheets_doc:
        return {}
    from taotell.oracle.sheet import ABSTAIN, STEP_BP

    ids = [question["id"] for question in round_document["questions"]]
    return {
        hotkey: {qid: value * STEP_BP for qid, value in zip(ids, values) if value != ABSTAIN}
        for hotkey, values in sheets_doc["sheets"].items()
    }


def epoch_document(bundle: Bundle, config: Config, batch_time: int) -> dict:
    """Score the window ending at ``batch_time`` (the resolve time of a batch).

    The window is ``(batch_time - window_days, batch_time]`` by resolve time.
    Seniority is measured at the close anchor of the latest round sealed at or
    before ``batch_time``, from the registry stored with it.
    """
    schedule = config.schedule
    start = batch_time - config.window_days * DAY
    resolved: list[Resolved] = []
    sheets: dict[str, dict[str, int]] = {}
    inputs: list[list[str]] = []
    registry: dict[str, dict] = {}
    registry_block = 0
    for index in bundle.round_indices():
        if schedule.opens_at(index) > batch_time:
            break
        round_doc = None
        used = False
        for horizon in schedule.horizons:
            moment = schedule.resolves_at(index, horizon)
            if not start < moment <= batch_time:
                continue
            path = bundle.resolution_path(index, horizon)
            resolution = bundle.read(path)
            if resolution is None:
                continue
            if round_doc is None:
                round_doc = bundle.read(bundle.round_path(index, "round"))
            reference = {q["id"]: int(q["reference_bp"]) for q in round_doc["questions"]}
            for question_id, outcome in resolution["outcomes"].items():
                if outcome is None:
                    continue
                resolved.append(
                    Resolved(question_id, resolution["batch"], reference[question_id], int(outcome))
                )
            inputs.append([path, bundle.file_digest(path) or ""])
            used = True
        if used:
            sheets_path = bundle.round_path(index, "sheets")
            sheets_doc = bundle.read(sheets_path)
            for hotkey, answers in answers_of(round_doc, sheets_doc).items():
                sheets.setdefault(hotkey, {}).update(answers)
            for name in ("round", "sealed", "sheets"):
                path = bundle.round_path(index, name)
                inputs.append([path, bundle.file_digest(path) or ""])
        sealed_doc = bundle.read(bundle.round_path(index, "sealed"))
        if sealed_doc and schedule.closes_at(index) <= batch_time:
            registry = sealed_doc["registry"]
            registry_block = int(sealed_doc["close_anchor"]["block"])
    wanted = {item.question_id for item in resolved}
    sheets = {
        hotkey: {qid: value for qid, value in answers.items() if qid in wanted}
        for hotkey, answers in sheets.items()
        if hotkey in registry
    }
    seniority = {
        hotkey: max(0, registry_block - int(row["registered_at"]))
        for hotkey, row in registry.items()
    }
    result: EpochResult = compute_epoch(resolved, sheets, seniority, config.scoring)
    burn_hotkey = next((h for h, row in registry.items() if int(row["uid"]) == 0), None)
    return {
        "batch_time": batch_time,
        "window": {"from": start, "to": batch_time},
        "registry_block": registry_block,
        "questions": result.questions,
        "batches": result.batches,
        "reference_loss": str(result.reference_loss),
        "oracle_loss": str(result.oracle_loss),
        "skill_bp": result.skill_bp,
        "miners_total_bp": result.miners_total_bp,
        "burn_bp": result.burn_bp,
        "burn_hotkey": burn_hotkey,
        "weights_bp": dict(sorted(result.weights_bp.items())),
        "miners": {
            hotkey: {
                key: (str(value) if isinstance(value, int) and abs(value) > 2**53 else value)
                for key, value in asdict(report).items()
                if key != "hotkey"
            }
            for hotkey, report in sorted(result.miners.items())
        },
        "inputs": sorted(inputs),
        "inputs_digest": digest(sorted(inputs)),
    }


def weights_u16(epoch: dict) -> dict[str, int]:
    from taotell.oracle.contribution import to_u16

    return to_u16(
        {h: int(v) for h, v in epoch["weights_bp"].items()},
        epoch.get("burn_hotkey"),
        int(epoch["burn_bp"]),
    )


def chain_vector(epoch: dict | None, burn_hotkey: str | None) -> dict[str, int]:
    """The u16 vector a validator puts on chain.

    Before the first epoch nothing has been scored, so nothing is owed to any
    miner: the whole vector goes to the burn target. Leaving the chain without
    a vector instead would let a stale one from an earlier season keep paying.
    """
    if epoch is None:
        return {burn_hotkey: 65535} if burn_hotkey else {}
    return weights_u16(epoch)


def oracle_forecasts(round_document: dict, sheets_doc: dict | None, epoch: dict | None) -> dict[str, int]:
    """Published oracle probability per question of a revealed round."""
    coefficients = {
        hotkey: int(report["coefficient"])
        for hotkey, report in (epoch or {}).get("miners", {}).items()
        if int(report.get("coefficient") or 0) > 0
    }
    answers = answers_of(round_document, sheets_doc)
    forecasts = {}
    ladders: dict[tuple, list[str]] = {}
    for question in round_document["questions"]:
        values = {h: a[question["id"]] for h, a in answers.items() if question["id"] in a}
        forecasts[question["id"]] = oracle_forecast_bp(
            int(question["reference_bp"]), values, coefficients
        )
        key = (question["netuid"], question["metric"], question["horizon"])
        ladders.setdefault(key, []).append(question["id"])
    # A ladder's thresholds rise, so its published probabilities must not.
    thresholds = {q["id"]: int(q["threshold"]) for q in round_document["questions"]}
    for ids in ladders.values():
        ordered = sorted(ids, key=lambda question_id: thresholds[question_id])
        for question_id, value in zip(ordered, monotone([forecasts[i] for i in ordered])):
            forecasts[question_id] = value
    return forecasts


__all__ = [
    "COEF_ONE",
    "answers_of",
    "base_rates_before",
    "build_round_document",
    "epoch_document",
    "history_sections",
    "oracle_forecasts",
    "resolution_document",
    "sealed_document",
    "sheets_document",
    "weights_u16",
]
