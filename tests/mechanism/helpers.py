"""Shared fixtures for the v2 mechanism tests.

Every settlement value comes from the recorded real snapshot in
``data/snapshots/2026-12-05.json`` (captured from finney at block 9658889).
Negative cases mutate *that* data, never invent a different number.
"""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path
from typing import Any

from bittensor.keyfiles import Keypair

from taotell.mechanism import records
from taotell.mechanism.resolution import finalize, resolve
from taotell.mechanism.store import Store, read_json, unseal, write_sealed
from taotell.mechanism.submission import commit, new_submission_id, reveal

REPO_ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT_PATH = REPO_ROOT / "data" / "snapshots" / "2026-12-05.json"


def copy_tracked_questions(destination: Path) -> Path:
    """Copy the git-tracked question registry into a temp store without live records."""
    source = REPO_ROOT / "data" / "questions"
    target = destination / "questions"
    target.mkdir(parents=True, exist_ok=True)
    tracked = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "-z", "data/questions"],
        capture_output=True,
        check=False,
    )
    names = [
        item.decode("utf-8") for item in tracked.stdout.split(b"\0") if item
    ] if tracked.returncode == 0 else []
    paths = [REPO_ROOT / name for name in names if (REPO_ROOT / name).is_file()]
    if not paths:
        paths = sorted(source.glob("*.json"))
    for path in paths:
        shutil.copy2(path, target / path.name)
    return destination

OPEN_NOW = "2026-12-05T22:10:00Z"
CLOSE_NOW = "2026-12-05T22:41:00Z"
RESOLVE_NOW = "2026-12-05T22:49:00Z"
FINALIZE_NOW = "2026-12-05T23:50:00Z"
DISPUTE_WINDOW = timedelta(hours=1)

MINER_A = Keypair.create_from_uri("//Alice")
MINER_B = Keypair.create_from_uri("//Bob")
OPERATOR = Keypair.create_from_uri("//Dave")
HOTKEY_A = MINER_A.ss58_address
HOTKEY_B = MINER_B.ss58_address
NONCE = "a" * 64
REASON_A = "chain growth looks steady | with a separator"


def chain_question(**overrides: Any) -> dict[str, Any]:
    raw = {
        "id": "sn64-uids-250-20261205",
        "schema": 2,
        "title": "Will netuid 64 still have at least 250 registered UIDs at 2026-12-05T22:48:00Z?",
        "category": "subnet-growth",
        "opens_at": "2026-12-05T21:00:00Z",
        "closes_at": "2026-12-05T22:40:00Z",
        "reveal_ends_at": "2026-12-05T22:44:00Z",
        "resolves_at": "2026-12-05T22:48:00Z",
        "resolution_source": {
            "kind": "chain",
            "chain_id": "mainnet",
            "pallet": "SubtensorModule",
            "item": "SubnetworkN",
            "netuid": 64,
        },
        "resolution_anchor": {
            "kind": "block_time",
            "chain_id": "mainnet",
            "at": "2026-12-05T22:48:00Z",
            "selection": "first_block_at_or_after",
        },
        "resolution_rule": {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 250},
        "void_conditions": [
            {"kind": "netuid_missing", "netuid": 64, "at": "anchor"},
            {"kind": "storage_item_missing", "item": "SubnetworkN", "netuid": 64, "at": "anchor"},
        ],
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
    question: dict[str, Any],
    keypair=MINER_A,
    probability_bp: int = 3000,
    *,
    reason: str = REASON_A,
    nonce: str = NONCE,
    commit_now: str = OPEN_NOW,
    submission_id: str | None = None,
):
    return commit(
        store,
        question,
        keypair,
        probability_bp,
        reason,
        nonce,
        now=commit_now,
        submission_id=submission_id,
    )


def reveal_forecast(
    store: Store,
    question: dict[str, Any],
    commit_record: dict[str, Any],
    keypair=MINER_A,
    probability_bp: int = 3000,
    *,
    reason: str = REASON_A,
    nonce: str = NONCE,
    reveal_now: str = CLOSE_NOW,
):
    return reveal(
        store,
        question,
        keypair,
        commit_record["submission_id"],
        probability_bp,
        reason,
        nonce,
        now=reveal_now,
    )


def settled_question(
    store: Store,
    raw: dict[str, Any] | None = None,
    *,
    snapshot: Path | None = None,
    stakes: dict[str, int] | None = None,
):
    raw = raw or chain_question()
    store.save_question(raw)
    question = raw
    commit_a = commit_forecast(store, question, MINER_A, 3000)
    commit_b = commit_forecast(store, question, MINER_B, 7200)
    reveal_forecast(store, question, commit_a, MINER_A, 3000)
    reveal_forecast(store, question, commit_b, MINER_B, 7200)
    resolve(
        store,
        question,
        snapshot or SNAPSHOT_PATH,
        OPERATOR,
        now=RESOLVE_NOW,
        dispute_window=DISPUTE_WINDOW,
    )
    finalized = finalize(store, question["id"], OPERATOR, now=FINALIZE_NOW)
    scores = records.score_question(
        store,
        question["id"],
        OPERATOR,
        now=FINALIZE_NOW,
        stakes_rao=stakes or {HOTKEY_A: 10 * 10**9, HOTKEY_B: 5 * 10**9},
    )
    record = records.record_question(store, question["id"], now=FINALIZE_NOW)
    return question, finalized, scores, record


def make_submission_id() -> str:
    return new_submission_id()


def json_roundtrip(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))
