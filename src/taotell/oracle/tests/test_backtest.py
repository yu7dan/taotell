"""Backtest on recorded mainnet sections: the live code path end to end."""

from __future__ import annotations

from itertools import pairwise
from pathlib import Path

import pytest

pytest.importorskip("numpy")

from taotell.oracle import backtest, factory
from taotell.oracle.strategies import make

DATASET = Path(__file__).resolve().parents[4] / backtest.DATASET


@pytest.fixture(scope="module")
def summary():
    sections = backtest.load_sections(DATASET)
    run = backtest.replay(sections, [make(name) for name in ("trend", "ema", "flow", "momentum")])
    return backtest.summarize(run)


def test_dataset_is_consecutive_six_hour_sections():
    sections = backtest.load_sections(DATASET)
    assert len(sections) >= 100
    assert {b["block"] - a["block"] for a, b in pairwise(sections)} == {1800}


def test_rounds_fit_one_sheet_and_cover_every_family(summary):
    assert summary["resolved"] > 30000
    assert set(summary["families"]) == {
        factory.family_key(metric, horizon) for metric, horizon in factory.DEFAULT_FACTORY.families
    }


def test_reference_miners_beat_the_reference_where_the_data_says_they_can(summary):
    moving = summary["families"]["moving_price:86400"]
    assert moving["miners"]["ema"]["brier"] < 0.85 * moving["reference_brier"]
    emission = summary["families"]["tao_in_emission:21600"]
    assert emission["miners"]["flow"]["brier"] < emission["reference_brier"]


def test_the_spot_price_is_the_hard_family(summary):
    spot = summary["families"]["pool_price:86400"]
    best = min(m["brier"] for m in spot["miners"].values() if m["answered"])
    assert best > 0.97 * spot["reference_brier"]


def test_scoring_pays_for_distinct_information(summary):
    epoch = summary["epoch"]
    assert epoch.skill_bp > 500
    assert {"trend", "ema", "flow", "momentum"} <= set(epoch.eligible)
    # trend ranks first; ema and flow are paid for what it does not know;
    # momentum is a weaker trend, eligible on its own and left with nothing.
    assert epoch.ranking[0] == "trend"
    assert epoch.weights_bp["trend"] > epoch.weights_bp["flow"] > epoch.weights_bp["ema"] > 0
    assert epoch.weights_bp.get("momentum", 0) == 0
    assert sum(epoch.weights_bp.values()) + epoch.burn_bp == 10000


def test_specialists_abstain_outside_their_families(summary):
    spot = summary["families"]["pool_price:86400"]["miners"]
    assert spot["ema"]["answered"] == 0 and spot["flow"]["answered"] == 0


def test_a_replay_bundle_recomputes_from_its_own_files(tmp_path):
    """Epochs are written in the order the live validator handles events, so
    `taotell oracle recompute` rebuilds every derived file of a replay."""
    from taotell.oracle.cli import recompute
    from taotell.oracle.store import Bundle, Config
    from taotell.oracle.strategies import make

    sections = backtest.load_sections(DATASET)[:36]
    report = backtest.write_replay_bundle(sections, tmp_path, [make("trend"), make("momentum")])
    assert report["rounds"] >= 6 and report["epochs"] >= 5
    bundle = Bundle(Path(report["bundle"]))
    outcome = recompute(bundle, Config.load(bundle))
    assert outcome["mismatches"] == []
    assert outcome["checked"]["epoch"] == report["epochs"]
    assert outcome["sheets_taken_as_recorded"] == report["rounds"]
