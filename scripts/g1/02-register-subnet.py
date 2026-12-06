#!/usr/bin/env python3
"""G1 step 2: register a subnet (NetUID) owned by our coldkey.

    uv run python scripts/g1/02-register-subnet.py --network test --confirm

Without ``--confirm`` the script only prints the preflight: current cost,
balance, and whether the registration can be paid. With ``--confirm`` it
submits ``SubtensorModule.register_network`` and prints the resulting netuid,
block hash and extrinsic id.
"""

from __future__ import annotations

import argparse
import asyncio
import sys

from _common import add_identity_args, emit, load_signer, now_utc

from taotell.subnet.canonical import format_utc
from taotell.subnet.chain import SubnetChain


async def run(args: argparse.Namespace) -> dict:
    signer = load_signer(args)
    coldkey = getattr(signer, "coldkeypub", signer).ss58_address
    async with SubnetChain(args.network) as chain:
        head = await chain.head()
        cost = await chain.network_registration_cost_rao()
        balance = await chain.balance_rao(coldkey)
        preflight = {
            "checked_at": format_utc(now_utc()),
            "network": args.network,
            "coldkey": coldkey,
            "head_block": head["block_number"],
            "head_block_hash": head["block_hash"],
            "coldkey_balance_rao": balance,
            "subnet_registration_cost_rao": cost,
            "affordable": int(balance) > int(cost),
        }
        if not args.confirm:
            preflight["submitted"] = False
            preflight["hint"] = "re-run with --confirm to submit the registration"
            return preflight
        if int(balance) <= int(cost):
            preflight["submitted"] = False
            preflight["hint"] = "balance does not cover the registration cost"
            return preflight

        result = await chain.register_subnet(signer)
        netuid = result.get("netuid")
        payload = {
            **preflight,
            "submitted": True,
            "result": result,
            "netuid": netuid,
            "verified_subnet_exists": None,
        }
        if netuid is not None:
            payload["verified_subnet_exists"] = await chain.subnet_exists(int(netuid))
            payload["post_head"] = await chain.head()
            payload["neuron_registration_cost_rao"] = await chain.neuron_registration_cost_rao(
                int(netuid)
            )
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_identity_args(parser)
    parser.add_argument("--confirm", action="store_true", help="actually submit the extrinsic")
    parser.add_argument("--out", default=None, help="also write the JSON to this path")
    args = parser.parse_args()
    payload = asyncio.run(run(args))
    emit(payload, args.out)
    if not payload.get("result", {}).get("success") and payload.get("submitted"):
        sys.exit(2)


if __name__ == "__main__":
    main()
