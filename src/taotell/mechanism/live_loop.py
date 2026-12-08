"""A real, timed end-to-end loop against live data, using signed v2 records.

The loop publishes a v2 question about a live chain field, has clearly
labelled bootstrap miners commit and reveal with sr25519 keypairs derived from
public seeds, waits for the real clock, captures a real finney snapshot, then
resolves, finalizes, scores, records and verifies.

Bootstrap miners are not wallets and hold no stake unless ``--stake`` is
passed; with the default zero stake the consensus view is ``unweighted``.
"""

from __future__ import annotations

import hashlib
import secrets
import sys
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from bittensor.keyfiles import Keypair

from . import records
from .aggregate import consensus
from .canonical import format_utc, now_utc
from .eligibility import annotate
from .resolution import finalize as finalize_resolution
from .resolution import resolve as resolve_question
from .snapshot import collect_and_save
from .store import Store
from .submission import commit as commit_submission
from .submission import reveal as reveal_submission
from .verify import verify_question

_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"

CATEGORY_BY_FIELD = {
    "registered_miners": "subnet-growth",
    "validators": "validators",
    "emission_total": "emission",
    "top1_of_earning": "concentration",
}


def b58encode(data: bytes) -> str:
    number = int.from_bytes(data, "big")
    encoded = ""
    while number:
        number, remainder = divmod(number, 58)
        encoded = _ALPHABET[remainder] + encoded
    padding = len(data) - len(data.lstrip(b"\x00"))
    return "1" * padding + (encoded or "1")


def ss58_address(public_key: bytes, prefix: int = 42) -> str:
    if len(public_key) != 32:
        raise ValueError("SS58 public key must be 32 bytes")
    if not 0 <= prefix < 64:
        raise ValueError("only single-byte SS58 prefixes are supported")
    body = bytes([prefix]) + public_key
    checksum = hashlib.blake2b(b"SS58PRE" + body, digest_size=64).digest()[:2]
    return b58encode(body + checksum)


def bootstrap_keypair(index: int) -> Keypair:
    """Deterministic, publicly derivable sr25519 identity labelled bootstrap."""
    seed = hashlib.sha256(f"taotell-bootstrap-miner-{index}".encode()).digest()
    return Keypair.create_from_seed(seed)


def bootstrap_hotkey(index: int) -> str:
    return bootstrap_keypair(index).ss58_address


def operator_keypair() -> Keypair:
    seed = hashlib.sha256(b"taotell-bootstrap-operator").digest()
    return Keypair.create_from_seed(seed)


def _log(message: str) -> None:
    print(f"[loop] {message}", file=sys.stderr, flush=True)


def _sleep_until(moment: datetime, poll_seconds: float) -> None:
    while True:
        remaining = (moment - now_utc()).total_seconds()
        if remaining <= 0:
            return
        time.sleep(min(poll_seconds, remaining))


def _void_conditions(item: str, netuid: int) -> list[dict[str, Any]]:
    conditions = [
        {"kind": "netuid_missing", "netuid": netuid, "at": "anchor"},
        {"kind": "storage_item_missing", "item": item, "netuid": netuid, "at": "anchor"},
    ]
    if item == "Emission":
        conditions.append({"kind": "undefined_share", "item": item, "netuid": netuid, "at": "anchor"})
    return conditions


def build_live_question(
    *,
    netuid: int,
    field: str,
    op: str,
    threshold: float,
    resolves_at: datetime,
    closes_at: datetime,
    reveal_ends_at: datetime,
    slug_suffix: str,
) -> dict[str, Any]:
    if field == "registered_miners":
        item, rule = "SubnetworkN", {"kind": "threshold", "unit": "uids", "op": op, "threshold": int(threshold)}
    elif field == "validators":
        item, rule = "ValidatorPermit", {
            "kind": "formula",
            "name": "validator_permit_true_count",
            "args": {},
            "unit": "uids",
            "op": op,
            "threshold": int(threshold),
        }
    elif field == "emission_total":
        item, rule = "Emission", {
            "kind": "formula",
            "name": "emission_sum_rao",
            "args": {},
            "unit": "rao",
            "op": op,
            "threshold": round(threshold * 10**9),
        }
    elif field == "top1_of_earning":
        item, rule = "Emission", {
            "kind": "formula",
            "name": "emission_top1_share_bp",
            "args": {},
            "unit": "bp",
            "op": op,
            "threshold": round(threshold * 10000),
        }
    else:
        raise ValueError(f"unknown field {field!r}")
    question_id = f"sn{netuid}-live-{field.replace('_', '-')}-{slug_suffix}-{resolves_at.strftime('%Y%m%d')}"
    return {
        "id": question_id,
        "schema": 2,
        "title": f"Live netuid {netuid} {field} at {format_utc(resolves_at)}: {op} {threshold}?",
        "category": CATEGORY_BY_FIELD[field],
        "opens_at": format_utc(closes_at - timedelta(minutes=10)),
        "closes_at": format_utc(closes_at),
        "reveal_ends_at": format_utc(reveal_ends_at),
        "resolves_at": format_utc(resolves_at),
        "resolution_source": {
            "kind": "chain",
            "chain_id": "mainnet",
            "pallet": "SubtensorModule",
            "item": item,
            "netuid": netuid,
        },
        "resolution_anchor": {
            "kind": "block_time",
            "chain_id": "mainnet",
            "at": format_utc(resolves_at),
            "selection": "first_block_at_or_after",
        },
        "resolution_rule": rule,
        "void_conditions": _void_conditions(item, netuid),
        "status": "draft",
    }


