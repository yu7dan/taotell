#!/usr/bin/env python3
"""G1 step 4: one full forecast lifecycle against a real chain read.

    uv run python scripts/g1/04-e2e-forecast.py --network test --netuid 42 \
        --wallet-name taotell --probability-bp 8000 --set-weights

Timeline (defaults, ``--window-seconds`` each):
  t+0    miner commits (signed record posted to the validator HTTP endpoint)
  t+W    question closes; miner reveals
  t+2W   reveal window ends
  t+3W   resolution: the validator pins the first block at/after ``resolves_at``
         and reads registered UIDs from ``SubtensorModule.SubnetworkN``
Then scores are written, weights computed, and (with ``--set-weights``) pushed
on chain. Everything is printed as one JSON object.
"""

from __future__ import annotations

import argparse
import asyncio
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import bittensor as bt
from _common import (
    add_identity_args,
    emit,
    load_question,
    load_signer,
    now_utc,
)
from bittensor.keyfiles import Keypair

from taotell.subnet.canonical import format_utc, parse_utc
from taotell.subnet.chain import SubnetChain
from taotell.subnet.miner import Miner
from taotell.subnet.protocol import new_nonce
from taotell.subnet.scoring import (
    WeightResult,
    cap_per_coldkey,
    normalize_bp,
    raw_weight_bp,
    score_bp,
    to_u16,
)
from taotell.subnet.snapshot import capture_chain_snapshot, write_snapshot
from taotell.subnet.store import RecordStore
from taotell.subnet.validator import ValidatorHTTPServer, ValidatorService


def log(message: str) -> None:
    print(f"[g1] {message}", file=__import__("sys").stderr, flush=True)


def sleep_until(moment: datetime) -> None:
    delay = (moment - datetime.now(UTC)).total_seconds()
    if delay > 0:
        log(f"waiting {delay:.0f}s until {format_utc(moment)}")
        time.sleep(delay)


async def read_uids(chain: SubnetChain, netuid: int, block: int) -> int:
    info = await chain.client.subnets.subnet(netuid=netuid, block=block)
    return int(info.neuron_count)


def development_weights(
    scores: dict[str, int], stakes_rao: dict[str, int], coldkeys: dict[str, str]
) -> WeightResult:
    """G1 development rule: score x stake with no five-question gate.

    The frozen v1 rule (contract §6) only ranks miners with five finalized
    questions, so a single-question G1 run would produce no weights at all.
    This helper exists only to exercise ``set_weights``; it is labelled
    ``weight_rule=g1-dev`` in every report it touches.
    """
    raw = {hotkey: raw_weight_bp(score, stakes_rao.get(hotkey, 0)) for hotkey, score in scores.items()}
    if sum(raw.values()) <= 0:
        weights = normalize_bp({hotkey: 1 for hotkey in raw})
    else:
        weights = cap_per_coldkey(normalize_bp(raw), coldkeys)
    return WeightResult(
        weights_bp=weights,
        u16={hotkey: to_u16(weight) for hotkey, weight in weights.items()},
        eligible=sorted(raw),
    )


