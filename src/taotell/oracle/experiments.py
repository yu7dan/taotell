"""Mechanism experiments: what the scoring rule does to incumbents and payouts.

Two questions the attack lab does not answer, measured with the deployed
:func:`taotell.oracle.contribution.compute_epoch`:

Stickiness. How long must a strictly better newcomer answer before it can
overtake a 60-day incumbent, and what is it paid meanwhile? A synthetic world
(the attack lab's) with five 30-day incumbents is scored with one challenger
registered ``k`` batches ago, for a sweep of ``k``. Two challengers are tried:
one with an information component the incumbent lacks, and a re-implementation
of the incumbent's own model with fresh noise. Answers do not depend on chance
alone: every row is averaged over seeds, and the report says how many seeds
saw an overtake rather than hiding the spread.

Concentration. On the 60-day mainnet replay, how is emission split across
epochs: the largest single recipient, the burned share, the number of paid
miners and the Herfindahl index of all recipients including the burn. Each
resolving round is one epoch over a trailing 14-day window, computed with the
same code the live validator runs.

Both runs are deterministic. Nothing here writes to a bundle or the chain.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any

from taotell.oracle import lab
from taotell.oracle.contribution import (
    BP,
    DEFAULT_PARAMS,
    EpochResult,
    Params,
    compute_epoch,
)

# One 6-hour batch in blocks (12-second slots).
BATCH_BLOCKS = lab.DAY_BLOCKS // 4
INCUMBENT = "5Honest_best_123"
CHALLENGER = "5Challenger"
STICKINESS_TENURES = (1, 2, 3, 4, 6, 8, 12, 16, 20, 24, 32, 40)
CHALLENGERS = (
    # name, information components, sheet noise tag; the incumbent sees (0, 1, 2)
    ("better", (0, 1, 2, 3), "challenger-better"),
    ("reimplementation", (0, 1, 2), "challenger-reimplementation"),
)
DEFAULT_SEEDS = tuple(range(1, 21))
DATASET = Path("data/oracle/backtest/finney-sections-60d.json.gz")


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _stats(values: list[int]) -> dict[str, float]:
    ordered = sorted(values)
    if not ordered:
        return {"mean": 0.0, "median": 0.0, "min": 0.0, "max": 0.0}
    middle = len(ordered) // 2
    median = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
    return {
        "mean": round(_mean(values), 1),
        "median": round(float(median), 1),
        "min": float(ordered[0]),
        "max": float(ordered[-1]),
    }


def stickiness(
    seeds: tuple[int, ...] = DEFAULT_SEEDS,
    batches: int = 40,
    per_batch: int = 25,
    tenures: tuple[int, ...] = STICKINESS_TENURES,
    params: Params = DEFAULT_PARAMS,
) -> dict[str, Any]:
    """Score one challenger at each tenure against the lab's honest population."""
    worlds = [lab.make_world(seed, batches, per_batch) for seed in seeds]
    rows: list[dict[str, Any]] = []
    for variant, components, tag in CHALLENGERS:
        for tenure in tenures:
            overtakes = 0
            eligible = 0
            challenger_share: list[int] = []
            incumbent_share: list[int] = []
            for world in worlds:
                sheets, seniority = lab.honest_population(world)
                sheets = dict(sheets)
                seniority = dict(seniority)
                sheets[CHALLENGER] = world.sheet(components, 0.03, tag)
                seniority[CHALLENGER] = tenure * BATCH_BLOCKS
                result = compute_epoch(world.resolved, sheets, seniority, params)
                own = result.miners[CHALLENGER]
                rival = result.miners[INCUMBENT]
                eligible += int(own.eligible)
                if own.rank and rival.rank and own.rank < rival.rank:
                    overtakes += 1
                challenger_share.append(result.weights_bp.get(CHALLENGER, 0))
                incumbent_share.append(result.weights_bp.get(INCUMBENT, 0))
            rows.append(
                {
                    "variant": variant,
                    "tenure": tenure,
                    "eligible": round(eligible / len(worlds), 3),
                    "overtakes": round(overtakes / len(worlds), 3),
                    "challenger_share_bp": round(_mean(challenger_share), 1),
                    "challenger_median_bp": _stats(challenger_share)["median"],
                    "incumbent_share_bp": round(_mean(incumbent_share), 1),
                }
            )
    majority: dict[str, int | None] = {}
    for variant, _, _ in CHALLENGERS:
        hit = next(
            (row["tenure"] for row in rows if row["variant"] == variant and row["overtakes"] >= 0.5),
            None,
        )
        majority[variant] = hit
    return {
        "seeds": list(seeds),
        "batches": batches,
        "per_batch": per_batch,
        "tenures": list(tenures),
        "rows": rows,
        "first_majority_overtake": majority,
    }


