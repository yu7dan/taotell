"""Resolve a question against a snapshot.

A resolution is append-only and always points at the snapshot file it used,
including that file's sha256 and capture time. Missing data is VOID, never a
guess: a subnet that is not in ``NetworksAdded``, a field the snapshot does
not contain, or a price candle that is still open all produce ``void=true``.

The snapshot must be captured no earlier than ``resolves_at`` (60 s grace) and
no later than 2 h after it; later snapshots are treated as missing data.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from .canonical import parse_utc
from .question import ChainFieldRule, PriceCloseRule, Question, compare, persist
from .store import Store, unseal

MAX_SNAPSHOT_DELAY = timedelta(hours=2)
SNAPSHOT_EARLY_GRACE = timedelta(seconds=60)
SNAPSHOT_REQUIRED_KEYS = {"schema", "date", "captured_at", "network", "chain", "subnets", "prices"}


class ResolutionError(RuntimeError):
    pass


class ResolutionTooEarly(ResolutionError):
    pass


class SnapshotTooEarly(ResolutionError):
    pass


class InvalidSnapshot(ResolutionError):
    pass


def validate_snapshot(payload: dict[str, Any]) -> None:
    missing = SNAPSHOT_REQUIRED_KEYS - set(payload)
    if missing:
        raise InvalidSnapshot(f"snapshot missing keys: {sorted(missing)}")
    if payload["schema"] != 1:
        raise InvalidSnapshot(f"unsupported snapshot schema {payload['schema']!r}")
    parse_utc(payload["captured_at"])
    for netuid, subnet in payload["subnets"].items():
        if int(netuid) != subnet.get("netuid"):
            raise InvalidSnapshot(f"subnet key {netuid} != netuid {subnet.get('netuid')}")
    for pair, price in payload["prices"].items():
        if price.get("pair") != pair:
            raise InvalidSnapshot(f"price key {pair} != pair {price.get('pair')}")
        if price.get("exchange") != "gateio":
            raise InvalidSnapshot(f"unsupported exchange for {pair}: {price.get('exchange')!r}")


def load_snapshot_artifact(path: str | Path) -> tuple[dict[str, Any], str]:
    """Return (snapshot payload, snapshot sha256) after verifying the seal."""
    from .store import read_json

    sealed = read_json(path)
    payload = unseal(sealed)
    validate_snapshot(payload)
    return payload, sealed["sha256"]


def snapshot_path_for(store: Store, source_path: str) -> Path:
    """Resolve the path recorded in a Resolution to an existing file."""
    candidate = Path(source_path)
    if candidate.is_absolute() and candidate.exists():
        return candidate
    for base in (Path.cwd(), store.root.parent, store.root):
        if (base / candidate).exists():
            return base / candidate
    raise InvalidSnapshot(f"snapshot file not found for recorded path {source_path!r}")


def _chain_field_value(snapshot: dict[str, Any], rule: ChainFieldRule) -> tuple[Any, bool, str | None]:
    subnets = snapshot["subnets"]
    subnet = subnets.get(str(rule.netuid))
    if subnet is None:
        return None, True, f"netuid {rule.netuid} is missing from snapshot {snapshot['date']}"
    if not subnet.get("exists"):
        return None, True, f"netuid {rule.netuid} is not registered (NetworksAdded=false)"
    value = subnet.get(rule.field)
    if value is None:
        return None, True, f"field {rule.field} is missing for netuid {rule.netuid} in snapshot {snapshot['date']}"
    if subnet.get("error"):
        return value, True, f"snapshot recorded a field error for netuid {rule.netuid}: {subnet['error']}"
    return value, False, None


def _price_close_value(snapshot: dict[str, Any], rule: PriceCloseRule) -> tuple[Any, bool, str | None]:
    entry = snapshot["prices"].get(rule.pair)
    if entry is None:
        return None, True, f"no Gate.io candle for {rule.pair} in snapshot {snapshot['date']}"
    if entry.get("date") != rule.date:
        return None, True, f"snapshot has {rule.pair} candle {entry.get('date')}, rule needs {rule.date}"
    if not entry.get("window_closed"):
        return None, True, f"{rule.pair} candle for {rule.date} is still open"
    return entry.get("close"), False, None


def evaluate(rule: ChainFieldRule | PriceCloseRule, snapshot: dict[str, Any]) -> tuple[Any, int | None, bool, str | None]:
    """Return (observed, outcome, void, note)."""
    if isinstance(rule, ChainFieldRule):
        observed, void, note = _chain_field_value(snapshot, rule)
        comparison_value = observed
    else:
        observed, void, note = _price_close_value(snapshot, rule)
        entry = snapshot["prices"].get(rule.pair, {})
        comparison_value = Decimal(str(entry["close_raw"])) if entry.get("close_raw") else observed
    if void:
        return observed, None, True, note
    outcome = 1 if compare(rule.op, comparison_value, rule.threshold) else 0
    return observed, outcome, False, None


def _ensure_resolving(store: Store, question: Question, now: str) -> None:
    if question.status == "open":
        question.transition("locked", now)
        persist(store, question)
    if question.status == "locked":
        question.transition("resolving", now)
        persist(store, question)


def resolve(
    store: Store,
    question: Question,
    snapshot_file: str | Path,
    *,
    now: str,
    supersede: bool = False,
) -> dict[str, Any]:
    now_dt = parse_utc(now)
    resolves_at = parse_utc(question.resolves_at)
    if now_dt < resolves_at:
        raise ResolutionTooEarly(f"{question.id} resolves at {question.resolves_at}, now is {now}")
    already_resolved = question.status in ("resolved", "void")
    previous_sha = None
    if store.resolution_path(question.id).exists():
        if not supersede:
            from .store import AlreadyExists

            raise AlreadyExists(f"{question.id} already has a resolution; use supersede for a correction")
        from .store import read_json

        previous_sha = read_json(store.resolution_path(question.id))["sha256"]
    if question.status not in ("open", "locked", "resolving") and not (
        supersede and already_resolved
    ):
        raise ResolutionError(f"{question.id} is {question.status}; cannot resolve")

    snapshot, snapshot_sha = load_snapshot_artifact(snapshot_file)
    captured_at = parse_utc(snapshot["captured_at"])
    if captured_at < resolves_at - SNAPSHOT_EARLY_GRACE:
        raise SnapshotTooEarly(
            f"snapshot captured_at {snapshot['captured_at']} precedes resolves_at {question.resolves_at}"
        )
    if snapshot["date"] != resolves_at.date().isoformat():
        raise InvalidSnapshot(
            f"snapshot date {snapshot['date']} != UTC date of resolves_at ({resolves_at.date()})"
        )
    if isinstance(question.resolution_rule, ChainFieldRule) and not snapshot["chain"].get("finalized"):
        raise InvalidSnapshot("chain snapshot is not from a finalized block")

    if not already_resolved:
        _ensure_resolving(store, question, now)

    observed, outcome, void, note = evaluate(question.resolution_rule, snapshot)
    if captured_at > resolves_at + MAX_SNAPSHOT_DELAY:
        void = True
        outcome = None
        note = (
            f"snapshot captured_at {snapshot['captured_at']} is more than 2h after resolves_at "
            f"{question.resolves_at}"
        )

    payload = {
        "question_id": question.id,
        "resolved_at": now,
        "source": {
            "kind": "snapshot",
            "path": str(snapshot_file),
            "sha256": snapshot_sha,
            "captured_at": snapshot["captured_at"],
        },
        "observed": observed,
        "outcome": outcome,
        "void": void,
        "note": note,
        "supersedes": previous_sha,
    }
    sha = store.save_resolution(payload, supersede=supersede)
    payload["sha256"] = sha

    target = "void" if void else "resolved"
    if already_resolved:
        question.status = target
    else:
        question.transition(target, now)
    persist(store, question)
    store.journal_append(
        "resolved",
        question.id,
        {
            "outcome": outcome,
            "void": void,
            "observed": observed,
            "snapshot_sha256": snapshot_sha,
            "note": note,
            "supersedes": previous_sha,
            "resolution_sha256": sha,
        },
        at=now,
    )
    return payload

