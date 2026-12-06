from __future__ import annotations

from taotell.mechanism.aggregate import consensus


def _rows(probabilities, stakes):
    return [
        {"miner_hotkey": f"m{index}", "probability_bp": probability, "stake_rao": stake}
        for index, (probability, stake) in enumerate(zip(probabilities, stakes, strict=True))
    ]


def test_empty_consensus():
    view = consensus("q-20261205", [])
    assert view["n"] == 0
    assert view["median_bp"] is None
    assert view["stake_mode"] == "unweighted"
    assert view["total_stake_rao"] == 0
    assert view["cap_tao"] is None


def test_three_miners_one_whale_does_not_drag_the_median():
    rows = _rows([1000, 1000, 9000], [1, 1, 10_000 * 10**9])
    view = consensus("q-20261205", rows)
    assert view["n"] == 3
    assert view["median_bp"] == 1000
    assert view["stake_mode"] == "unweighted"
    assert view["total_stake_rao"] == 0


def test_fewer_than_five_miners_ignores_stake_even_when_positive():
    flat = _rows([1000, 3000, 9000, 5000], [1, 1, 1, 1])
    skewed = _rows([1000, 3000, 9000, 5000], [1, 1, 1, 10**15])
    assert consensus("q", flat) == consensus("q", skewed)
    assert consensus("q", skewed)["stake_mode"] == "unweighted"


def test_five_miners_are_weighted_with_a_median_stake_cap():
    rows = _rows(
        [1000, 1000, 1000, 1000, 9000],
        [1 * 10**9, 1 * 10**9, 1 * 10**9, 1 * 10**9, 10_000 * 10**9],
    )
    view = consensus("q-20261205", rows)
    assert view["stake_mode"] == "stake"
    assert view["cap_tao"] == "3"
    assert view["median_bp"] == 1000
    assert view["mean_bp"] < 5000
    assert view["total_stake_rao"] == 7 * 10**9
    assert view["p25_bp"] == 1000
    assert view["p75_bp"] == 9000


def test_five_miners_with_one_nonzero_stake_stay_unweighted():
    rows = _rows(
        [9000, 1000, 1000, 1000, 1000],
        [10_000 * 10**9, 0, 0, 0, 0],
    )
    view = consensus("q-20261205", rows)
    assert view["n"] == 5
    assert view["stake_mode"] == "unweighted"
    assert view["median_bp"] == 1000
    assert view["cap_tao"] is None
    assert view["total_stake_rao"] == 0


def test_dust_stakes_below_one_tao_do_not_unlock_weighted_mode():
    rows = _rows(
        [9000, 1000, 1000, 1000, 1000],
        [10_000 * 10**9, 1, 1, 1, 1],
    )
    view = consensus("q-20261205", rows)
    assert view["stake_mode"] == "unweighted"
    assert view["median_bp"] == 1000
    assert view["cap_tao"] is None
    assert view["total_stake_rao"] == 0


def test_five_one_tao_stakes_are_meaningful_and_weighted():
    rows = _rows(
        [1000, 3000, 5000, 7000, 9000],
        [10**9, 10**9, 10**9, 10**9, 10**9],
    )
    view = consensus("q-20261205", rows)
    assert view["stake_mode"] == "stake"
    assert view["total_stake_rao"] == 5 * 10**9
    assert view["median_bp"] == 5000


def test_ineligible_rows_are_excluded_from_consensus():
    rows = _rows([1000, 3000, 9000], [1, 1, 1])
    rows[2]["eligible"] = False
    rows[2]["eligibility"] = {"cooldown": True}
    view = consensus("q", rows)
    assert view["n"] == 2
    assert view["median_bp"] == 2000
