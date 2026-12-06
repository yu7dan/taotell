"""Daily snapshot collector.

One file per UTC date, ``data/snapshots/<YYYY-MM-DD>.json``:

* chain fields for the requested netuids, pinned to one finalized block;
* the last closed Gate.io daily candle per requested pair;
* ``captured_at`` and a top-level ``sha256`` over the canonical payload.

Snapshots are immutable: the collector refuses to overwrite an existing date
file. A retake inside the 2-hour window uses ``--suffix -r1`` and the
resolution records which file it used.
"""

from __future__ import annotations

import argparse
import sys
from datetime import date as date_type
from datetime import datetime, timedelta, timezone
from typing import Any

from .canonical import format_utc, now_utc, parse_utc
from .chain import NETWORKS, capture_chain_fields
from .gate import PriceSourceError, daily_close, candle_to_snapshot
from .store import AlreadyExists, Store

UTC = timezone.utc


def build_snapshot(
    *,
    date: str,
    netuids: list[int],
    pairs: list[str],
    network: str = "mainnet",
    endpoint: str | None = None,
    candle_date: str | None = None,
    captured_at: str | None = None,
) -> dict[str, Any]:
    captured = captured_at or format_utc(now_utc())
    captured_dt = parse_utc(captured)
    if captured_dt.date().isoformat() != date:
        raise ValueError(f"snapshot date {date} must equal the UTC date of captured_at {captured}")
    if candle_date is None:
        candle_date = (captured_dt.date() - timedelta(days=1)).isoformat()
    # A candle cannot be used before its own close (00:00 UTC the next day).
    candle_close = datetime.combine(
        date_type.fromisoformat(candle_date) + timedelta(days=1), datetime.min.time(), tzinfo=UTC
    )
    if captured_dt < candle_close:
        raise ValueError(
            f"candle {candle_date} is not closed at captured_at {captured}; use an earlier candle_date"
        )

    chain = capture_chain_fields(netuids, network=network, endpoint=endpoint)
    prices: dict[str, Any] = {}
    for pair in pairs:
        prices[pair] = candle_to_snapshot(daily_close(pair, candle_date))
    payload = {
        "schema": 1,
        "date": date,
        "captured_at": captured,
        "network": network,
        "chain": chain,
        "subnets": chain["subnets"],
        "prices": prices,
    }
    return _integer_only(payload)


_FLOAT_DISPLAY_FIELDS = {"emission_total", "top1_of_earning", "close"}


def _integer_only(value: Any) -> Any:
    """Drop legacy float display fields; the exact integers stay in ``_rao``."""
    if isinstance(value, dict):
        return {
            key: _integer_only(item)
            for key, item in value.items()
            if key not in _FLOAT_DISPLAY_FIELDS
        }
    if isinstance(value, list):
        return [_integer_only(item) for item in value]
    return value


def collect_and_save(
    store: Store,
    *,
    date: str,
    netuids: list[int],
    pairs: list[str],
    network: str = "mainnet",
    endpoint: str | None = None,
    candle_date: str | None = None,
    suffix: str = "",
) -> tuple[dict[str, Any], str]:
    payload = build_snapshot(
        date=date,
        netuids=netuids,
        pairs=pairs,
        network=network,
        endpoint=endpoint,
        candle_date=candle_date,
    )
    try:
        sha = store.save_snapshot(payload, suffix=suffix)
    except AlreadyExists:
        raise
    return payload, sha


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="taotell-mechanism snapshot")
    parser.add_argument("--date", help="UTC capture date, default today")
    parser.add_argument("--network", default="mainnet", choices=sorted(NETWORKS))
    parser.add_argument("--endpoint", default=None)
    parser.add_argument("--netuids", default="", help="comma separated netuids")
    parser.add_argument("--pairs", default="", help="comma separated Gate.io pairs, e.g. TAO_USDT")
    parser.add_argument("--candle-date", default=None, help="UTC date of the daily candle, default capture date - 1")
    parser.add_argument("--suffix", default="", help="retake suffix such as -r1")
    parser.add_argument("--data", default="data")
    args = parser.parse_args(argv)

    captured = now_utc()
    date = args.date or captured.date().isoformat()
    netuids = [int(value) for value in args.netuids.split(",") if value.strip()]
    pairs = [value.strip() for value in args.pairs.split(",") if value.strip()]
    if not netuids:
        parser.error("--netuids is required")
    store = Store.open(args.data)
    try:
        payload, sha = collect_and_save(
            store,
            date=date,
            netuids=netuids,
            pairs=pairs,
            network=args.network,
            endpoint=args.endpoint,
            candle_date=args.candle_date,
            suffix=args.suffix,
        )
    except (AlreadyExists, ValueError, PriceSourceError) as exc:
        print(f"snapshot failed: {exc}", file=sys.stderr)
        return 2
    print(
        f"wrote {store.snapshot_path(date, args.suffix)} sha256={sha} "
        f"block={payload['chain']['block']} netuids={netuids} prices={pairs}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
