"""Backtest: replay the factory, the reference and the reference miners over
recorded mainnet sections, and score them with the deployed scoring code.

    uv run --extra miner taotell oracle backtest

The dataset (``data/oracle/backtest/finney-sections.json.gz``) holds consecutive
finney state sections 1800 blocks (6 hours) apart. Section ``k`` is treated as
round ``k``'s open anchor and section ``k + horizon / 6h`` as its resolve
anchor. This ignores the one-hour commit window between open and close, so a
backtest horizon is measured from the open, not from the close. Everything
else is the live code path: :func:`factory.build_round`, :func:`factory.resolve`,
the base-rate reference, the strategies and :func:`contribution.compute_epoch`.

Nothing is fitted on the future: a strategy sees a round's outcomes only once
the round's resolve section is in the past, and base rates count only questions
resolved before a round opens.
"""

from __future__ import annotations

import gzip
import json
from dataclasses import dataclass, field
from pathlib import Path

from taotell.oracle import factory
from taotell.oracle.contribution import (
    BP,
    DEFAULT_PARAMS,
    EpochResult,
    Params,
    Resolved,
    brier_units,
    compute_epoch,
    compute_epoch_per_family,
)
from taotell.oracle.rounds import Schedule
from taotell.oracle.sdk import resolve_strategy
from taotell.oracle.strategies import FLEET, Strategy

DATASET = Path("data/oracle/backtest/finney-sections.json.gz")
DAY_BLOCKS = 7200


def load_sections(path: Path = DATASET) -> list[dict]:
    with gzip.open(path, "rb") as handle:
        return json.loads(handle.read())["sections"]


@dataclass
class Replay:
    schedule: Schedule
    questions: dict[str, factory.Question] = field(default_factory=dict)
    resolved: list[Resolved] = field(default_factory=list)
    resolved_round: dict[str, int] = field(default_factory=dict)  # question id -> resolving section index
    sheets: dict[str, dict[str, int]] = field(default_factory=dict)
    base_rates: dict[str, tuple[int, int]] = field(default_factory=dict)
    voided: int = 0
    rounds: int = 0


def replay(
    sections: list[dict],
    strategies: list[Strategy],
    factory_params: factory.FactoryParams = factory.DEFAULT_FACTORY,
) -> Replay:
    period_seconds = 6 * 3600
    schedule = Schedule(
        genesis=sections[0]["timestamp_ms"] // 1000,
        period=period_seconds,
        commit_window=3600,
        horizons=tuple(sorted({h for _, h in factory_params.families})),
    )
    run = Replay(schedule=schedule, sheets={s.name: {} for s in strategies})
    pending: dict[int, list[factory.Question]] = {}
    for index in range(len(sections)):
        # 1. everything resolving at this section becomes known first
        for question in pending.pop(index, []):
            outcome = factory.resolve(question, sections[index])
            if outcome is None:
                run.voided += 1
                continue
            run.resolved.append(
                Resolved(question.id, question.batch, question.reference_bp, outcome)
            )
            run.resolved_round[question.id] = index
            factory.add_base_rates(run.base_rates, question, outcome)
            for strategy in strategies:
                strategy.observe(question.id, outcome)
        # 2. the round opens: questions, then every strategy answers
        questions = factory.build_round(
            schedule, index, sections[: index + 1], run.base_rates, factory_params
        )
        if questions:
            run.rounds += 1
        for question in questions:
            run.questions[question.id] = question
            lag = max(1, round(question.horizon / period_seconds))
            if index + lag < len(sections):
                pending.setdefault(index + lag, []).append(question)
        for strategy in strategies:
            sheet = strategy.forecast(questions, sections[: index + 1], period_seconds)
            run.sheets[strategy.name].update(sheet)
    return run


def _brier(values: list[tuple[int, int]]) -> float:
    return sum(brier_units(p, y) for p, y in values) / len(values) / (BP * BP) if values else 0.0


