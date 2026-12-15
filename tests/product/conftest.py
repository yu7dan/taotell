"""Fixtures for the read-only product surface.

Every fixture writes contract-v2 records (``docs/interfaces.md`` §1–§6, §10) to
a temporary directory. They live here, never in ``data/``: the board must only
ever show records the subnet actually produced.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]


def copy_official_questions(destination: Path) -> Path:
    """Copy only the git-tracked official questions into an isolated store.

    Tests that assert on the shipped 30-question registry must not read the
    developer's live ``data/`` directory: that directory also holds untracked
    runtime records/resolutions, so adding a settlement on this machine would
    silently change lifecycle counts. The question registry itself is tracked;
    copy just those files (no records/resolutions/snapshots) into ``destination``.
    """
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
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from taotell.api import Dataset

CHAIN_QUESTION: dict[str, Any] = {
    "id": "sn140-uids-300-20261220",
    "schema": 2,
    "title": "Will subnet 140 have at least 300 registered UIDs at 2026-12-20T00:00:00Z?",
    "category": "subnet-growth",
    "opens_at": "2026-12-14T00:00:00Z",
    "closes_at": "2026-12-19T12:00:00Z",
    "reveal_ends_at": "2026-12-19T18:00:00Z",
    "resolves_at": "2026-12-20T00:00:00Z",
    "resolution_source": {
        "kind": "chain",
        "chain_id": "mainnet",
        "pallet": "SubtensorModule",
        "item": "SubnetworkN",
        "netuid": 140,
    },
    "resolution_anchor": {
        "kind": "block_time",
        "chain_id": "mainnet",
        "at": "2026-12-20T00:00:00Z",
        "selection": "first_block_at_or_after",
    },
    "resolution_rule": {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 300},
    "void_conditions": [{"kind": "netuid_missing", "netuid": 140, "at": "anchor"}],
    "status": "resolved",
}

PRICE_QUESTION: dict[str, Any] = {
    "id": "taousdt-close-150-20261225",
    "schema": 2,
    "title": "Will TAO/USDT close at or above 150.00 on the 2026-12-24 daily candle?",
    "category": "price",
    "opens_at": "2026-12-18T00:00:00Z",
    "closes_at": "2026-12-24T12:00:00Z",
    "reveal_ends_at": "2026-12-24T18:00:00Z",
    "resolves_at": "2026-12-25T00:00:00Z",
    "resolution_source": {
        "kind": "exchange",
        "exchange": "gateio",
        "pair": "TAO_USDT",
        "interval": "1d",
        "candle_open": "2026-12-24T00:00:00Z",
        "field": "close",
        "must_be_closed": True,
    },
    "resolution_anchor": {
        "kind": "candle_close",
        "exchange": "gateio",
        "pair": "TAO_USDT",
        "candle_open": "2026-12-24T00:00:00Z",
        "must_be_closed": True,
    },
    "resolution_rule": {"kind": "threshold", "unit": "price_e8", "op": ">=", "threshold": 15_000_000_000},
    "void_conditions": [
        {
            "kind": "exchange_candle_missing",
            "exchange": "gateio",
            "pair": "TAO_USDT",
            "candle_open": "2026-12-24T00:00:00Z",
        }
    ],
    "status": "open",
}

# The instant the fixtures are observed at. Lifecycle states are derived from the
# clock, so every fixture dataset must be loaded with a fixed "now" or tests
# would change meaning with the wall clock. At this instant the chain question
# has a finalized resolution (resolved) and the price question is open.
OBSERVED_AT = "2026-12-19T13:00:00Z"

HOTKEY_A = "5CXVTXATcbUEkD7qaAc7E5JhBPHDVftd8uYsDm3HzeUcWdfN"
HOTKEY_B = "5GYZJnTTe9FikD9xnpARDhdJFGNeap3KaU5U4pjJvCTEjohn"
HOTKEY_C = "5Gmz73uKijcMgdzpnGcxrFDUgNdnCdndKsCC5vzHne6FYbps"
HOTKEY_D = "5E2mKtXDDNeWua3xSVdG1HBRLGJN4m9S3nZ7JQwCxTnLwYqR"


def load_build_site():
    """Load ``scripts/build_site.py`` as a module: it is a script, not a package."""
    spec = importlib.util.spec_from_file_location("build_site", REPO_ROOT / "scripts" / "build_site.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["build_site"] = module
    spec.loader.exec_module(module)
    return module


def _digest(payload: Any) -> str:
    text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def commit_record(
    question_id: str,
    hotkey: str,
    *,
    submission_id: str,
    version: int = 1,
    created_at: str,
    stake_rao: str = "12500000000",
) -> dict[str, Any]:
    body = {
        "type": "commit",
        "schema": 2,
        "question_id": question_id,
        "submission_id": submission_id,
        "version": version,
        "replaces_id": None,
        "miner_hotkey": hotkey,
        "commit": _digest({"submission_id": submission_id, "version": version}),
        "chain_id": "testnet",
        "tx_hash": None,
        "anchor": "validator_log",
        "created_at": created_at,
        "stake_rao": stake_rao,
    }
    return {**body, "id": _digest(body)}


def reveal_record(
    question_id: str,
    hotkey: str,
    *,
    submission_id: str,
    probability_bp: int,
    created_at: str,
) -> dict[str, Any]:
    body = {
        "type": "reveal",
        "schema": 2,
        "question_id": question_id,
        "submission_id": submission_id,
        "miner_hotkey": hotkey,
        "probability_bp": probability_bp,
        "reason": "baseline scan plus registration burn",
        "nonce": "a1b2c3d4e5f60718",
        "created_at": created_at,
    }
    return {**body, "id": _digest(body)}


def resolution_record(question_id: str, *, outcome: int, observed: str) -> dict[str, Any]:
    body = {
        "type": "resolution",
        "schema": 2,
        "question_id": question_id,
        "anchor": {
            "chain_id": "mainnet",
            "block_number": 9659014,
            "block_hash": "0x" + "ab" * 32,
        },
        "source_snapshot": {
            "path": f"data/snapshots/2026-12-19-{question_id}.json",
            "sha256": "sha256:" + "cd" * 32,
            "state_hash": "sha256:" + "ef" * 32,
        },
        "observed": {"raw": observed, "value": int(observed)},
        "outcome": outcome,
        "void": False,
        "status": "finalized",
        "proposed_at": "2026-12-20T00:05:00Z",
        "dispute_window_ends_at": "2026-12-21T00:05:00Z",
        "finalized_at": "2026-12-21T00:06:00Z",
        "supersedes": None,
        "attestations": [
            {
                "scheme": "sr25519",
                "validator_hotkey": HOTKEY_B,
                "signature_hex": "0x" + "11" * 64,
                "payload_sha256": "sha256:" + "22" * 32,
            }
        ],
    }
    return {**body, "id": _digest(body)}


def score_record(
    question_id: str,
    hotkey: str,
    *,
    probability_bp: int,
    outcome: int,
    stake_rao: str,
    computed_at: str = "2026-12-21T00:07:00Z",
    weight_bp: int = 3333,
    supersedes: str | None = None,
) -> dict[str, Any]:
    brier_bp = ((probability_bp - outcome * 10_000) ** 2 + 5_000) // 10_000
    body = {
        "type": "score",
        "schema": 2,
        "question_id": question_id,
        "miner_hotkey": hotkey,
        "probability_bp": probability_bp,
        "outcome": outcome,
        "brier_bp": brier_bp,
        "score_bp": 10_000 - brier_bp,
        "stake_rao": stake_rao,
        "weight_bp": weight_bp,
        "computed_at": computed_at,
        "resolution_id": _digest({"resolution": question_id}),
    }
    if supersedes is not None:
        # A rescored question appends the row again and names its predecessor.
        body["supersedes"] = supersedes
    return {**body, "id": _digest(body)}


def build_settled(root: Path) -> Path:
    """One settled chain question plus one open price question, all contract shapes."""
    write_json(root / "questions" / f"{CHAIN_QUESTION['id']}.json", CHAIN_QUESTION)
    write_json(root / "questions" / f"{PRICE_QUESTION['id']}.json", PRICE_QUESTION)

    chain_id = CHAIN_QUESTION["id"]
    commits = [
        commit_record(chain_id, HOTKEY_A, submission_id="sid-a", created_at="2026-12-15T00:00:00Z"),
        commit_record(chain_id, HOTKEY_B, submission_id="sid-b", created_at="2026-12-15T01:00:00Z"),
        commit_record(chain_id, HOTKEY_C, submission_id="sid-c", created_at="2026-12-15T02:00:00Z"),
        commit_record(
            chain_id, HOTKEY_D, submission_id="sid-d", created_at="2026-12-15T03:00:00Z",
            stake_rao="1000000000",
        ),
    ]
    reveals = [
        reveal_record(chain_id, HOTKEY_A, submission_id="sid-a", probability_bp=7200, created_at="2026-12-19T12:10:00Z"),
        reveal_record(chain_id, HOTKEY_B, submission_id="sid-b", probability_bp=5500, created_at="2026-12-19T12:20:00Z"),
        reveal_record(chain_id, HOTKEY_C, submission_id="sid-c", probability_bp=9000, created_at="2026-12-19T12:30:00Z"),
    ]
    for record in commits + reveals:
        write_json(root / "records" / chain_id / f"{record['id'].split(':', 1)[1]}.json", record)

    resolution = resolution_record(chain_id, outcome=1, observed="312")
    write_json(root / "resolutions" / chain_id / f"{resolution['id'].split(':', 1)[1]}.json", resolution)

    scores = [
        score_record(chain_id, HOTKEY_A, probability_bp=7200, outcome=1, stake_rao="12500000000"),
        score_record(chain_id, HOTKEY_B, probability_bp=5500, outcome=1, stake_rao="12500000000"),
        score_record(chain_id, HOTKEY_C, probability_bp=9000, outcome=1, stake_rao="12500000000"),
    ]
    for record in scores:
        write_json(root / "scores" / chain_id / f"{record['miner_hotkey']}.json", record)

    price_id = PRICE_QUESTION["id"]
    price_commits = [
        commit_record(price_id, HOTKEY_A, submission_id="sid-pa", created_at="2026-12-19T00:00:00Z"),
        commit_record(price_id, HOTKEY_B, submission_id="sid-pb", created_at="2026-12-19T01:00:00Z"),
    ]
    price_reveals = [
        reveal_record(price_id, HOTKEY_A, submission_id="sid-pa", probability_bp=3000, created_at="2026-12-24T12:10:00Z"),
        reveal_record(price_id, HOTKEY_B, submission_id="sid-pb", probability_bp=4000, created_at="2026-12-24T12:20:00Z"),
    ]
    for record in price_commits + price_reveals:
        write_json(root / "records" / price_id / f"{record['id'].split(':', 1)[1]}.json", record)
    return root


@pytest.fixture
def empty_data(tmp_path: Path) -> Path:
    root = tmp_path / "data"
    root.mkdir()
    return root


@pytest.fixture
def settled_data(tmp_path: Path) -> Path:
    return build_settled(tmp_path / "data")


@pytest.fixture
def empty_dataset(empty_data: Path) -> Dataset:
    return Dataset.load(empty_data, now=OBSERVED_AT)


@pytest.fixture
def settled_dataset(settled_data: Path) -> Dataset:
    return Dataset.load(settled_data, now=OBSERVED_AT)
