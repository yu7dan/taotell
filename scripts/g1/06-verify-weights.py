#!/usr/bin/env python3
"""G1 step 6: show the weights our validator committed are on chain.

    uv run python scripts/g1/06-verify-weights.py --network test --netuid 674 \
        --validator-hotkey 5GY...

Prints the timelocked weight commit, the on-chain ``Weights`` row for the
validator UID, and (when available) the revealed weights per destination.
Subnets with commit-reveal enabled auto-reveal at the drand reveal round, so
this script polls until the row appears or ``--timeout`` expires.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from _common import emit, now_utc

from taotell.subnet.canonical import format_utc
from taotell.subnet.chain import SubnetChain


def jsonable(value: Any) -> Any:
    if isinstance(value, (bytes, bytearray)):
        return "0x" + bytes(value).hex()
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [jsonable(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


async def snapshot(chain: SubnetChain, netuid: int, validator_hotkey: str) -> dict[str, Any]:
    head = await chain.head()
    uid = await chain.uid_of(netuid, validator_hotkey)
    commits = await chain.client.weights.timelocked_weight_commits(netuid=netuid)
    weights = await chain.client.weights.weights(netuid=netuid)
    metagraph = await chain.metagraph(netuid)
    neuron = next((n for n in metagraph.neurons if n.uid == uid), None)
    return {
        "checked_at": format_utc(now_utc()),
        "network": chain.network,
        "netuid": netuid,
        "validator_hotkey": validator_hotkey,
        "validator_uid": uid,
        "head": head,
        "timelocked_weight_commits": jsonable(commits),
        "weights_storage": jsonable(weights),
        "validator_neuron": None
        if neuron is None
        else {
            "uid": neuron.uid,
            "active": neuron.active,
            "validator_permit": neuron.validator_permit,
            "alpha_stake_rao": int(neuron.alpha_stake.rao),
            "last_update": neuron.last_update,
        },
    }


async def run(args: argparse.Namespace) -> dict[str, Any]:
    async with SubnetChain(args.network) as chain:
        deadline = time.monotonic() + args.timeout
        while True:
            report = await snapshot(chain, args.netuid, args.validator_hotkey)
            has_row = bool(report["weights_storage"]) or bool(report["timelocked_weight_commits"])
            pending = bool(report["timelocked_weight_commits"])
            if (args.expect_revealed and report["weights_storage"]) or (
                not args.expect_revealed and has_row
            ):
                report["settled"] = not pending
                return report
            if time.monotonic() > deadline:
                report["settled"] = False
                report["timeout_seconds"] = args.timeout
                return report
            if args.verbose:
                state = "pending commit" if pending else "no row yet"
                print(f"[verify] {state} at block {report['head']['block_number']}", file=sys.stderr)
            await asyncio.sleep(args.poll_seconds)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network", default="test")
    parser.add_argument("--netuid", type=int, required=True)
    parser.add_argument("--validator-hotkey", required=True)
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument("--poll-seconds", type=float, default=15.0)
    parser.add_argument(
        "--expect-revealed",
        action="store_true",
        help="wait for the plaintext Weights row (after the drand reveal round)",
    )
    parser.add_argument("--verbose", action="store_true")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    emit(asyncio.run(run(args)), args.out)


if __name__ == "__main__":
    main()
