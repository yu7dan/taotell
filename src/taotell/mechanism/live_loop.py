"""A real, timed end-to-end loop against live data.

The loop does not fabricate results and does not skip the clock: it publishes
a question about a live chain field, commits forecasts, waits for the real
closes_at, reveals inside the real 30 minute window, waits for resolves_at,
captures a real snapshot from finney and Gate.io, then resolves, scores,
records and verifies.

The forecasters are **bootstrap identities** (product.md allows clearly
labelled bootstrap miners). Their addresses are derived from public seeds so
that a reviewer can recognize them as test identities; no wallet, stake or
private key is involved. Their stake is 0.0 unless the operator passes
``--stake``, and the consensus then reports ``stake_mode: unweighted``.
"""

from __future__ import annotations

import hashlib
import secrets
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from . import records
from .canonical import format_utc, now_utc
from .chain import capture_chain_fields
from .question import create
from .resolution import resolve as resolve_question
from .snapshot import collect_and_save
from .store import Store
from .submission import commit as commit_submission
from .submission import reveal as reveal_submission
from .verify import verify_question

UTC = timezone.utc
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


def bootstrap_hotkey(index: int) -> str:
    seed = hashlib.sha256(f"taotell-bootstrap-miner-{index}".encode()).digest()
    return ss58_address(seed)


def _log(message: str) -> None:
    print(f"[loop] {message}", file=sys.stderr, flush=True)


def _sleep_until(moment: datetime, poll_seconds: float) -> None:
    while True:
        remaining = (moment - now_utc()).total_seconds()
        if remaining <= 0:
            return
        time.sleep(min(poll_seconds, remaining))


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
    if not 0 < hotkeys <= 5:
        raise ValueError("hotkeys must be between 1 and 5")
    if not 20 <= close_after < resolve_after:
        raise ValueError("require 20 <= close_after < resolve_after")

    started = now_utc()
    end_of_day = datetime.combine(started.date() + timedelta(days=1), datetime.min.time(), tzinfo=UTC)
    closes_at_dt = started + timedelta(seconds=close_after)
    resolves_at_dt = started + timedelta(seconds=resolve_after)
    if resolve_after >= (end_of_day - started).total_seconds():
        # Keep resolves_at and the snapshot on the same UTC date.
        resolves_at_dt = end_of_day - timedelta(seconds=60)
        closes_at_dt = min(closes_at_dt, resolves_at_dt - timedelta(seconds=30))
    if closes_at_dt <= started + timedelta(seconds=10):
        raise ValueError("not enough time before UTC midnight for a timed loop")

    slug = str(threshold).replace(".", "p")
    question_id = f"netu{netuid}-{field.replace('_', '-')}-{slug}-{resolves_at_dt.strftime('%Y%m%d')}"
    raw = {
        "id": question_id,
        "title": f"netuid {netuid} {field} at {format_utc(resolves_at_dt)}: {op} {threshold}?",
        "category": CATEGORY_BY_FIELD[field],
        "opens_at": format_utc(started - timedelta(seconds=1)),
        "closes_at": format_utc(closes_at_dt),
        "resolves_at": format_utc(resolves_at_dt),
        "resolution_source": "chain-snapshot",
        "resolution_rule": {
            "kind": "chain_field",
            "netuid": netuid,
            "field": field,
            "op": op,
            "threshold": threshold,
        },
        "edge_cases": "equal to the threshold counts as YES; unregistered subnet or missing field is VOID",
        "void_rule": "exclude",
        "status": "draft",
    }
    try:
        question = create(store, raw, now=format_utc(now_utc()))
    except Exception as exc:
        raise RuntimeError(
            f"cannot create {question_id}: {exc}; pick a different threshold or wait for a new UTC date"
        ) from exc
    store.journal_append("question_created", question_id, {"status": question.status}, at=format_utc(now_utc()))
    _log(f"question {question_id} closes at {question.closes_at}, resolves at {question.resolves_at}")

    seed = probability_seed or secrets.token_hex(8)
    forecasts = [0.20 + 0.20 * index for index in range(hotkeys)]
    submissions = []
    block = capture_chain_fields([], network=network)["block"]
    for index, probability in enumerate(forecasts, start=1):
        hotkey = bootstrap_hotkey(index)
        nonce = secrets.token_hex(16)
        reason = f"bootstrap miner {index} of {hotkeys}, seed {seed}, horizon {field}"
        submission = commit_submission(
            store,
            question,
            hotkey,
            round(probability, 2),
            reason,
            nonce,
            now=format_utc(now_utc()),
            commit_block=block,
            stake=stake,
        )
        submissions.append(
            {"hotkey": hotkey, "probability": round(probability, 2), "reason": reason, "nonce": nonce,
             "commit": submission["commit"]}
        )
        _log(f"committed {hotkey} p={probability:.2f} commit={submission['commit'][:20]}...")

    _sleep_until(closes_at_dt + timedelta(seconds=3), poll_seconds)
    for item in submissions:
        revealed = reveal_submission(
            store,
            question,
            item["hotkey"],
            item["probability"],
            item["reason"],
            item["nonce"],
            now=format_utc(now_utc()),
        )
        item["revealed_at"] = revealed["revealed_at"]
        _log(f"revealed {item['hotkey']} p={item['probability']:.2f}")

    _sleep_until(resolves_at_dt + timedelta(seconds=2), poll_seconds)
    captured = now_utc()
    snapshot_suffix = f"-live-{started.strftime('%H%M%S')}"
    snapshot, snapshot_sha = collect_and_save(
        store,
        date=captured.date().isoformat(),
        netuids=[netuid],
        pairs=[],
        network=network,
        suffix=snapshot_suffix,
    )
    snapshot_path = str(store.snapshot_path(captured.date().isoformat(), snapshot_suffix))
    _log(f"snapshot {snapshot_path} sha256={snapshot_sha}")

    resolution = resolve_question(store, question, snapshot_path, now=format_utc(now_utc()))
    _log(f"resolved outcome={resolution['outcome']} observed={resolution['observed']} void={resolution['void']}")
    scores = records.score_question(store, question_id, now=format_utc(now_utc()))
    record = records.record_question(store, question_id, now=format_utc(now_utc()))
    verification = verify_question(store, question_id, now=format_utc(now_utc()))

    return {
        "ok": verification["ok"],
        "question": question.to_dict(),
        "submissions": submissions,
        "snapshot": {"path": snapshot_path, "sha256": snapshot_sha, "captured_at": snapshot["captured_at"]},
        "resolution": resolution,
        "scores": scores["scores"],
        "record_sha256": record["sha256"],
        "verify": verification,
    }