async def run(args: argparse.Namespace) -> dict[str, Any]:
    chain_id = await _chain_id(args)
    question = load_question(
        args.question,
        chain_id=chain_id,
        netuid=args.netuid,
        threshold=args.threshold,
        window_seconds=args.window_seconds,
    )
    validator_signer = load_signer(args)
    miner_signer = load_miner(args)
    operator = getattr(validator_signer, "hotkey", validator_signer)

    store = RecordStore(Path(args.data_dir) / "data")
    service = ValidatorService(
        question=question,
        store=store,
        operator=operator,
        dispute_window=timedelta(seconds=args.dispute_seconds),
    )
    server = ValidatorHTTPServer(service, host="127.0.0.1", port=args.port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    log(f"validator listening on {server.url}")

    report: dict[str, Any] = {
        "started_at": format_utc(now_utc()),
        "network": args.network,
        "chain_id": chain_id,
        "netuid": args.netuid,
        "question": question,
        "validator_url": server.url,
        "operator_hotkey": operator.ss58_address,
        "miner_hotkey": miner_signer.ss58_address,
        "data_dir": str(Path(args.data_dir).resolve()),
    }
    try:
        miner = Miner(question=question, keypair=miner_signer, validator_url=server.url)
        nonce = new_nonce()
        commit = miner.commit(
            probability_bp=args.probability_bp,
            reason=args.reason,
            nonce=nonce,
        )
        report["commit"] = commit
        log(f"commit {commit['id']} stored")

        sleep_until(parse_utc(question["closes_at"]) + _epsilon())
        reveal = miner.reveal(
            commit_record=commit,
            probability_bp=args.probability_bp,
            reason=args.reason,
            nonce=nonce,
        )
        report["reveal"] = reveal
        log(f"reveal {reveal['id']} stored")

        sleep_until(parse_utc(question["resolves_at"]) + _epsilon())
        async with SubnetChain(args.network) as chain:
            anchor = await chain.block_at_or_after(question["resolves_at"])
            observed = await read_uids(chain, args.netuid, anchor["block_number"])
            threshold = int(question["resolution_rule"]["threshold"])
            outcome = 1 if observed >= threshold else 0
            metagraph = await chain.client.subnets.metagraph(
                netuid=args.netuid, block=anchor["block_number"]
            )
            stakes = {n.hotkey: int(n.alpha_stake.rao) for n in metagraph.neurons}
            coldkeys = {n.hotkey: n.coldkey for n in metagraph.neurons}
            miner_uid = await chain.uid_of(args.netuid, miner_signer.ss58_address)
            report["anchor"] = anchor
            report["observed_uids"] = observed
            report["threshold"] = threshold
            report["outcome"] = outcome
            report["miner_uid"] = miner_uid

            document = await capture_chain_snapshot(chain, args.netuid, anchor["block_number"])
            snapshot = write_snapshot(
                Path(args.data_dir) / "data" / "snapshots" / chain_id / f"{anchor['block_number']}.json",
                document,
            )
            report["snapshot"] = {"path": str(snapshot.path), **snapshot.reference()}
            proposed = service.propose_resolution(
                observed={"raw": str(observed), "value": observed},
                outcome=outcome,
                snapshot=snapshot,
                now=parse_utc(question["resolves_at"]) + _epsilon() * 2,
            )
            finalized = service.confirm_resolution(
                proposed["id"],
                now=parse_utc(question["resolves_at"]) + _epsilon() * 2 + timedelta(seconds=args.dispute_seconds + 1),
            )
            report["proposed_resolution_id"] = proposed["id"]
            report["resolution"] = finalized
            report["scores"] = service.store.records(question["id"], {"score"})
            report["stake_rao"] = stakes.get(miner_signer.ss58_address, 0)

            contract_weights = service.weights(coldkeys)
            report["weights_contract_v1"] = {
                "weights_bp": contract_weights.weights_bp,
                "not_ranked": contract_weights.not_ranked,
                "eligible": contract_weights.eligible,
                "note": "contract §6 needs five finalized questions; a single G1 question is not ranked",
            }

            dev_weights = development_weights(
                {miner_signer.ss58_address: score_bp(args.probability_bp, outcome)},
                {miner_signer.ss58_address: stakes.get(miner_signer.ss58_address, 0)},
                coldkeys,
            )
            report["weights_g1_dev"] = {
                "weight_rule": "g1-dev",
                "weights_bp": dev_weights.weights_bp,
                "u16": dev_weights.u16,
            }

            if args.set_weights:
                if args.weight_rule == "bootstrap":
                    payload = await chain.set_weights(args.netuid, dev_weights.u16, validator_signer)
                else:
                    payload = await chain.set_weights(
                        args.netuid, contract_weights.u16, validator_signer
                    )
                report["set_weights"] = payload
                log(f"set_weights success={payload.get('success')} tx={payload.get('extrinsic_id')}")
                report["post_head"] = await chain.head()
    finally:
        server.shutdown()
        thread.join(timeout=5)

    report["integrity"] = store.verify()
    report["finished_at"] = format_utc(now_utc())
    return report


def load_miner(args: argparse.Namespace) -> Any:
    """Miner keypair: its own wallet/hotkey, never the validator coldkey."""
    if args.miner_key_uri:
        return Keypair.create_from_uri(args.miner_key_uri)
    if args.miner_wallet_name:
        if args.wallet_path:
            wallet = bt.Wallet(
                name=args.miner_wallet_name, hotkey=args.miner_hotkey or "default", path=args.wallet_path
            )
        else:
            wallet = bt.Wallet(name=args.miner_wallet_name, hotkey=args.miner_hotkey or "default")
        return wallet.hotkey
    validator_signer = load_signer(args)
    return getattr(validator_signer, "hotkey", validator_signer)


async def _chain_id(args: argparse.Namespace) -> str:
    return args.chain_id or args.network


def _epsilon():
    from datetime import timedelta

    return timedelta(seconds=1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_identity_args(parser)
    parser.add_argument("--netuid", type=int, required=True)
    parser.add_argument("--chain-id", default=None, help="chain_id written into records")
    parser.add_argument("--question", default=None, help="question JSON file (default: build one)")
    parser.add_argument("--threshold", type=int, default=2, help="UID threshold of the built question")
    parser.add_argument("--window-seconds", type=int, default=30)
    parser.add_argument("--probability-bp", type=int, default=8000)
    parser.add_argument("--reason", default="UID count grows with every registration")
    parser.add_argument("--data-dir", default="data/local/g1")
    parser.add_argument(
        "--dispute-seconds",
        type=int,
        default=60,
        help="demo dispute window (the contract default is 24h)",
    )
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--miner-wallet-name", default=None)
    parser.add_argument("--miner-hotkey", default=None)
    parser.add_argument("--miner-key-uri", default=None, help="dev miner keypair (local chains)")
    parser.add_argument(
        "--weight-rule",
        choices=["bootstrap", "contract"],
        default="bootstrap",
        help="bootstrap = G1 dev rule, contract = frozen v1 rule",
    )
    parser.add_argument("--set-weights", action="store_true", help="push weights on chain")
    parser.add_argument("--out", default=None, help="also write the JSON report to this path")
    args = parser.parse_args()
    emit(asyncio.run(run(args)), args.out)


if __name__ == "__main__":
    main()
