"""Round schedule arithmetic."""

from __future__ import annotations

import pytest

from taotell.oracle.rounds import (
    DRAND_GENESIS,
    Schedule,
    drand_round_at,
    drand_round_time,
    iso,
    parse_iso,
)

GENESIS = parse_iso("2026-12-22T00:00:00Z")


def test_drand_round_arithmetic():
    assert drand_round_at(DRAND_GENESIS - 5) == 1
    assert drand_round_at(DRAND_GENESIS) == 1
    assert drand_round_at(DRAND_GENESIS + 1) == 2
    assert drand_round_at(DRAND_GENESIS + 3) == 2
    assert drand_round_at(DRAND_GENESIS + 4) == 3
    for moment in (GENESIS, GENESIS + 1, GENESIS + 2, GENESIS + 3):
        published = drand_round_time(drand_round_at(moment))
        assert moment <= published < moment + 3


def test_drand_round_matches_the_sdk():
    timelock = pytest.importorskip("bittensor.timelock")
    for moment in (GENESIS, GENESIS + 1, GENESIS + 3661, GENESIS + 86399):
        assert drand_round_at(moment) == timelock.round_at(float(moment))


def test_schedule_times():
    schedule = Schedule(genesis=GENESIS)
    assert iso(schedule.opens_at(0)) == "2026-12-22T00:00:00Z"
    assert iso(schedule.closes_at(0)) == "2026-12-22T01:00:00Z"
    assert iso(schedule.opens_at(5)) == "2026-12-23T06:00:00Z"
    assert schedule.closes_at(0) + 60 <= schedule.reveals_at(0) < schedule.closes_at(0) + 63
    assert schedule.batch_id(0, 6 * 3600) == "2026-12-22T07:00:00Z"
    assert schedule.batch_id(0, 24 * 3600) == "2026-12-23T01:00:00Z"
    with pytest.raises(ValueError):
        schedule.resolves_at(0, 123)
    with pytest.raises(ValueError):
        schedule.opens_at(-1)


def test_round_lookup_and_phase():
    schedule = Schedule(genesis=GENESIS)
    assert schedule.round_open_at(GENESIS - 1) is None
    assert schedule.round_open_at(GENESIS) == 0
    assert schedule.round_open_at(GENESIS + 3599) == 0
    assert schedule.round_open_at(GENESIS + 3600) is None
    assert schedule.round_open_at(GENESIS + 6 * 3600) == 1
    assert schedule.latest_opened(GENESIS + 5 * 3600) == 0
    assert schedule.latest_opened(GENESIS - 1) is None
    assert schedule.phase(1, GENESIS) == "scheduled"
    assert schedule.phase(0, GENESIS + 10) == "open"
    assert schedule.phase(0, GENESIS + 3600) == "sealed"
    assert schedule.phase(0, GENESIS + 3700) == "revealed"
    assert schedule.phase(0, GENESIS + 3600 + 24 * 3600) == "resolved"


def test_schedule_rejects_inconsistent_parameters():
    with pytest.raises(ValueError):
        Schedule(genesis=GENESIS, commit_window=7 * 3600)
    with pytest.raises(ValueError):
        Schedule(genesis=GENESIS, reveal_delay=5)
    with pytest.raises(ValueError):
        Schedule(genesis=GENESIS, horizons=())
    with pytest.raises(ValueError):
        Schedule(genesis=GENESIS, horizons=(3600, 3600))
