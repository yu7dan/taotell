#!/usr/bin/env python3
"""G1 step 7: create bootstrap miner wallets with independent coldkeys.

    uv run python scripts/g1/07-bootstrap-miners.py --network test --netuid 674 \
        --names miner2,miner3 --funder-wallet taotell --confirm

Each bootstrap miner gets its own coldkey and hotkey (legacy reason: the old 2000 bp per-coldkey
weight cap does not merge them), funded from the funder wallet with the current
UID burn cost plus 2% for fees, then registered on the subnet. Mnemonics are
never printed and never written to the repository: only SS58 addresses and tx
ids appear in the output.
"""

from __future__ import annotations

import argparse
import asyncio
from decimal import Decimal
from typing import Any

import bittensor as bt
from _common import add_identity_args, emit, now_utc

from taotell.subnet.canonical import format_utc
from taotell.subnet.chain import SubnetChain, hotkey_of

DEFAULT_TOP_UP_MULTIPLIER = Decimal("1.2")  # burn + shielded fees + slack


async def run(args: argparse.Namespace) -> dict[str, Any]:
    names = [name.strip() for name in args.names.split(",") if name.strip()]
    if not names:
        raise SystemExit("--names needs at least one wallet name")
    funder = bt.Wallet(name=args.funder_wallet, hotkey=args.hotkey or "validator")
    results: list[dict[str, Any]] = []
    async with SubnetChain(args.network) as chain:
        head = await chain.head()
        if not await chain.subnet_exists(args.netuid):
            raise SystemExit(f"netuid {args.netuid} does not exist on {args.network}")
        burn_rao = int(await chain.neuron_registration_cost_rao(args.netuid))
        needed_rao = int(Decimal(burn_rao) * Decimal(args.top_up_multiplier))
        for name in names:
            wallet = _load_wallet(args, name)
            coldkey = wallet.coldkeypub.ss58_address
            hotkey = hotkey_of(wallet)
            entry: dict[str, Any] = {
                "wallet": name,
                "coldkey": coldkey,
                "hotkey": hotkey,
                "uid_before": await chain.uid_of(args.netuid, hotkey),
                "burn_rao": burn_rao,
                "top_up_target_rao": needed_rao,
                "submitted": False,
            }
            balance = int(await chain.balance_rao(coldkey))
            entry["coldkey_balance_rao_before"] = str(balance)
            if entry["uid_before"] is not None:
                entry["hint"] = "hotkey already registered"
                results.append(entry)
                continue
            if not args.confirm:
                entry["hint"] = "re-run with --confirm to top up and register"
                results.append(entry)
                continue
            if balance < needed_rao:
                top_up = needed_rao - balance
                entry["transfer"] = _result(
                    await chain.client.execute(
                        bt.Transfer(
                            dest_ss58=coldkey,
                            amount_tao=bt.Balance.from_tao(Decimal(top_up) / Decimal(10**9)),
                        ),
                        funder,
                    )
                )
                balance = int(await chain.balance_rao(coldkey))
                entry["coldkey_balance_rao_after_transfer"] = str(balance)
            if balance <= burn_rao:
                entry["hint"] = "balance does not cover the burn cost"
                results.append(entry)
                continue
            entry["register"] = _result(await chain.client.execute(bt.BurnedRegister(netuid=args.netuid), wallet))
            entry["submitted"] = True
            entry["uid_after"] = await chain.uid_of(args.netuid, hotkey)
            entry["coldkey_balance_rao_after"] = await chain.balance_rao(coldkey)
            results.append(entry)
        return {
            "checked_at": format_utc(now_utc()),
            "network": args.network,
            "netuid": args.netuid,
            "head_block": head["block_number"],
            "burn_rao": burn_rao,
            "results": results,
            "post_head": await chain.head(),
        }


def _load_wallet(args: argparse.Namespace, name: str) -> bt.Wallet:
    path = args.wallet_path or bt.Wallet(name=name).path
    wallet = bt.Wallet(name=name, hotkey="default", path=path)
    if not wallet.coldkeypub_file.exists_on_device():
        wallet.create_new_coldkey(use_password=False, suppress=True)
    if not wallet.hotkey_file.exists_on_device():
        wallet.create_new_hotkey(use_password=False, suppress=True)
    return wallet


def _result(result: bt.ExtrinsicResult) -> dict[str, Any]:
    return {
        "success": bool(result.success),
        "message": result.message,
        "block_hash": result.block_hash,
        "extrinsic_id": result.extrinsic_id,
        "error": getattr(result.error, "code", None) if result.error else None,
        "data": dict(result.data or {}),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_identity_args(parser)
    parser.add_argument("--netuid", type=int, required=True)
    parser.add_argument("--names", default="miner2,miner3")
    parser.add_argument("--funder-wallet", default="taotell")
    parser.add_argument(
        "--top-up-multiplier",
        default=str(DEFAULT_TOP_UP_MULTIPLIER),
        help="coldkey funding = burn x multiplier (covers shielded fees)",
    )
    parser.add_argument("--confirm", action="store_true")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    emit(asyncio.run(run(args)), args.out)


if __name__ == "__main__":
    main()