def run_live_loop(
    store: Store,
    *,
    netuid: int,
    field: str,
    op: str,
    threshold: float,
    network: str = "mainnet",
    close_after: int = 90,
    resolve_after: int = 130,
    stake: float = 0.0,
    hotkeys: int = 3,
    poll_seconds: float = 2.0,
    probability_seed: str | None = None,
) -> dict[str, Any]:
    if field not in CATEGORY_BY_FIELD:
        raise ValueError(f"unknown field {field!r}")
    if network != "mainnet":
        raise ValueError("the signed live loop is currently pinned to mainnet snapshots")
    if not 0 < hotkeys <= 5:
        raise ValueError("hotkeys must be between 1 and 5")
    if not 20 <= close_after < resolve_after:
        raise ValueError("require 20 <= close_after < resolve_after")

    started = now_utc()
    end_of_day = datetime.combine(started.date() + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
    closes_at = started + timedelta(seconds=close_after)
    resolves_at = started + timedelta(seconds=resolve_after)
    if resolve_after >= (end_of_day - started).total_seconds():
        resolves_at = end_of_day - timedelta(seconds=60)
        closes_at = min(closes_at, resolves_at - timedelta(seconds=30))
    if closes_at <= started + timedelta(seconds=10):
        raise ValueError("not enough time before UTC midnight for a timed loop")
    reveal_ends_at = closes_at + timedelta(seconds=max(1, min(20, (resolves_at - closes_at).total_seconds() - 5)))

    slug = f"{started.strftime('%H%M%S')}"
    question = build_live_question(
        netuid=netuid,
        field=field,
        op=op,
        threshold=threshold,
        resolves_at=resolves_at,
        closes_at=closes_at,
        reveal_ends_at=reveal_ends_at,
        slug_suffix=slug,
    )
    sha = store.save_question(question)
    store.journal_append(
        "question_created",
        question["id"],
        {"status": "draft", "sha256": sha},
        at=format_utc(now_utc()),
    )
    _log(f"question {question['id']} closes at {question['closes_at']}, resolves at {question['resolves_at']}")

    seed = probability_seed or secrets.token_hex(8)
    forecasts = [0.20 + 0.20 * index for index in range(hotkeys)]
    submissions: list[dict[str, Any]] = []
    for index, probability in enumerate(forecasts, start=1):
        keypair = bootstrap_keypair(index)
        reason = f"bootstrap miner {index}/{hotkeys}, seed {seed}, horizon {field}"
        nonce = secrets.token_hex(32)
        probability_bp = round(probability * 10000)
        record = commit_submission(
            store,
            question,
            keypair,
            probability_bp,
            reason,
            nonce,
            now=format_utc(now_utc()),
        )
        submissions.append(
            {
                "hotkey": keypair.ss58_address,
                "keypair": keypair,
                "probability_bp": probability_bp,
                "nonce": nonce,
                "commit": record,
                "reason": reason,
            }
        )
        _log(f"bootstrap {index} committed p={probability:.2f} commit={record['commit'][:20]}...")

    _sleep_until(closes_at + timedelta(seconds=2), poll_seconds)
    for index, item in enumerate(submissions, start=1):
        revealed = reveal_submission(
            store,
            question,
            item["keypair"],
            item["commit"]["submission_id"],
            item["probability_bp"],
            item["reason"],
            item["nonce"],
            now=format_utc(now_utc()),
        )
        item["reveal"] = revealed
        _log(f"bootstrap {index} revealed")

    _sleep_until(resolves_at + timedelta(seconds=2), poll_seconds)
    captured = now_utc()
    suffix = f"-signed-{started.strftime('%H%M%S')}"
    snapshot, snapshot_sha = collect_and_save(
        store,
        date=captured.date().isoformat(),
        netuids=[netuid],
        pairs=[],
        network=network,
        suffix=suffix,
    )
    snapshot_path = str(store.snapshot_path(captured.date().isoformat(), suffix))
    _log(f"snapshot {snapshot_path} sha256={snapshot_sha}")

    operator = operator_keypair()
    moment = format_utc(now_utc())
    resolve_question(
        store,
        question,
        snapshot_path,
        operator,
        now=moment,
        dispute_window=timedelta(0),
    )
    finalized = finalize_resolution(store, question["id"], operator, now=moment)
    stakes = {item["hotkey"]: int(stake * 10**9) for item in submissions} if stake else {}
    scores = records.score_question(store, question["id"], operator, now=moment, stakes_rao=stakes)
    record = records.record_question(store, question["id"], now=moment)
    verification = verify_question(store, question["id"], now=moment)

    rows = [
        {
            "miner_hotkey": item["hotkey"],
            "probability_bp": item["reveal"]["probability_bp"],
            "stake_rao": int(stakes.get(item["hotkey"], 0)),
        }
        for item in submissions
        if item.get("reveal")
    ]
    view = consensus(question["id"], annotate(store, question, rows))
    return {
        "ok": verification["ok"],
        "question": question,
        "submissions": [
            {"hotkey": item["hotkey"], "commit_id": item["commit"]["id"], "reveal_id": item["reveal"]["id"]}
            for item in submissions
            if item.get("reveal")
        ],
        "snapshot": {"path": snapshot_path, "sha256": snapshot_sha, "captured_at": snapshot["captured_at"]},
        "resolution": finalized,
        "scores": scores["scores"],
        "consensus": view,
        "record_sha256": record["sha256"],
        "verify": verification,
    }

