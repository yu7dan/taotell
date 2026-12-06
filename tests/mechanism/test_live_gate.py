from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from taotell.mechanism.gate import PriceSourceError, PriceUnavailable, daily_close, fetch_daily_candles

pytestmark = pytest.mark.live

UTC = timezone.utc


def yesterday() -> str:
    return (datetime.now(UTC).date() - timedelta(days=1)).isoformat()


def test_tao_daily_close_matches_the_raw_gateio_row():
    candle = daily_close("TAO_USDT", yesterday())
    assert candle.window_closed is True
    assert candle.date == yesterday()
    assert candle.open_time.hour == candle.open_time.minute == 0
    assert candle.close == Decimal(candle.raw[2])
    assert candle.close > 0


def test_btc_daily_close_is_available():
    candle = daily_close("BTC_USDT", yesterday())
    assert candle.close > 1000
    assert candle.window_closed is True


def test_todays_candle_is_not_usable_as_a_close():
    today = datetime.now(UTC).date().isoformat()
    with pytest.raises(PriceUnavailable):
        daily_close("TAO_USDT", today)


def test_unknown_pair_is_an_error_not_an_empty_close():
    with pytest.raises(PriceSourceError):
        daily_close("NOT_A_PAIR", yesterday())


def test_candle_window_and_history():
    day = yesterday()
    candles = fetch_daily_candles("TAO_USDT", datetime.fromisoformat(day).date(), datetime.fromisoformat(day).date())
    assert len(candles) == 1
    assert all(c.open_time.date().isoformat() == day for c in candles)
