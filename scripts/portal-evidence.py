#!/usr/bin/env python
"""Write the static evidence the site's Mechanism page shows.

    uv run --extra miner python scripts/portal-evidence.py portal/public/data/evidence.json

Runs the attack lab, the rule comparison and the mainnet backtest with the
deployed scoring code and stores their results as JSON, so the page renders
the same numbers `taotell prove-mechanism --compare` and
`taotell oracle backtest` print.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from pathlib import Path

from taotell.oracle import backtest, lab
from taotell.oracle.strategies import FLEET, make


def main(out: Path) -> None:
    report = lab.run_lab()
    comparison = lab.compare_rules()
    sections = backtest.load_sections()
    summary = backtest.summarize(backtest.replay(sections, [make(name) for name in FLEET]))
    epoch = summary["epoch"]
    document = {
        "lab": {
            "seeds": report["seeds"],
            "questions": report["questions"],
            "batches": report["batches"],
            "passed": report["passed"],
            "single_identity_share": report["single_identity_share"],
            "honest_only": report["honest_only"],
            "rows": [
                {
                    "key": row.scenario.key,
                    "title": row.scenario.title,
                    "defense": row.scenario.defense,
                    "kind": row.scenario.kind,
                    "bound": row.scenario.bound,
                    "attacker_share": row.attacker_share,
                    "gain": row.gain,
                    "best_honest_share": row.best_honest_share,
                    "passed": row.passed,
                }
                for row in report["rows"]
            ],
        },
        "comparison": comparison,
        "backtest": {
            "sections": len(sections),
            "first_block": sections[0]["block"],
            "last_block": sections[-1]["block"],
            "rounds": summary["rounds"],
            "resolved": summary["resolved"],
            "voided": summary["voided"],
            "window_questions": summary["window_questions"],
            "window_batches": summary["window_batches"],
            "families": summary["families"],
            "skill_bp": epoch.skill_bp,
            "burn_bp": epoch.burn_bp,
            "ranking": epoch.ranking,
            "miners": {
                hotkey: {
                    "answered": r.answered,
                    "skill": (r.skill_sum / r.reference_brier_sum) if r.reference_brier_sum else 0.0,
                    "reason": r.reason,
                    "rank": r.rank,
                    "coefficient": r.coefficient / 10**9,
                    "weight_bp": r.weight_bp,
                }
                for hotkey, r in epoch.miners.items()
            },
        },
        "params": asdict(report["params"]),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(document, indent=1, sort_keys=True))
    print(f"wrote {out} ({out.stat().st_size} bytes)")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "portal/public/data/evidence.json"))
