from __future__ import annotations

from taotell.mechanism.aggregate import consensus


def test_consensus_is_a_stake_weighted_median():
    rows = [
        {"miner_hotkey": "A", "probability_bp": 1000, "stake_rao": 1},
        {"miner_hotkey": "B", "probability_bp": 9000, "stake_rao": 1},
        {"miner_hotkey": "C", "probability_bp": 9000, "stake_rao": 8},
    ]
    view = consensus("q-20261205", rows)
    assert view["median_bp"] == 9000
    assert view["n"] == 3


def test_consensus_caps_a_whale_stake():
    rows = [
        {"miner_hotkey": "A", "probability_bp": 1000, "stake_rao": 1},
        {"miner_hotkey": "B", "probability_bp": 1000, "stake_rao": 1},
        {"miner_hotkey": "C", "probability_bp": 9000, "stake_rao": 10_000 * 10**9},
    ]
    view = consensus("q-20261205", rows, stake_cap_tao=2)
    assert view["total_stake_rao"] == 2 * 10**9 + 2


def test_empty_consensus():
    assert consensus("q-20261205", [])["median_bp"] is None
