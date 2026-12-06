"""Shared helpers for the G1 scripts: wallets, JSON output, question files.

Every script prints a single JSON object so evidence can be pasted verbatim
into ``docs/evidence/g1.md``.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import bittensor as bt
from bittensor.keyfiles import Keypair

from taotell.subnet.canonical import format_utc


def add_identity_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--network", default="test", help="test, finney or a ws:// endpoint")
    parser.add_argument("--wallet-name", default="taotell", help="wallet directory name")
    parser.add_argument("--hotkey", default=None, help="hotkey name inside the wallet")
    parser.add_argument(
        "--wallet-path",
        default=None,
        help="wallet root (default ~/.bittensor/wallets)",
    )
    parser.add_argument(
        "--key-uri",
        default=None,
        help="dev keypair URI such as //Alice; local chains only, never a funded account",
    )


def load_signer(args: argparse.Namespace) -> Any:
    """A Wallet for real networks, or a dev keypair when ``--key-uri`` is given."""
    if args.key_uri:
        return Keypair.create_from_uri(args.key_uri)
    hotkey = args.hotkey or "default"
    if args.wallet_path:
        return bt.Wallet(name=args.wallet_name, hotkey=hotkey, path=args.wallet_path)
    return bt.Wallet(name=args.wallet_name, hotkey=hotkey)


def address_of(signer: Any) -> str:
    """Hotkey address without unlocking a private key when possible."""
    try:
        return signer.hotkeypub.ss58_address
    except Exception:  # noqa: BLE001 - a public-key file may simply be absent
        hotkey = getattr(signer, "hotkey", None)
        return hotkey.ss58_address if hotkey is not None else signer.ss58_address


def emit(payload: dict[str, Any], out: str | None) -> None:
    text = json.dumps(payload, indent=2, sort_keys=True)
    print(text)
    if out:
        path = Path(out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n", encoding="utf-8")


def now_utc() -> datetime:
    return datetime.now(UTC)


def build_threshold_question(
    *,
    chain_id: str,
    netuid: int,
    threshold: int,
    window_seconds: int,
    item: str = "SubnetworkN",
) -> dict[str, Any]:
    """A chain-read question: registered UIDs of ``netuid`` at the anchor block.

    Windows are compressed so the whole G1 lifecycle runs in minutes; the
    resolution still reads the chain at the pinned anchor block.
    """
    start = now_utc().replace(microsecond=0)
    closes = start + timedelta(seconds=window_seconds)
    reveal_ends = closes + timedelta(seconds=window_seconds)
    resolves = reveal_ends + timedelta(seconds=window_seconds)
    return {
        "id": f"g1-netuid{netuid}-uids-{resolves.strftime('%Y%m%dT%H%M%SZ')}",
        "schema": 2,
        "title": f"Will netuid {netuid} have at least {threshold} registered UIDs at {format_utc(resolves)}?",
        "chain_id": chain_id,
        "category": "subnet-growth",
        "opens_at": format_utc(start),
        "closes_at": format_utc(closes),
        "reveal_ends_at": format_utc(reveal_ends),
        "resolves_at": format_utc(resolves),
        "resolution_source": {
            "kind": "chain",
            "chain_id": chain_id,
            "pallet": "SubtensorModule",
            "item": item,
            "netuid": netuid,
        },
        "resolution_anchor": {
            "kind": "block_time",
            "chain_id": chain_id,
            "at": format_utc(resolves),
            "selection": "first_block_at_or_after",
        },
        "resolution_rule": {
            "kind": "threshold",
            "unit": "uids",
            "op": ">=",
            "threshold": threshold,
        },
        "void_conditions": [{"kind": "netuid_missing", "netuid": netuid, "at": "anchor"}],
        "status": "open",
    }


def load_question(path: str | None, *, chain_id: str, netuid: int, threshold: int, window_seconds: int) -> dict[str, Any]:
    if path:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    return build_threshold_question(
        chain_id=chain_id,
        netuid=netuid,
        threshold=threshold,
        window_seconds=window_seconds,
    )
