#!/usr/bin/env python3
"""G1 step 8: publish a reproducible record store under docs/evidence/.

Rebuilds the G1 question's record set from the original run, but with the
fixes the independent review asked for:

- ``source_snapshot`` points at a real file captured from the chain at the
  anchor block, with its sha256 and state_hash;
- the resolution goes ``proposed -> finalized`` (demo dispute window, labelled)
  instead of being finalized before its own anchor;
- the finalized resolution supersedes the pre-fix one, and the new scores
  supersede the old ones, so nothing is mutated;
- the records, snapshot and ``verify.json`` (journal head) are written under
  ``docs/evidence/g1/`` so they land in git.

    uv run python scripts/g1/08-publish-g1-evidence.py \
        --source data/local/g1/data \
        --target docs/evidence/g1/data \
        --report /tmp/g1-e2e-testnet.json \
        --anchor-block 8597701 --dispute-seconds 60 --confirm
"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import bittensor as bt
from _common import emit, now_utc

from taotell.subnet.canonical import format_utc
from taotell.subnet.chain import SubnetChain
from taotell.subnet.snapshot import capture_chain_snapshot, write_snapshot
from taotell.subnet.store import RecordStore
from taotell.subnet.validator import ValidatorService, verify_attestation


def load_question(report: dict[str, Any], target: RecordStore) -> dict[str, Any]:
    question = report["question"]
    directory = target.root / "questions"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{question['id']}.json").write_text(
        json.dumps(question, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return question


def copy_records(source: RecordStore, target: RecordStore, question_id: str) -> list[str]:
    """Copy the miner-signed intake records only.

    Resolution and score records are rebuilt in the target store so their
    ``source_snapshot.path`` points at the published snapshot, not at a
    gitignored scratch directory.
    """
    copied: list[str] = []
    for record in source.records(question_id, {"commit", "reveal"}):
        if target._record_path(question_id, record["id"]).exists():
            continue
        target.append(record)
        copied.append(f"{record['type']}:{record['id']}")
    return copied


async def publish(args: argparse.Namespace) -> dict[str, Any]:
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    source = RecordStore(Path(args.source))
    target = RecordStore(Path(args.target))
    question = load_question(report, target)
    copied = copy_records(source, target, question["id"])

    async with SubnetChain(args.network) as chain:
        anchor_block = args.anchor_block or int(report["anchor"]["block_number"])
        document = await capture_chain_snapshot(chain, int(report["netuid"]), anchor_block)
    snapshot = write_snapshot(
        target.root / "snapshots" / args.network / f"{anchor_block}.json", document
    )
    snapshot.check()

    operator_wallet = bt.Wallet(name=args.wallet_name, hotkey=args.hotkey)
    operator = operator_wallet.hotkey
    service = ValidatorService(
        question=question,
        store=target,
        operator=operator,
        dispute_window=timedelta(seconds=args.dispute_seconds),
    )

    previous = service.finalized_resolution()
    previous_resolution_id = None if previous is None else previous["id"]
    if previous is not None and not args.force:
        return {
            "ok": True,
            "skipped": "a finalized resolution already exists in the target store",
            "resolution_id": previous_resolution_id,
            "journal_head": target.journal_head(),
        }

    now = now_utc()
    observed_value = int(report["observed_uids"])
    outcome = 1 if observed_value >= int(report["threshold"]) else 0
    proposed = service.propose_resolution(
        observed={"raw": str(observed_value), "value": observed_value},
        outcome=outcome,
        snapshot=snapshot,
        now=now,
        supersedes=previous_resolution_id,
    )
    finalized = service.confirm_resolution(
        proposed["id"], now=now + timedelta(seconds=args.dispute_seconds + 1)
    )
    integrity = target.verify()
    verify_path = Path(args.target).parent / "verify.json"
    verify_path.write_text(json.dumps(integrity, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    return {
        "ok": integrity["ok"],
        "question_id": question["id"],
        "anchor": snapshot.anchor,
        "snapshot": {"path": str(snapshot.path), **snapshot.reference()},
        "proposed_resolution_id": proposed["id"],
        "finalized_resolution_id": finalized["id"],
        "supersedes": finalized["supersedes"],
        "attestation_verifies": verify_attestation(finalized),
        "finalized_at": finalized["finalized_at"],
        "dispute_window_ends_at": finalized["dispute_window_ends_at"],
        "dispute_window_seconds": args.dispute_seconds,
        "outcome": finalized["outcome"],
        "scores": [
            {
                "miner_hotkey": record["miner_hotkey"],
                "probability_bp": record["probability_bp"],
                "brier_bp": record["brier_bp"],
                "score_bp": record["score_bp"],
                "weight_bp": record["weight_bp"],
                "supersedes": record["supersedes"],
            }
            for record in target.records(question["id"], {"score"})
        ],
        "copied_records": copied,
        "store": {
            "root": str(target.root),
            "records": len(target._journal_lines()),
            "journal_head": target.journal_head(),
            "verify": integrity,
        },
        "finished_at": format_utc(datetime.now(UTC)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network", default="test")
    parser.add_argument("--wallet-name", default="taotell")
    parser.add_argument("--hotkey", default="validator")
    parser.add_argument("--source", default="data/local/g1/data")
    parser.add_argument("--target", default="docs/evidence/g1/data")
    parser.add_argument("--report", required=True)
    parser.add_argument("--anchor-block", type=int, default=None)
    parser.add_argument("--dispute-seconds", type=int, default=60)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--confirm", action="store_true", help="write the rebuilt records")
    parser.add_argument("--out", default=None)
    args = parser.parse_args()
    if not args.confirm:
        raise SystemExit("re-run with --confirm to rebuild and publish the evidence records")
    emit(asyncio.run(publish(args)), args.out)


if __name__ == "__main__":
    main()
