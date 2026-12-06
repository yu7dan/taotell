"""Fixtures built on the recorded, real snapshot in data/snapshots/.

No settlement value in these tests is invented: the snapshot file was captured
from finney and Gate.io by the collector, and negative cases are produced by
removing or corrupting *that* data, never by substituting a different number.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from taotell.mechanism.store import Store, read_json, unseal, write_sealed

REPO_ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_PATH = REPO_ROOT / "data" / "snapshots" / "2026-12-05.json"

OPEN_NOW = "2026-12-05T22:10:00Z"
CLOSE_NOW = "2026-12-05T22:41:00Z"
RESOLVE_NOW = "2026-12-05T22:49:00Z"
LATE_NOW = "2026-12-05T23:11:00Z"

HOTKEY_A = "5FHneW46xGXgs5mUiveU4sbTyGBzmstUspZC92UhjJM694ty"
HOTKEY_B = "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY"
HOTKEY_C = "5DAAnrj7VHTznn2AWBemMuyBwZWs6FNFjdyVXUeYum3PTXFy"
NONCE = "aabbccddeeff00112233"
REASON_A = "chain growth looks steady"


def chain_question(**overrides: Any) -> dict[str, Any]:
    raw = {
        "id": "netu64-registered-miners-250-20261205",
        "title": "Will netuid 64 still have at least 250 registered miners at 2026-12-05T22:48:00Z?",
        "category": "subnet-growth",
        "opens_at": "2026-12-05T21:00:00Z",
        "closes_at": "2026-12-05T22:40:00Z",
        "resolves_at": "2026-12-05T22:48:00Z",
        "resolution_source": "chain-snapshot",
        "resolution_rule": {
            "kind": "chain_field",
            "netuid": 64,
            "field": "registered_miners",
            "op": ">=",
            "threshold": 250,
        },
        "edge_cases": "equal counts as YES; unregistered subnet is VOID",
        "void_rule": "exclude",
        "status": "draft",
    }
    raw.update(overrides)
    return raw


def price_question(**overrides: Any) -> dict[str, Any]:
    raw = {
        "id": "tao-usdt-150-20261205",
        "title": "Will TAO_USDT close at or above 150.00 on the 2026-12-04 daily candle?",
        "category": "price",
        "opens_at": "2026-12-05T21:00:00Z",
        "closes_at": "2026-12-05T22:40:00Z",
        "resolves_at": "2026-12-05T22:48:00Z",
        "resolution_source": "gateio-candlestick",
        "resolution_rule": {
            "kind": "price_close",
            "exchange": "gateio",
            "pair": "TAO_USDT",
            "date": "2026-12-04",
            "op": ">=",
            "threshold": 150.0,
        },
        "edge_cases": "equal counts as YES; a still-open candle is VOID",
        "void_rule": "exclude",
        "status": "draft",
    }
    raw.update(overrides)
    return raw


def real_snapshot() -> tuple[dict[str, Any], str]:
    raw = read_json(SNAPSHOT_PATH)
    return unseal(raw), raw["sha256"]


def snapshot_copy(tmp_path: Path, mutate=None, name: str = "snapshot-copy.json") -> Path:
    payload, _ = real_snapshot()
    candidate = copy.deepcopy(payload)
    if mutate is not None:
        mutate(candidate)
    path = tmp_path / name
    write_sealed(path, candidate)
    return path


def new_store(tmp_path: Path) -> Store:
    return Store.open(tmp_path / "data")


def commit_forecast(
    store: Store,
    question,
    hotkey: str,
    probability: float,
    *,
    reason: str = REASON_A,
    nonce: str = NONCE,
    stake: float = 10.0,
    commit_now: str = OPEN_NOW,
):
    from taotell.mechanism.submission import commit

    return commit(
        store,
        question,
        hotkey,
        probability,
        reason,
        nonce,
        now=commit_now,
        commit_block=100,
        stake=stake,
    )


def reveal_forecast(
    store: Store,
    question,
    hotkey: str,
    probability: float,
    *,
    reason: str = REASON_A,
    nonce: str = NONCE,
    reveal_now: str = CLOSE_NOW,
):
    from taotell.mechanism.submission import reveal

    return reveal(store, question, hotkey, probability, reason, nonce, now=reveal_now)


def settled_question(store: Store, raw: dict[str, Any] | None = None, *, snapshot: Path | None = None):
    """Drive one question to a recorded, scored state using the real snapshot."""
    from taotell.mechanism import records
    from taotell.mechanism.question import create
    from taotell.mechanism.resolution import resolve

    raw = raw or chain_question()
    question = create(store, raw, now=OPEN_NOW)
    commit_forecast(store, question, HOTKEY_A, 0.30)
    commit_forecast(store, question, HOTKEY_B, 0.72, stake=5.0)
    reveal_forecast(store, question, HOTKEY_A, 0.30)
    reveal_forecast(store, question, HOTKEY_B, 0.72)
    resolution = resolve(
        store,
        question,
        snapshot or SNAPSHOT_PATH,
        now=RESOLVE_NOW,
    )
    scores = records.score_question(store, question.id, now=RESOLVE_NOW)
    record = records.record_question(store, question.id, now=RESOLVE_NOW)
    return question, resolution, scores, record


def json_roundtrip(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))