def apply_ratchet(resolved: list[Resolved], baseline_sheet: dict[str, int]) -> list[Resolved]:
    """Replace the public reference with a promoted baseline strategy's answers
    where it answered (the Season-2 reference ratchet)."""
    return [
        Resolved(
            item.question_id,
            item.batch,
            int(baseline_sheet.get(item.question_id, item.reference_bp)),
            item.outcome,
        )
        for item in resolved
    ]


def summarize(
    run: Replay,
    params: Params = DEFAULT_PARAMS,
    window_rounds: int = 56,
    *,
    ratchet: str | None = None,
    per_family: bool = False,
) -> dict:
    """Scores over the final ``window_rounds`` resolving rounds (14 days)."""
    last = max(run.resolved_round.values())
    window = [r for r in run.resolved if run.resolved_round[r.question_id] > last - window_rounds]
    if ratchet:
        if ratchet not in run.sheets:
            raise ValueError(f"ratchet baseline {ratchet!r} is not among the backtest strategies")
        window = apply_ratchet(window, run.sheets[ratchet])
    ids = {r.question_id for r in window}
    sheets = {name: {q: v for q, v in sheet.items() if q in ids} for name, sheet in run.sheets.items()}
    seniority = {name: 30 * DAY_BLOCKS for name in sheets}
    if per_family:
        family_of = {r.question_id: run.questions[r.question_id].family for r in window}
        epoch, _ = compute_epoch_per_family(window, sheets, family_of, seniority, params)
    else:
        epoch = compute_epoch(window, sheets, seniority, params)
    families: dict[str, dict] = {}
    for item in window:
        family = run.questions[item.question_id].family
        slot = families.setdefault(family, {"reference": [], "miners": {name: [] for name in sheets}})
        slot["reference"].append((item.reference_bp, item.outcome))
        for name, sheet in sheets.items():
            if item.question_id in sheet:
                slot["miners"][name].append((sheet[item.question_id], item.outcome))
    table = {}
    for family, slot in sorted(families.items()):
        reference = _brier(slot["reference"])
        table[family] = {
            "questions": len(slot["reference"]),
            "reference_brier": reference,
            "miners": {
                name: {"answered": len(values), "brier": _brier(values)}
                for name, values in slot["miners"].items()
            },
        }
    return {
        "rounds": run.rounds,
        "resolved": len(run.resolved),
        "voided": run.voided,
        "window_questions": len(window),
        "window_batches": epoch.batches,
        "ratchet": ratchet,
        "per_family": per_family,
        "families": table,
        "base_rates": {k: (y, n) for k, (y, n) in sorted(run.base_rates.items())},
        "epoch": epoch,
    }


def render(summary: dict) -> str:
    epoch: EpochResult = summary["epoch"]
    mode_tags = []
    if summary.get("ratchet"):
        mode_tags.append(f"ratchet={summary['ratchet']}")
    if summary.get("per_family"):
        mode_tags.append("per-family walk")
    suffix = f"  |  {', '.join(mode_tags)}" if mode_tags else ""
    heading = (
        f"TaoTell backtest  |  {summary['rounds']} rounds, {summary['resolved']} resolved questions"
        f" ({summary['voided']} void)  |  scoring window: {summary['window_questions']} questions"
        f" in {summary['window_batches']} batches{suffix}"
    )
    lines = [
        heading,
        "",
        "Brier by family (window). Lower is better; a miner is listed where it answers.",
    ]
    for family, row in summary["families"].items():
        metric, horizon = family.split(":")
        lines.append(
            f"  {metric:16s} {int(horizon) // 3600:>2d}h  n={row['questions']:5d}"
            f"  reference {row['reference_brier']:.4f}"
        )
        for name, miner in row["miners"].items():
            if miner["answered"]:
                lines.append(
                    f"      {name:12s} {miner['brier']:.4f}  answered {miner['answered']:5d}"
                )
    lines.append("")
    lines.append(
        f"Oracle (fitted combination): removes {epoch.skill_bp / 100:.2f}% of the reference Brier loss"
    )
    lines.append("")
    lines.append(f"{'miner':14s} {'answered':>9s} {'own skill':>10s} {'gate':>24s} {'coef':>7s} {'weight':>8s}")
    for hotkey in sorted(epoch.miners):
        report = epoch.miners[hotkey]
        skill = (
            report.skill_sum / report.reference_brier_sum if report.reference_brier_sum else 0.0
        )
        lines.append(
            f"{hotkey:14s} {report.answered:9d} {skill:+10.2%} {report.reason:>24s}"
            f" {report.coefficient / 10**9:7.3f} {report.weight_bp / 100:7.2f}%"
        )
    lines.append(f"{'burned':14s} {'':9s} {'':10s} {'':24s} {'':7s} {epoch.burn_bp / 100:7.2f}%")
    return "\n".join(lines)


