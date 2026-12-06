#!/usr/bin/env python3
"""G1 step 5: activate the subnet (owner only) so epochs and weights run.

    uv run python scripts/g1/05-start-subnet.py --network test --netuid 42 --confirm

New subnets start inactive; ``SubtensorModule.start_call`` activates trading
and epoch emission. The activation delay is part of the runtime, so this
script retries until the chain accepts the call or ``--timeout`` expires.
"""

from __future__ import annotations

import argparse
import asyncio
import time

from _common import add_identity_args, emit, load_signer, now_utc

from taotell.subnet.canonical import format_utc
from taotell.subnet.chain import SubnetChain


async def run(args: argparse.Namespace) -> dict:
    signer = load_signer(args)
    deadline = time.time() + args.timeout
    attempts: list[dict] = []
    async with SubnetChain(args.network) as chain:
        head = await chain.head()
        if not await chain.subnet_exists(args.netuid):
            return {
                "checked_at": format_utc(now_utc()),
                "network": args.network,
                "netuid": args.netuid,
                "error": "netuid does not exist on this chain",
                "submitted": False,
            }
        if not args.confirm:
            return {
                "checked_at": format_utc(now_utc()),
                "network": args.network,
                "netuid": args.netuid,
                "head_block": head["block_number"],
                "submitted": False,
                "hint": "re-run with --confirm to submit start_call",
            }
        while True:
            result = await chain.start_subnet(args.netuid, signer)
            attempts.append(result)
            if result.get("success") or time.time() >= deadline:
                break
            await asyncio.sleep(args.retry_seconds)
        return {
            "checked_at": format_utc(now_utc()),
            "network": args.network,
            "netuid": args.netuid,
            "head_block": head["block_number"],
            "submitted": True,
            "attempts": attempts,
            "success": any(attempt.get("success") for attempt in attempts),
            "post_head": await chain.head(),
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_identity_args(parser)
    parser.add_argument("--netuid", type=int, required=True)
    parser.add_argument("--confirm", action="store_true")
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--retry-seconds", type=float, default=15.0)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    emit(asyncio.run(run(args)), args.out)


if __name__ == "__main__":
    main()
