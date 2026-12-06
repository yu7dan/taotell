#!/usr/bin/env python3
"""G1 step 3: register the validator and miner hotkeys on our subnet.

    uv run python scripts/g1/03-register-neurons.py --network test --netuid 42 \
        --wallet-name taotell --hotkeys validator,miner --confirm

Each hotkey pays the subnet's burn cost from the wallet coldkey. Prints the UID
assigned to each hotkey plus the extrinsic result.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

import bittensor as bt
from _common import add_identity_args, emit, now_utc

from taotell.subnet.canonical import format_utc
from taotell.subnet.chain import SubnetChain


async def run(args: argparse.Namespace) -> dict:
    hotkeys = [name.strip() for name in args.hotkeys.split(",") if name.strip()]
    if not hotkeys:
        raise SystemExit("--hotkeys needs at least one hotkey name")
    async with SubnetChain(args.network) as chain:
        head = await chain.head()
        if not await chain.subnet_exists(args.netuid):
            return {
                "checked_at": format_utc(now_utc()),
                "network": args.network,
                "netuid": args.netuid,
                "head_block": head["block_number"],
                "error": "netuid does not exist on this chain",
                "submitted": False,
            }
        cost = await chain.neuron_registration_cost_rao(args.netuid)
        results = []
        for hotkey_name in hotkeys:
            signer = _load(args, hotkey_name)
            coldkey = getattr(signer, "coldkeypub", signer).ss58_address
            balance = await chain.balance_rao(coldkey)
            uid_before = await chain.uid_of(args.netuid, getattr(signer, "hotkey", signer).ss58_address)
            entry = {
                "hotkey": hotkey_name,
                "hotkey_ss58": getattr(signer, "hotkey", signer).ss58_address,
                "coldkey_ss58": coldkey,
                "coldkey_balance_rao": balance,
                "registration_cost_rao": cost,
                "uid_before": uid_before,
                "submitted": False,
            }
            if not args.confirm:
                entry["hint"] = "re-run with --confirm to register"
                results.append(entry)
                continue
            if uid_before is not None:
                entry["hint"] = "hotkey is already registered on this subnet"
                results.append(entry)
                continue
            if int(balance) <= int(cost):
                entry["hint"] = "balance does not cover the burn cost"
                results.append(entry)
                continue
            entry["result"] = await chain.register_neuron(args.netuid, signer)
            entry["submitted"] = True
            entry["uid_after"] = await chain.uid_of(
                args.netuid, getattr(signer, "hotkey", signer).ss58_address
            )
            results.append(entry)
        return {
            "checked_at": format_utc(now_utc()),
            "network": args.network,
            "netuid": args.netuid,
            "head_block": head["block_number"],
            "head_block_hash": head["block_hash"],
            "neuron_registration_cost_rao": cost,
            "results": results,
            "post_head": await chain.head(),
        }


def _load(args: argparse.Namespace, hotkey_name: str) -> object:
    if args.key_uri:
        from bittensor.keyfiles import Keypair

        return Keypair.create_from_uri(args.key_uri)
    if args.wallet_path:
        return bt.Wallet(name=args.wallet_name, hotkey=hotkey_name, path=args.wallet_path)
    return bt.Wallet(name=args.wallet_name, hotkey=hotkey_name)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_identity_args(parser)
    parser.add_argument("--netuid", type=int, required=True)
    parser.add_argument("--hotkeys", default="validator,miner", help="comma separated hotkey names")
    parser.add_argument("--confirm", action="store_true", help="actually submit the extrinsics")
    parser.add_argument("--out", default=None, help="also write the JSON to this path")
    args = parser.parse_args()
    payload = asyncio.run(run(args))
    emit(payload, args.out)
    failures = [entry for entry in payload.get("results", []) if entry.get("result", {}).get("success") is False]
    if failures:
        sys.exit(2)


if __name__ == "__main__":
    main()
