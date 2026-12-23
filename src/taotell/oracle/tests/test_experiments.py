"""Mechanism experiments: stickiness of incumbents and concentration of payouts."""

from __future__ import annotations

from types import SimpleNamespace

from taotell.oracle import experiments, lab
from taotell.oracle.contribution import BP, DEFAULT_PARAMS, compute_epoch


def test_stickiness_rich_newcomer_needs_tenure_and_reimplementation_rarely_wins():
    report = experiments.stickiness(seeds=(1, 2, 3), tenures=(1, 16, 40))
    rows = {(row["variant"], row["tenure"]): row for row in report["rows"]}
    early = rows[("better", 1)]
    late = rows[("better", 40)]
    assert early["eligible"] == 1.0  # the gate is over the whole window
    assert early["overtakes"] == 0.0  # but one batch cannot overtake
    assert late["overtakes"] == 1.0
    assert late["challenger_share_bp"] > early["challenger_share_bp"] * 10
    assert late["incumbent_share_bp"] < early["incumbent_share_bp"] / 10
    same = rows[("reimplementation", 40)]
    assert same["overtakes"] < 1.0
    assert same["challenger_median_bp"] < 500  # typical draw: ranks below and earns almost nothing
    assert report["first_majority_overtake"] == {"better": 16, "reimplementation": None}
    assert experiments.stickiness(seeds=(1, 2, 3), tenures=(1, 16, 40)) == report


def _run_world(seed: int, sheets: dict | None = None) -> SimpleNamespace:
    world = lab.make_world(seed, batches=40, per_batch=25)
    if sheets is None:
        sheets, _ = lab.honest_population(world)
    resolved_round: dict[str, int] = {}
    batch_index: dict[str, int] = {}
    for item in world.resolved:
        index = batch_index.setdefault(item.batch, len(batch_index))
        resolved_round[item.question_id] = index
    return SimpleNamespace(resolved=world.resolved, resolved_round=resolved_round, sheets=sheets)


def test_concentration_windows_end_at_the_scored_round():
    run = _run_world(1)
    report = experiments.concentration(run, window_rounds=40)
    # rounds 0..39; the first round whose trailing window holds 20 batches is 19
    assert report["first_round"] == 19
    assert report["last_round"] == 39
    assert report["epochs"] == 21
    assert report["paid_epochs"] >= 1
    assert report["paid_epochs"] + report["unpaid_epochs"] == report["epochs"]
    assert sum(report["top_miner_epochs"].values()) == report["paid_epochs"]
    assert 0 <= report["top_over_half"] <= report["paid_epochs"]
    assert 0 <= report["hhi"]["min"] <= report["hhi"]["max"] <= 1
    assert report["burn_bp"]["min"] >= 0
    assert report["burn_bp"]["max"] <= BP
    assert report["top_share_bp"]["max"] <= BP
    assert experiments.concentration(run, window_rounds=40) == report


def test_concentration_counts_epochs_that_pay_nobody():
    # every miner submits the bare reference: nothing to pay, everything burns
    world = lab.make_world(1, batches=40, per_batch=25)
    reference = world.sheet((0,), 0.0, "reference")
    run = _run_world(1, sheets={"5A": dict(reference), "5B": dict(reference)})
    report = experiments.concentration(run, window_rounds=40)
    assert report["epochs"] == 21
    assert report["paid_epochs"] == 0
    assert report["unpaid_epochs"] == 21


def test_epoch_shares_split_the_whole_emission():
    world = lab.make_world(2, batches=40, per_batch=25)
    sheets, seniority = lab.honest_population(world)
    result = compute_epoch(world.resolved, sheets, seniority, DEFAULT_PARAMS)
    shares = experiments._epoch_shares(result)
    assert sum(result.weights_bp.values()) + result.burn_bp == BP
    recipients = dict(result.weights_bp)
    if result.burn_bp:
        recipients["burn"] = result.burn_bp
    expected = sum(value * value for value in recipients.values()) / (BP * BP)
    assert abs(shares["hhi"] - expected) < 1e-12
    assert shares["top_share_bp"] == max(result.weights_bp.values(), default=0)
    assert shares["paid"] == len(result.weights_bp)


def test_render_names_both_experiments():
    report = {
        "dataset": "data.json.gz",
        **experiments.concentration(_run_world(1), window_rounds=40),
    }
    text = experiments.render_concentration(report)
    assert "Concentration" in text
    assert "paid at least one miner" in text
    tiny = {
        "seeds": [1, 2, 3],
        "batches": 40,
        "per_batch": 25,
        "tenures": [1],
        "rows": experiments.stickiness(seeds=(1,), tenures=(1,))["rows"],
        "first_majority_overtake": {"better": None, "reimplementation": None},
    }
    assert "Stickiness" in experiments.render_stickiness(tiny)
