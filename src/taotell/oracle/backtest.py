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
)
from taotell.oracle.rounds import Schedule
from taotell.oracle.strategies import STRATEGIES, Strategy, make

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


def summarize(run: Replay, params: Params = DEFAULT_PARAMS, window_rounds: int = 56) -> dict:
    """Scores over the final ``window_rounds`` resolving rounds (14 days)."""
    last = max(run.resolved_round.values())
    window = [r for r in run.resolved if run.resolved_round[r.question_id] > last - window_rounds]
    ids = {r.question_id for r in window}
    sheets = {name: {q: v for q, v in sheet.items() if q in ids} for name, sheet in run.sheets.items()}
    seniority = {name: 30 * DAY_BLOCKS for name in sheets}
    epoch: EpochResult = compute_epoch(window, sheets, seniority, params)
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
        "families": table,
        "base_rates": {k: (y, n) for k, (y, n) in sorted(run.base_rates.items())},
        "epoch": epoch,
    }


def render(summary: dict) -> str:
    epoch: EpochResult = summary["epoch"]
    heading = (
        f"TaoTell backtest  |  {summary['rounds']} rounds, {summary['resolved']} resolved questions"
        f" ({summary['voided']} void)  |  scoring window: {summary['window_questions']} questions"
        f" in {summary['window_batches']} batches"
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


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="taotell oracle backtest", description=__doc__.split("\n\n")[0])
    parser.add_argument("--data", default=str(DATASET))
    parser.add_argument("--strategies", default=",".join(STRATEGIES))
    parser.add_argument("--window-rounds", type=int, default=56)
    args = parser.parse_args(argv)
    sections = load_sections(Path(args.data))
    strategies = [make(name) for name in args.strategies.split(",") if name]
    run = replay(sections, strategies)
    print(render(summarize(run, window_rounds=args.window_rounds)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