def _epoch_shares(result: EpochResult) -> dict[str, Any]:
    recipients = dict(result.weights_bp)
    if result.burn_bp:
        recipients["burn"] = result.burn_bp
    top = max(result.weights_bp.items(), key=lambda item: (item[1], item[0]), default=(None, 0))
    return {
        "paid": len(result.weights_bp),
        "top_hotkey": top[0],
        "top_share_bp": top[1],
        "hhi": sum(value * value for value in recipients.values()) / (BP * BP),
    }


def concentration(
    run: Any,
    params: Params = DEFAULT_PARAMS,
    window_rounds: int = 56,
    step: int = 1,
) -> dict[str, Any]:
    """Emission split across every resolving round of a replay.

    ``run`` carries ``resolved``, ``resolved_round`` and ``sheets`` as
    :class:`taotell.oracle.backtest.Replay` does. Round ``r``'s epoch scores
    questions resolved in sections ``r - window_rounds < s <= r``.
    """
    rounds = sorted(set(run.resolved_round.values()))
    sampled = rounds[::step]
    seniority = {name: 30 * lab.DAY_BLOCKS for name in run.sheets}
    burn: list[int] = []
    skill: list[int] = []
    top: list[int] = []
    paid: list[int] = []
    hhi: list[float] = []
    top_miner: Counter[str] = Counter()
    first = last = None
    empty = 0
    for r in sampled:
        window = [
            item
            for item in run.resolved
            if r - window_rounds < run.resolved_round[item.question_id] <= r
        ]
        if not window or len({item.batch for item in window}) < params.min_batches:
            continue
        ids = {item.question_id for item in window}
        sheets = {
            name: {qid: value for qid, value in sheet.items() if qid in ids}
            for name, sheet in run.sheets.items()
        }
        result = compute_epoch(window, sheets, seniority, params)
        shares = _epoch_shares(result)
        first = r if first is None else first
        last = r
        # An epoch with no eligible miner pays nobody; those are counted, not
        # averaged in, so warm-up rounds do not drag the payout statistics.
        if not shares["paid"]:
            empty += 1
            continue
        burn.append(result.burn_bp)
        skill.append(result.skill_bp)
        top.append(shares["top_share_bp"])
        paid.append(shares["paid"])
        hhi.append(shares["hhi"])
        if shares["top_hotkey"]:
            top_miner[shares["top_hotkey"]] += 1
    return {
        "window_rounds": window_rounds,
        "step": step,
        "epochs": len(skill) + empty,
        "paid_epochs": len(skill),
        "unpaid_epochs": empty,
        "first_round": first,
        "last_round": last,
        "skill_bp": _stats(skill),
        "burn_bp": _stats(burn),
        "top_share_bp": _stats(top),
        "paid_miners": _stats(paid),
        "hhi": {
            "mean": round(_mean(hhi), 4),
            "min": round(min(hhi), 4) if hhi else 0.0,
            "max": round(max(hhi), 4) if hhi else 0.0,
        },
        "top_miner_epochs": dict(top_miner.most_common()),
        "top_over_half": sum(1 for value in top if value > BP // 2),
    }


def replay_concentration(
    dataset: Path = DATASET,
    params: Params = DEFAULT_PARAMS,
    window_rounds: int = 56,
    step: int = 1,
) -> dict[str, Any]:
    """Replay the recorded mainnet sections and run :func:`concentration`."""
    from taotell.oracle import backtest
    from taotell.oracle.strategies import FLEET, make

    sections = backtest.load_sections(dataset)
    run = backtest.replay(sections, [make(name) for name in FLEET])
    report = concentration(run, params, window_rounds=window_rounds, step=step)
    return {"dataset": str(dataset), **report}


def render_stickiness(report: dict[str, Any]) -> str:
    lines = [
        (
            f"Stickiness  |  {report['batches']} batches x {report['per_batch']} questions,"
            f" {len(report['seeds'])} seeds  |  challenger registered k batches before the latest resolution"
        ),
        "",
        f"{'k':>3s}  {'eligible':>8s}  {'overtakes':>9s}  {'challenger':>11s}  {'typical':>8s}  {'incumbent':>10s}",
    ]
    for variant, _, _ in CHALLENGERS:
        lines.append(
            f"  {variant}: challenger has "
            + ("one more information component" if variant == "better" else "the same information, own noise")
        )
        for row in (item for item in report["rows"] if item["variant"] == variant):
            lines.append(
                f"{row['tenure']:3d}  {row['eligible']:8.0%}  {row['overtakes']:9.0%}"
                f"  {row['challenger_share_bp'] / 100:10.2f}%  {row['challenger_median_bp'] / 100:7.2f}%"
                f"  {row['incumbent_share_bp'] / 100:9.2f}%"
            )
        hit = report["first_majority_overtake"].get(variant)
        lines.append(f"  overtakes on at least half the seeds from: {hit if hit is not None else 'never'}")
        lines.append("")
    lines.append(
        "Shares are emission weights: mean and median over seeds for the challenger, mean for the incumbent;"
        " the rest of the emission burns."
    )
    return "\n".join(lines)


def render_concentration(report: dict[str, Any]) -> str:
    lines = [
        (
            f"Concentration  |  {report.get('dataset', 'replay')}  |  {report['epochs']} epochs"
            f" over a {report['window_rounds']}-round trailing window"
            f" (rounds {report['first_round']}-{report['last_round']})"
        ),
        (
            f"  {report['paid_epochs']} paid at least one miner;"
            f" {report['unpaid_epochs']} paid nobody and are excluded from the averages below"
        ),
        "",
    ]
    for label, key, digits in (
        ("oracle skill (bp)", "skill_bp", 1),
        ("burned (bp of 10000)", "burn_bp", 1),
        ("largest miner (bp)", "top_share_bp", 1),
        ("paid miners", "paid_miners", 2),
    ):
        stats = report[key]
        lines.append(
            f"{label:24s} mean {stats['mean']:8.{digits}f}  median {stats['median']:8.{digits}f}"
            f"  min {stats['min']:8.{digits}f}  max {stats['max']:8.{digits}f}"
        )
    lines.append(
        f"{'HHI (incl. burn)':24s} mean {report['hhi']['mean']:8.4f}"
        f"  min {report['hhi']['min']:8.4f}  max {report['hhi']['max']:8.4f}"
    )
    lines.append(
        f"epochs where one miner takes over half: {report['top_over_half']} of {report['paid_epochs']}"
    )
    if report["top_miner_epochs"]:
        lines.append(
            "epochs won by: "
            + ", ".join(f"{name} {count}" for name, count in report["top_miner_epochs"].items())
        )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="taotell oracle experiment",
        description=__doc__.split("\n\n")[0],
    )
    parser.add_argument("--only", choices=("stickiness", "concentration"), default=None)
    parser.add_argument("--data", default=str(DATASET), help="recorded sections for the concentration run")
    parser.add_argument("--seeds", default=",".join(str(seed) for seed in DEFAULT_SEEDS))
    parser.add_argument("--window-rounds", type=int, default=56)
    parser.add_argument("--step", type=int, default=1, help="score every Nth resolving round")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)
    seeds = tuple(int(seed) for seed in args.seeds.split(",") if seed)
    report: dict[str, Any] = {}
    if args.only in (None, "stickiness"):
        report["stickiness"] = stickiness(seeds=seeds)
    if args.only in (None, "concentration"):
        report["concentration"] = replay_concentration(
            Path(args.data), window_rounds=args.window_rounds, step=args.step
        )
    if args.json:
        print(json.dumps(report, indent=1, sort_keys=True))
        return 0
    parts = []
    if "stickiness" in report:
        parts.append(render_stickiness(report["stickiness"]))
    if "concentration" in report:
        parts.append(render_concentration(report["concentration"]))
    print("\n\n".join(parts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
