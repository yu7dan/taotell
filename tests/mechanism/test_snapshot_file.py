from __future__ import annotations

from datetime import datetime, timezone

import pytest

from taotell.mechanism.canonical import parse_utc, sha256_json
from taotell.mechanism.snapshot import build_snapshot
from taotell.mechanism.store import read_json, unseal

from helpers import SNAPSHOT_PATH

FIELDS = ("registered_miners", "validators", "emission_total", "top1_of_earning")


@pytest.fixture(scope="module")
def snapshot():
    raw = read_json(SNAPSHOT_PATH)
    return unseal(raw), raw["sha256"]


def test_recorded_snapshot_is_sealed_and_utc(snapshot):
    payload, sha = snapshot
    payload_without_seal = {key: value for key, value in read_json(SNAPSHOT_PATH).items() if key != "sha256"}
    assert sha == sha256_json(payload_without_seal)
    assert payload["date"] == "2026-12-05"
    captured = parse_utc(payload["captured_at"])
    assert captured.date().isoformat() == payload["date"]
    assert payload["chain"]["finalized"] is True
    assert payload["chain"]["block"] > 0
    assert payload["chain"]["block_hash"].startswith("0x")
    assert payload["network"] == "mainnet"


def test_every_question_netuid_has_the_four_settlement_fields(snapshot):
    payload, _ = snapshot
    assert set(payload["subnets"]) == {"42", "130", "129", "34", "11", "18", "64", "22"}
    for netuid, subnet in payload["subnets"].items():
        assert subnet["netuid"] == int(netuid)
        assert subnet["exists"] is True
        for field in FIELDS:
            assert subnet[field] is not None, f"{netuid}.{field} is missing"
        assert 0 <= subnet["validators"] <= subnet["registered_miners"]
        assert subnet["registered_miners"] > 0
        assert 0 < subnet["top1_of_earning"] <= 1
        assert 0 < subnet["emission_total"] < 1_000_000
        # exact rao values let a reviewer recompute the two derived fields
        assert subnet["emission_total"] == round(subnet["emission_total_rao"] / 1e9, 9)
        assert subnet["top1_of_earning"] == round(
            subnet["top1_emission_rao"] / subnet["emission_total_rao"], 6
        )
        assert subnet["error"] is None


def test_known_mainnet_values_are_plausible(snapshot):
    payload, _ = snapshot
    assert payload["subnets"]["42"]["registered_miners"] >= 400
    assert payload["subnets"]["64"]["validators"] == 20  # ValidatorPermit count on finney
    assert payload["subnets"]["22"]["emission_total"] == pytest.approx(295.2, abs=1.0)


def test_prices_are_closed_gateio_daily_candles(snapshot):
    payload, _ = snapshot
    assert set(payload["prices"]) == {"TAO_USDT", "BTC_USDT"}
    for pair, entry in payload["prices"].items():
        assert entry["exchange"] == "gateio"
        assert entry["pair"] == pair
        assert entry["date"] == "2026-12-04"
        assert entry["window_closed"] is True
        assert entry["close"] > 0
        assert entry["close"] == float(entry["close_raw"])
        opened = datetime.fromtimestamp(entry["open_time"], tz=timezone.utc)
        assert opened.date().isoformat() == entry["date"]
        assert opened.hour == opened.minute == opened.second == 0
        # Gate.io row layout: [time, quote_volume, close, high, low, open, ...]
        assert entry["close_raw"] == entry["raw"][2]


def test_snapshot_date_must_match_capture_date():
    with pytest.raises(ValueError):
        build_snapshot(
            date="2026-12-06",
            netuids=[64],
            pairs=[],
            captured_at="2026-12-05T22:00:00Z",
        )


def test_candle_cannot_be_used_before_it_closes():
    with pytest.raises(ValueError):
        build_snapshot(
            date="2026-12-05",
            netuids=[64],
            pairs=["TAO_USDT"],
            candle_date="2026-12-05",  # closes at 2026-12-06T00:00Z
            captured_at="2026-12-05T22:00:00Z",
        )


def test_candle_snapshot_carries_an_rfc3339_open_time():
    from datetime import datetime, timezone
    from decimal import Decimal

    from taotell.mechanism.gate import Candle, candle_to_snapshot

    candle = Candle(
        pair="TAO_USDT",
        open_time=datetime(2026, 12, 4, tzinfo=timezone.utc),
        close=Decimal("143.4"),
        window_closed=True,
        raw=["1796342400", "1", "143.4", "1", "1", "1", "1", "true"],
    )
    entry = candle_to_snapshot(candle)
    assert entry["open_time"] == 1796342400
    assert entry["open_time_utc"] == "2026-12-04T00:00:00Z"
    assert entry["date"] == "2026-12-04"
