"""Health: due files missing or a silent heartbeat are named; a fresh bundle passes."""

from __future__ import annotations

from pathlib import Path

from taotell.oracle.contribution import DEFAULT_PARAMS
from taotell.oracle.factory import DEFAULT_FACTORY
from taotell.oracle.health import check
from taotell.oracle.rounds import Schedule, parse_iso
from taotell.oracle.store import Bundle, Config, config_document

GENESIS = parse_iso("2026-12-20T00:00:00Z")


def _bundle(tmp_path: Path, schedule: Schedule, now: int) -> Bundle:
    bundle = Bundle(tmp_path / "oracle")
    bundle.write(
        "config.json",
        config_document(
            netuid=674,
            scoring_network="test",
            data_network="finney",
            schedule=schedule,
            factory=DEFAULT_FACTORY,
            scoring=DEFAULT_PARAMS,
        ),
    )
    bundle.write("validator/heartbeat.json", {"at": now - 10})
    return bundle


def test_a_complete_bundle_is_healthy(tmp_path: Path) -> None:
    schedule = Schedule(genesis=GENESIS)
    now = schedule.closes_at(0) + 3600 + 45  # after the close and reveal, before any resolution
    bundle = _bundle(tmp_path, schedule, now)
    bundle.write(bundle.round_path(0, "round"), {"index": 0})
    bundle.write(bundle.round_path(0, "sealed"), {"index": 0})
    bundle.write(bundle.round_path(0, "sheets"), {"index": 0})
    report = check(bundle, Config.load(bundle), now=now)
    assert report["ok"] and report["warnings"] == []
    assert report["latest_round"] == 0
    assert report["expected_epoch"] is None
    assert report["heartbeat_age_s"] == 10


def test_missing_due_files_are_named(tmp_path: Path) -> None:
    schedule = Schedule(genesis=GENESIS)
    now = schedule.resolves_at(0, 6 * 3600) + 60  # the 6h resolution is due
    bundle = _bundle(tmp_path, schedule, now)
    bundle.write(bundle.round_path(0, "round"), {"index": 0})
    report = check(bundle, Config.load(bundle), now=now)
    assert not report["ok"]
    text = " | ".join(report["warnings"])
    assert "sealed.json" in text and "sheets.json" in text and "resolution was due" in text
    assert "latest epoch is missing" in text


def test_a_stale_heartbeat_is_a_warning(tmp_path: Path) -> None:
    schedule = Schedule(genesis=GENESIS)
    now = schedule.opens_at(0) + 3600  # inside round 0's commit window
    bundle = _bundle(tmp_path, schedule, now)
    bundle.write(bundle.round_path(0, "round"), {"index": 0})
    bundle.write("validator/heartbeat.json", {"at": now - 3600})
    report = check(bundle, Config.load(bundle), now=now)
    assert not report["ok"] and any("heartbeat" in w for w in report["warnings"])


def test_an_epoch_older_than_the_latest_resolution_is_a_warning(tmp_path: Path) -> None:
    schedule = Schedule(genesis=GENESIS)
    moment = schedule.resolves_at(0, 6 * 3600)
    now = moment + 120
    bundle = _bundle(tmp_path, schedule, now)
    bundle.write(bundle.round_path(0, "round"), {"index": 0})
    bundle.write(bundle.round_path(0, "sealed"), {"index": 0})
    bundle.write(bundle.round_path(0, "sheets"), {"index": 0})
    bundle.write(bundle.resolution_path(0, 6 * 3600), {"outcomes": {}})
    # round 1 opened at 6h and closed an hour later, which is the resolve moment
    for name in ("round", "sealed", "sheets"):
        bundle.write(bundle.round_path(1, name), {"index": 1})
    bundle.write(bundle.epoch_path(moment - 6 * 3600), {"batches": 1, "skill_bp": 0})
    report = check(bundle, Config.load(bundle), now=now)
    assert not report["ok"] and any("expected" in w for w in report["warnings"])
    bundle.write(bundle.epoch_path(moment), {"batches": 1, "skill_bp": 0})
    assert check(bundle, Config.load(bundle), now=now)["ok"]
