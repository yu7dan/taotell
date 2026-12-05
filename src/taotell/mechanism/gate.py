"""Gate.io spot daily candles: the only price settlement source.

A daily candle is usable only when Gate.io marks it closed (``window_closed``
is ``true``). An in-progress candle is treated as missing, never as a close:
resolving against a candle that can still move would let the result change
after scoring.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_FLOOR
from typing import Any

BASE_URL = "https://api.gateio.ws/api/v4"
EXCHANGE = "gateio"
_USER_AGENT = "taotell-mechanism/0.1 (+settlement)"
UTC = timezone.utc


class PriceSourceError(RuntimeError):
    pass


class PriceUnavailable(PriceSourceError):
    pass


@dataclass(frozen=True)
class Candle:
    pair: str
    open_time: datetime
    close: Decimal
    window_closed: bool
    raw: list[str]

    @property
    def date(self) -> str:
        return self.open_time.date().isoformat()


def parse_date(value: str | date | datetime) -> date:
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() != timedelta(0):
            raise ValueError("datetime must be UTC")
        return value.astimezone(UTC).date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(value)


def _http_json(url: str, timeout: float = 20.0) -> Any:
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": _USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:400]
        raise PriceSourceError(f"HTTP {exc.code} for {url}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise PriceSourceError(f"network error for {url}: {exc.reason}") from exc
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise PriceSourceError(f"non-JSON response from {url}: {body[:200]!r}") from exc


def fetch_daily_candles(pair: str, start: date, end: date, timeout: float = 20.0) -> list[Candle]:
    """Fetch closed-or-open daily candles for ``start``..``end`` inclusive."""
    if not pair or "_" not in pair or pair != pair.upper():
        raise ValueError(f"pair must look like TAO_USDT, got {pair!r}")
    from_ts = int(datetime.combine(start, time.min, tzinfo=UTC).timestamp())
    to_ts = int(datetime.combine(end + timedelta(days=1), time.min, tzinfo=UTC).timestamp()) - 1
    query = urllib.parse.urlencode(
        {"currency_pair": pair, "interval": "1d", "from": from_ts, "to": to_ts}
    )
    payload = _http_json(f"{BASE_URL}/spot/candlesticks?{query}", timeout=timeout)
    if isinstance(payload, dict):
        raise PriceSourceError(f"Gate.io error for {pair}: {payload}")
    if not isinstance(payload, list):
        raise PriceSourceError(f"unexpected Gate.io payload for {pair}: {payload!r}")

    candles: list[Candle] = []
    for row in payload:
        if not isinstance(row, list) or len(row) < 8:
            raise PriceSourceError(f"unexpected candle row for {pair}: {row!r}")
        open_ts, _quote_volume, close_raw, _high, _low, _open, _base_volume, closed_raw = row[:8]
        try:
            close = Decimal(str(close_raw))
        except InvalidOperation as exc:
            raise PriceSourceError(f"bad close for {pair}: {close_raw!r}") from exc
        if close <= 0:
            raise PriceSourceError(f"non-positive close for {pair}: {close_raw!r}")
        candles.append(
            Candle(
                pair=pair,
                open_time=datetime.fromtimestamp(int(open_ts), tz=UTC),
                close=close,
                window_closed=str(closed_raw).lower() == "true",
                raw=[str(v) for v in row],
            )
        )
    candles.sort(key=lambda c: c.open_time)
    if len({c.open_time for c in candles}) != len(candles):
        raise PriceSourceError(f"duplicate candles for {pair}")
    return candles


def daily_close(pair: str, on_date: str | date | datetime, timeout: float = 20.0) -> Candle:
    """The closed daily candle whose open time is ``on_date`` 00:00 UTC."""
    target = parse_date(on_date)
    candles = fetch_daily_candles(pair, target, target, timeout=timeout)
    for candle in candles:
        if candle.open_time == datetime.combine(target, time.min, tzinfo=UTC):
            if not candle.window_closed:
                raise PriceUnavailable(f"{pair} candle for {target} is still open")
            return candle
    raise PriceUnavailable(f"{pair} has no daily candle for {target}")


def candle_to_snapshot(candle: Candle) -> dict[str, Any]:
    return {
        "exchange": EXCHANGE,
        "pair": candle.pair,
        "date": candle.date,
        "open_time": int(candle.open_time.timestamp()),
        "open_time_utc": candle.open_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "close": float(candle.close),
        "close_raw": str(candle.close),
        "window_closed": candle.window_closed,
        "raw": candle.raw,
    }


PRICE_SCALE = 10**8


def price_e8(close: Decimal) -> int:
    """Fixed-point price with 8 decimals (v2 storage unit), round half up."""
    scaled = Decimal(close) * PRICE_SCALE
    return int((scaled + Decimal("0.5")).to_integral_value(rounding=ROUND_FLOOR))
