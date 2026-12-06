from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from taotell.mechanism.chain import NETWORKS, capture_block_state, half_up_share_bp
from taotell.mechanism.gate import daily_close, price_e8
from taotell.mechanism.store import read_json, unseal

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE_PATH = REPO_ROOT / "data" / "baselines" / "mainnet" / "9659014.json"
BLOCK_NUMBER = 9659014
NETUIDS = ("42", "130", "129", "34", "11", "18", "64", "22", "58")

RAW = read_json(BASELINE_PATH)
BASELINE = unseal(RAW)


def test_baseline_is_sealed_and_pinned_to_one_block():
    assert RAW["sha256"].startswith("sha256:")
    assert BASELINE["schema"] == 2 and BASELINE["kind"] == "baseline"
    assert BASELINE["chain_id"] == "mainnet"
    assert BASELINE["block_number"] == BLOCK_NUMBER
    assert BASELINE["block_hash"].startswith("0x") and len(BASELINE["block_hash"]) == 66
    assert BASELINE["finalized"] is True
    assert BASELINE["captured_at"].endswith("Z")
    assert BASELINE["endpoint"].startswith("wss://")
    assert BASELINE["generation"]["command"]


def test_baseline_covers_every_netuid_and_selector():
    assert set(BASELINE["netuids"]) == set(NETUIDS)
    for netuid, subnet in BASELINE["netuids"].items():
        assert subnet["netuid"] == int(netuid)
        assert subnet["exists"] is True
        assert subnet["errors"] == []
        assert subnet["registered_uids"] > 0
        assert subnet["max_uids"] >= subnet["registered_uids"]
        assert 0 <= subnet["validators"] <= subnet["registered_uids"]
        assert subnet["emission_sum_rao"] > 0
        assert subnet["emission_top1_rao"] > 0
        assert subnet["emission_top1_share_bp"] == half_up_share_bp(
            subnet["emission_top1_rao"], subnet["emission_sum_rao"]
        )
        assert 0 <= subnet["emission_top1_share_bp"] <= 10000
        assert subnet["uid_counts"] == {
            "permits": subnet["registered_uids"],
            "emission": subnet["registered_uids"],
            "incentive": subnet["registered_uids"],
        }


def test_prices_are_closed_daily_candles_with_an_explicit_open_time():
    assert set(BASELINE["prices"]) == {"TAO_USDT", "BTC_USDT"}
    for pair, entry in BASELINE["prices"].items():
        assert entry["exchange"] == "gateio" and entry["pair"] == pair
        assert entry["interval"] == "1d"
        assert entry["candle_open"] == "2026-12-04T00:00:00Z"
        assert entry["window_closed"] is True
        opened = datetime.fromisoformat(entry["candle_open"].replace("Z", "+00:00"))
        assert opened.tzinfo == timezone.utc
        assert opened.hour == opened.minute == opened.second == 0
        assert entry["close_raw"] == entry["raw"][2]
        assert entry["close_e8"] == price_e8(Decimal(entry["close_raw"]))
        assert entry["candle_open_unix"] == int(opened.timestamp())


@pytest.mark.live
def test_live_node_still_serves_the_pinned_block():
    try:
        state = capture_block_state(
            list(map(int, NETUIDS)),
            network="mainnet",
            endpoint=BASELINE["endpoint"],
            block_number=BLOCK_NUMBER,
        )
    except Exception as exc:  # non-archive nodes prune old state
        pytest.skip(f"pinned block is not served by this node: {exc}")
    assert state["block_hash"] == BASELINE["block_hash"]
    for netuid, recorded in BASELINE["netuids"].items():
        live = state["netuids"][netuid]
        for field in (
            "registered_uids",
            "max_uids",
            "validators",
            "emission_sum_rao",
            "emission_top1_rao",
            "emission_top1_share_bp",
        ):
            assert live[field] == recorded[field], f"{netuid}.{field}"


@pytest.mark.live
def test_live_gate_candle_matches_the_baseline():
    candle = daily_close("TAO_USDT", "2026-12-04")
    recorded = BASELINE["prices"]["TAO_USDT"]
    assert candle.window_closed is True
    assert candle.open_time.strftime("%Y-%m-%dT%H:%M:%SZ") == recorded["candle_open"]
    assert price_e8(candle.close) == recorded["close_e8"]
