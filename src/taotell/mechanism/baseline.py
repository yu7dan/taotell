"""Pinned-block baselines for v2 questions.

A baseline is the real chain state at one block plus one closed Gate.io daily
candle per price question. Everything is fixed point (uids / rao / bp /
price_e8); no floats are stored, so the artifact can be hashed and compared
exactly.

Path: ``data/baselines/<chain_id>/<block_number>.json``. Baselines are
immutable; a later block is a new file.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from .canonical import format_utc, now_utc, parse_utc
from .chain import NETWORKS, capture_block_state
from .gate import daily_close, price_e8
from .store import Store, write_sealed

UTC = timezone.utc


class BaselineError(RuntimeError):
    pass


def baseline_path(chain_id: str, block_number: int):
    if chain_id not in NETWORKS:
        raise BaselineError(f"unknown chain_id {chain_id!r}")
    if block_number <= 0:
        raise BaselineError("block_number must be positive")
    return f"baselines/{chain_id}/{block_number}.json"


def price_state(pair: str, candle_date: str) -> dict[str, Any]:
    candle = daily_close(pair, candle_date)
    return {
        "exchange": "gateio",
        "pair": pair,
        "interval": "1d",
        "candle_open": candle.open_time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "candle_open_unix": int(candle.open_time.timestamp()),
        "close_e8": price_e8(candle.close),
        "close_raw": str(candle.close),
        "window_closed": candle.window_closed,
        "raw": candle.raw,
    }


def build_baseline(
    *,
    netuids: list[int],
    pairs: list[str] | None = None,
    chain_id: str = "mainnet",
    endpoint: str | None = None,
    block_number: int | None = None,
    candle_date: str | None = None,
    captured_at: str | None = None,
    command: str | None = None,
) -> dict[str, Any]:
    if not netuids:
        raise BaselineError("at least one netuid is required")
    captured = captured_at or format_utc(now_utc())
    captured_dt = parse_utc(captured)
    if candle_date is None:
        candle_date = (captured_dt.date() - timedelta(days=1)).isoformat()
    candle_open = datetime.combine(
        date.fromisoformat(candle_date) + timedelta(days=1), datetime.min.time(), tzinfo=UTC
    )
    if captured_dt < candle_open:
        raise BaselineError(f"candle {candle_date} is still open at captured_at {captured}")

    state = capture_block_state(
        netuids, network=chain_id, endpoint=endpoint, block_number=block_number
    )
    prices = {pair: price_state(pair, candle_date) for pair in (pairs or [])}
    return {
        "schema": 2,
        "kind": "baseline",
        "chain_id": chain_id,
        "endpoint": state["endpoint"],
        "chain": state["chain"],
        "block_number": state["block_number"],
        "block_hash": state["block_hash"],
        "finalized": state["finalized"],
        "captured_at": captured,
        "netuids": state["netuids"],
        "prices": prices,
        "generation": {
            "command": command
            or (
                "PYTHONPATH=src python -m taotell.mechanism.cli baseline "
                f"--network {chain_id} --netuids {','.join(str(n) for n in netuids)}"
                + (f" --pairs {','.join(pairs)}" if pairs else "")
                + f" --candle-date {candle_date}"
                + (f" --block {state['block_number']}" if block_number is not None else "")
            ),
            "network": chain_id,
            "candle_date": candle_date,
        },
    }


def save_baseline(store: Store, payload: dict[str, Any]) -> tuple[str, str]:
    path = store.root / baseline_path(payload["chain_id"], payload["block_number"])
    path.parent.mkdir(parents=True, exist_ok=True)
    sha = write_sealed(path, dict(payload))
    return str(path), sha


def load_baseline(store: Store, chain_id: str, block_number: int) -> tuple[dict[str, Any], str]:
    from .store import read_json, unseal

    path = store.root / baseline_path(chain_id, block_number)
    if not path.exists():
        raise BaselineError(f"no baseline at {path}")
    sealed = read_json(path)
    return unseal(sealed), sealed["sha256"]
