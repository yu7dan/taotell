#!/usr/bin/env python
"""Write parity vectors for the TypeScript port of the scoring core.

    uv run python scripts/portal-vectors.py portal/tests/vectors

Each vector is one epoch: the inputs of ``compute_epoch`` and everything it
returned, produced by the Python implementation. ``portal/tests/parity.test.ts``
feeds the inputs to ``portal/src/engine/contribution.ts`` and requires every
output to match exactly. Big integers are written as strings.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

from taotell.oracle import lab
from taotell.oracle.contribution import (
    COEF_ONE,
    Params,
    compute_epoch,
    floor_div,
    oracle_forecast_bp,
    to_u16,
)

CASES = [
    # (name, seed, batches, per_batch, scenario keys mixed in, params overrides)
    ("honest", 1, 24, 20, [], {}),
    ("sybil-and-noise", 2, 24, 20, ["sybil-exact-10", "coin-50", "copy-reference-20"], {}),
    ("jitter-and-copies", 3, 26, 18, ["sybil-jitter-10", "copy-incumbent-exact-5"], {}),
    ("reimplement", 4, 30, 16, ["reimplement-incumbent-5", "complement-pair"], {"full_payout_skill_bp": 2500}),
    ("lottery-short-window", 5, 22, 20, ["direction-lottery-250"], {"min_batches": 10}),
    ("loose-gate", 6, 24, 20, ["info-split", "underconfident"], {"z2_num": 4, "z2_den": 1, "rank_min_gain_bp": 0}),
]


def big(value: int) -> str:
    return str(int(value))


def build(name: str, seed: int, batches: int, per_batch: int, keys: list[str], overrides: dict) -> dict:
    world = lab.make_world(seed, batches, per_batch)
    sheets, seniority = lab.honest_population(world)
    by_key = {scenario.key: scenario for scenario in lab.SCENARIOS}
    for index, key in enumerate(keys):
        extra_sheets, extra_seniority = by_key[key].build(world)
        for hotkey, sheet in extra_sheets.items():
            # different scenarios reuse attacker names; keep them apart
            renamed = f"{hotkey}_{index}"
            sheets[renamed] = sheet
            seniority[renamed] = extra_seniority[hotkey] + index
    params = Params(**{**asdict(Params()), **overrides})
    return epoch_document(name, world, sheets, seniority, params)


def epoch_document(name: str, world: lab.World, sheets: dict, seniority: dict, params: Params) -> dict:
    result = compute_epoch(world.resolved, sheets, seniority, params)
    coefficients = result.coefficients()
    forecasts = {}
    for item in world.resolved[:40]:
        values = {h: s[item.question_id] for h, s in sheets.items() if item.question_id in s}
        forecasts[item.question_id] = oracle_forecast_bp(item.reference_bp, values, coefficients)
    burn_hotkey = "5Honest_baseline_only"
    return {
        "name": name,
        "params": asdict(params),
        "resolved": [asdict(item) for item in world.resolved],
        "sheets": sheets,
        "seniority": seniority,
        "expected": {
            "questions": result.questions,
            "batches": result.batches,
            "reference_loss": big(result.reference_loss),
            "oracle_loss": big(result.oracle_loss),
            "skill_bp": result.skill_bp,
            "miners_total_bp": result.miners_total_bp,
            "burn_bp": result.burn_bp,
            "weights_bp": result.weights_bp,
            "ranking": result.ranking,
            "miners": {
                hotkey: {
                    "answered": r.answered,
                    "batches": r.batches,
                    "skill_sum": big(r.skill_sum),
                    "brier_sum": big(r.brier_sum),
                    "reference_brier_sum": big(r.reference_brier_sum),
                    "gate_stat_num": big(r.gate_stat_num),
                    "gate_stat_den": big(r.gate_stat_den),
                    "eligible": r.eligible,
                    "reason": r.reason,
                    "rank": r.rank,
                    "coefficient": big(r.coefficient),
                    "pay": big(r.pay),
                    "weight_bp": r.weight_bp,
                }
                for hotkey, r in result.miners.items()
            },
            "forecasts": forecasts,
            "u16": to_u16(result.weights_bp, burn_hotkey, result.burn_bp),
            "burn_hotkey": burn_hotkey,
        },
    }


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for case in CASES:
        document = build(*case)
        path = out / f"epoch-{document['name']}.json"
        path.write_text(json.dumps(document, sort_keys=True, separators=(",", ":")))
        expected = document["expected"]
        print(f"{path.name}: {len(document['sheets'])} sheets, ranking {len(expected['ranking'])}, burn {expected['burn_bp']}")
    # A strictly better model registered four days ago has answered only the
    # last 16 of 40 batches: measured over the batches it could have answered,
    # it overtakes a 60-day incumbent. The same sheet from an old hotkey that
    # sat out the first 24 batches is charged for them and stays below.
    world = lab.make_world(7, 40, 25)
    incumbent = world.sheet((0, 1, 2), 0.03, "best")
    tail = set(world.ids[len(world.ids) - 16 * world.per_batch :])
    recent = {
        q: v for q, v in world.sheet((0, 1, 2, 3, 4), 0.03, "newcomer").items() if q in tail
    }
    cases = (
        ("newcomer-overtakes", {"5Old": incumbent, "5New": recent}, {"5Old": 60 * lab.DAY_BLOCKS, "5New": 16 * 1800}),
        ("abstainer-below", {"5Old": incumbent, "5Idle": recent}, {"5Old": 60 * lab.DAY_BLOCKS, "5Idle": 60 * lab.DAY_BLOCKS}),
    )
    for name, sheets, seniority in cases:
        epoch = epoch_document(name, world, sheets, seniority, Params())
        path = out / f"epoch-{name}.json"
        path.write_text(json.dumps(epoch, sort_keys=True, separators=(",", ":")))
        expected = epoch["expected"]
        print(f"{path.name}: ranking {expected['ranking']}, weights {expected['weights_bp']}")
    primitives = {
        "coef_one": big(COEF_ONE),
        "floor_div": [[big(n), big(d), big(floor_div(n, d))] for n in (-10**20 - 7, -9, -8, -1, 0, 1, 7, 10**20 + 3) for d in (1, 2, 3, 10**9)],
    }
    (out / "primitives.json").write_text(json.dumps(primitives, sort_keys=True))


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "portal/tests/vectors"))
