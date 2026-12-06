#!/usr/bin/env python3
"""G1 step 1: prove the endpoint is reachable and show the wallet balance.

    uv run python scripts/g1/01-connect.py --network test

Prints one JSON object: block ref, balances in RAO, subnet count and both
registration cost floors. Read-only; never signs anything.
"""

from __future__ import annotations

import argparse
import asyncio

from _common import add_identity_args, address_of, emit, load_signer, now_utc

from taotell.subnet.canonical import format_utc
from taotell.subnet.chain import SubnetChain


async def run(args: argparse.Namespace) -> dict:
    signer = load_signer(args)
    coldkey = getattr(signer, "coldkeypub", signer).ss58_address
    hotkey = address_of(signer)
    async with SubnetChain(args.network) as chain:
        head = await chain.head()
        subnets = await chain.client.subnets.all()
        cold_balance = await chain.balance_rao(coldkey)
        hot_balance = await chain.balance_rao(hotkey)
        payload = {
            "checked_at": format_utc(now_utc()),
            "network": args.network,
            "head": head,
            "coldkey": coldkey,
            "hotkey": hotkey,
            "coldkey_balance_rao": cold_balance,
            "hotkey_balance_rao": hot_balance,
            "subnet_count": len(subnets),
            "subnet_registration_cost_rao": await chain.network_registration_cost_rao(),
            "bittensor_version": __import__("bittensor").__version__,
        }
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_identity_args(parser)
    parser.add_argument("--out", default=None, help="also write the JSON to this path")
    args = parser.parse_args()
    emit(asyncio.run(run(args)), args.out)


if __name__ == "__main__":
    main()
