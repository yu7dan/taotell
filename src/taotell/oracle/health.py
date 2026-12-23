"""Is the season up to date? Pure checks over a bundle, no chain access.

    taotell oracle health --data <data>

Exit status 0 when every event the schedule says is due has a file, the
validator's heartbeat is fresh, and 1 otherwise, so a cron job or a person can
use it as a smoke test. It never writes and never connects.
"""

from __future__ import annotations

import time

from taotell.oracle.rounds import iso
from taotell.oracle.store import Bundle, Config

# The validator reads anchors this long after a schedule time (validator.py).
FINALITY_MARGIN = 45
HEARTBEAT_STALE = 600


def check(
    bundle: Bundle,
    config: Config,
    now: int | None = None,
    heartbeat_stale: int = HEARTBEAT_STALE,
) -> dict:
    schedule = config.schedule
    now = int(time.time()) if now is None else int(now)
    settled = now - FINALITY_MARGIN
    warnings: list[str] = []
    latest_opened = schedule.latest_opened(settled)
    if latest_opened is not None:
        for index in range(max(0, latest_opened - 2), latest_opened + 1):
            if not bundle.exists(bundle.round_path(index, "round")):
                warnings.append(f"round {index} was due to open and has no round.json")
            if settled >= schedule.closes_at(index) and not bundle.exists(bundle.round_path(index, "sealed")):
                warnings.append(f"round {index} was due to close and has no sealed.json")
            if settled >= schedule.reveals_at(index) and not bundle.exists(bundle.round_path(index, "sheets")):
                warnings.append(f"round {index} was due to reveal and has no sheets.json")
            for horizon in schedule.horizons:
                if settled >= schedule.resolves_at(index, horizon) and not bundle.exists(
                    bundle.resolution_path(index, horizon)
                ):
                    warnings.append(f"round {index} +{horizon // 3600}h resolution was due and is missing")
    expected: int | None = None
    if latest_opened is not None:
        for index in range(latest_opened, max(-1, latest_opened - 8), -1):
            for horizon in schedule.horizons:
                moment = schedule.resolves_at(index, horizon)
                if moment <= settled and (expected is None or moment > expected):
                    expected = moment
    epochs = bundle.epoch_times()
    latest_epoch = max(epochs) if epochs else None
    if expected is not None and (latest_epoch is None or latest_epoch < expected):
        warnings.append(
            f"latest epoch is {iso(latest_epoch) if latest_epoch else 'missing'}, expected {iso(expected)}"
        )
    heartbeat = bundle.read("validator/heartbeat.json")
    age = None if not heartbeat or "at" not in heartbeat else max(0, now - int(heartbeat["at"]))
    if age is None:
        warnings.append("no validator heartbeat")
    elif age > heartbeat_stale:
        warnings.append(f"validator heartbeat is {age}s old")
    epoch = bundle.latest_epoch()
    return {
        "ok": not warnings,
        "now": iso(now),
        "latest_round": latest_opened,
        "latest_epoch": iso(latest_epoch) if latest_epoch is not None else None,
        "expected_epoch": iso(expected) if expected is not None else None,
        "batches": None if epoch is None else epoch["batches"],
        "skill_bp": None if epoch is None else epoch["skill_bp"],
        "heartbeat_age_s": age,
        "weights": bundle.read("validator/weights.json"),
        "warnings": warnings,
    }