REPLAY_ADVERSARIES = ("coin", "reference", "noise", "clone", "jitter")


def write_replay_bundle(sections: list[dict], out: Path, strategies: list[Strategy]) -> dict:
    """Write the backtest as an evidence bundle, so the read model and the site
    can show 27 days of what the oracle would have published.

    A replay is not chain evidence and says so in its config (``"replay":
    true``): sheets come straight from the strategies instead of from sealed
    commitments, section ``k`` stands in for round ``k``'s open anchor and
    section ``k + horizon / 6h`` for its resolve anchor. Questions, references,
    outcomes, epochs and weights are produced by the live engine.
    """
    import random

    from taotell.oracle import engine
    from taotell.oracle.contribution import DEFAULT_PARAMS
    from taotell.oracle.sheet import ABSTAIN, value_from_bp
    from taotell.oracle.store import Bundle, Config, config_document

    period = 6 * 3600
    lookback = factory.DEFAULT_FACTORY.lookback_rounds
    first = lookback  # rounds before this one are history only
    genesis = sections[first]["timestamp_ms"] // 1000
    genesis -= genesis % 3600
    schedule = Schedule(genesis=genesis, period=period, commit_window=3600)
    bundle = Bundle(out / "oracle")
    document = config_document(
        netuid=674,
        scoring_network="replay",
        data_network="finney",
        schedule=schedule,
        factory=factory.DEFAULT_FACTORY,
        scoring=DEFAULT_PARAMS,
    )
    document["replay"] = True
    bundle.write("config.json", document)
    config = Config.load(bundle)

    names = [strategy.name for strategy in strategies] + list(REPLAY_ADVERSARIES)
    # Block numbers are fictional but ordered: the validator and the strategies
    # registered before the season, the adversaries after them, in list order.
    replay_block = 10_000_000
    registry = {"validator": {"uid": 0, "registered_at": replay_block - 300_000}}
    for uid, name in enumerate(names, start=1):
        registry[name] = {"uid": uid, "registered_at": replay_block - 250_000 + 1000 * uid}

    def stamp(section: dict, moment: int) -> dict:
        return {**section, "timestamp_ms": moment * 1000}

    for offset in range(first):
        moment = genesis - (first - offset) * period
        bundle.write(bundle.section_path(moment), stamp(sections[offset], moment))
    # warm the strategies on the history before round 0, as a live miner would be
    warm = replay(sections[: first + 1], strategies)
    del warm
    rounds = len(sections) - first
    pending: dict[int, list[tuple[int, int]]] = {}
    epochs = 0
    for index in range(rounds):
        position = first + index
        # A resolution falls on the instant this position's round closes. The
        # live validator handles the close first, so an epoch at that instant
        # takes its registry from the round just sealed; write epochs after it.
        due: set[int] = set()
        for round_index, horizon in pending.pop(position, []):
            moment = schedule.resolves_at(round_index, horizon)
            bundle.write(bundle.section_path(moment), stamp(sections[position], moment))
            round_doc = bundle.read(bundle.round_path(round_index, "round"))
            resolution = engine.resolution_document(
                round_doc, horizon, schedule.batch_id(round_index, horizon), stamp(sections[position], moment)
            )
            bundle.write(bundle.resolution_path(round_index, horizon), resolution)
            for question_id, outcome in resolution["outcomes"].items():
                if outcome is not None:
                    for strategy in strategies:
                        strategy.observe(question_id, int(outcome))
            due.add(moment)
        open_moment = schedule.opens_at(index)
        open_section = stamp(sections[position], open_moment)
        bundle.write(bundle.section_path(open_moment), open_section)
        round_doc = engine.build_round_document(bundle, config, index, open_section)
        bundle.write(bundle.round_path(index, "round"), round_doc)
        questions = [factory.Question.from_json(q) for q in round_doc["questions"]]
        history = engine.history_sections(bundle, config, index)
        answers: dict[str, dict[str, int]] = {
            strategy.name: strategy.forecast(questions, history, period) for strategy in strategies
        }
        rng = random.Random(f"replay:{index}")
        base = answers.get(strategies[0].name, {})
        answers["coin"] = {q.id: 5000 for q in questions}
        answers["reference"] = {q.id: q.reference_bp for q in questions}
        answers["noise"] = {q.id: min(9950, max(50, q.reference_bp + int(rng.gauss(0, 1500)))) for q in questions}
        answers["clone"] = dict(base)
        answers["jitter"] = {
            qid: min(9950, max(50, value + rng.choice((-100, -50, 0, 50, 100)))) for qid, value in base.items()
        }
        anchor = {
            "chain": "replay",
            "block": replay_block + 1800 * index,
            "hash": "",
            "timestamp_ms": schedule.closes_at(index) * 1000,
        }
        bundle.write(
            bundle.round_path(index, "sealed"),
            {
                "index": index,
                "close_anchor": anchor,
                "reveal_round": schedule.reveal_round(index),
                "registry": registry,
                "sealed": {name: {"commit_block": 0, "reveal_round": schedule.reveal_round(index), "ciphertext": ""} for name in names},
            },
        )
        bundle.write(
            bundle.round_path(index, "sheets"),
            {
                "index": index,
                "reveal_round": schedule.reveal_round(index),
                "drand_signature": "",
                "sheets": {
                    name: [
                        value_from_bp(answers[name][q.id]) if q.id in answers[name] else ABSTAIN
                        for q in questions
                    ]
                    for name in sorted(names)
                },
                "rejected": {},
            },
        )
        for moment in sorted(due):
            bundle.write(bundle.epoch_path(moment), engine.epoch_document(bundle, config, moment))
            epochs += 1
        for horizon in schedule.horizons:
            lag = max(1, round(horizon / period))
            if position + lag < len(sections):
                pending.setdefault(position + lag, []).append((index, horizon))
    return {"bundle": str(bundle.root), "rounds": rounds, "epochs": epochs, "now": schedule.opens_at(rounds - 1) + 2 * 3600}


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="taotell oracle backtest", description=__doc__.split("\n\n")[0])
    parser.add_argument("--data", default=str(DATASET))
    parser.add_argument("--strategies", default=",".join(FLEET))
    parser.add_argument("--window-rounds", type=int, default=56)
    parser.add_argument("--ratchet", default=None, help="promote a strategy as the public reference (Season-2 ratchet)")
    parser.add_argument("--per-family", action="store_true", help="score each question family independently (Season-2 per-family walk)")
    parser.add_argument("--bundle", default=None, help="also write the replay as an evidence bundle here")
    args = parser.parse_args(argv)
    sections = load_sections(Path(args.data))
    names = [name for name in args.strategies.split(",") if name]
    if args.ratchet and args.ratchet not in names:
        names.append(args.ratchet)
    strategies = [resolve_strategy(name) for name in names]
    if args.bundle:
        report = write_replay_bundle(sections, Path(args.bundle), strategies)
        print(json.dumps(report, indent=1))
        return 0
    run = replay(sections, strategies)
    print(render(summarize(run, window_rounds=args.window_rounds, ratchet=args.ratchet, per_family=args.per_family)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
