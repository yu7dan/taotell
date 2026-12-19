"""The attack lab is part of the test suite: a scoring change that lets any
attack exceed its bound fails here."""

from __future__ import annotations

from taotell.oracle.lab import SCENARIOS, render, run_lab


def test_every_attack_stays_within_its_bound():
    report = run_lab(seeds=(1, 2, 3))
    failed = [row.scenario.key for row in report["rows"] if not row.passed]
    assert not failed, render(report)
    assert report["passed"]


def test_lab_is_deterministic():
    first = run_lab(seeds=(4,), scenarios=SCENARIOS[:3])
    second = run_lab(seeds=(4,), scenarios=SCENARIOS[:3])
    assert [row.attacker_share for row in first["rows"]] == [
        row.attacker_share for row in second["rows"]
    ]
    assert first["honest_only"] == second["honest_only"]


def test_honest_population_is_paid_for_distinct_information():
    report = run_lab(seeds=(1, 2, 3), scenarios=())
    shares = report["honest_only"]["shares"]
    assert shares["5Honest_best_123"] > 0.3
    assert shares["5Honest_baseline_only"] == 0.0
