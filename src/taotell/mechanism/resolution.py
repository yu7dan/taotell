"""Resolution records with a dispute window (contract v2 §5).

A resolution is a signed record, not a derived file:

* it pins the source snapshot sha256 and state hash;
* chain questions pin ``chain_id``, ``block_number`` and ``block_hash``;
* exchange questions pin a ``candle_close`` anchor;
* it starts as ``proposed`` and only becomes ``finalized`` after
  ``dispute_window_ends_at``. Scores are refused before that point.

The default window is 24 hours; tests and replays pass a shorter window.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

from taotell.subnet.canonical import canonical_json, digest, format_utc, parse_utc
from taotell.subnet.protocol import seal, sign_body, verify_record

from .questions_v2 import settle
from .store import AlreadyExists, Store, read_json, unseal

DISPUTE_WINDOW = timedelta(hours=24)
MAX_SNAPSHOT_DELAY = timedelta(hours=2)
SNAPSHOT_REQUIRED_KEYS = {"schema", "date", "captured_at", "network", "chain", "subnets", "prices"}


class ResolutionError(RuntimeError):
    pass


class ResolutionTooEarly(ResolutionError):
    pass


class SnapshotTooEarly(ResolutionError):
    pass


class ResolutionNotFinal(ResolutionError):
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
    sealed = read_json(path)
    payload = unseal(sealed)
    if "netuids" not in payload:
        validate_snapshot(payload)
    return payload, sealed["sha256"]


def snapshot_path_for(store: Store, source_path: str) -> Path:
    candidate = Path(source_path)
    if candidate.is_absolute() and candidate.exists():
        return candidate
    for base in (Path.cwd(), store.root.parent, store.root):
        if (base / candidate).exists():
            return base / candidate
    # Demo data can be relocated without rewriting sealed resolution paths.
    relocated = store.root / "snapshots" / candidate.name
    if relocated.exists():
        return relocated
    raise InvalidSnapshot(f"snapshot file not found for recorded path {source_path!r}")


def _share_bp(part: Any, total: Any) -> int | None:
    if part is None or total in (None, 0):
        return None
    return int((Decimal(int(part)) * 10000 / Decimal(int(total))).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def state_from_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Normalize a v2 baseline or a v1 snapshot into the v2 selector state."""
    if "netuids" in snapshot:
        return snapshot
    netuids: dict[str, Any] = {}
    for netuid, subnet in snapshot["subnets"].items():
        errors = [subnet["error"]] if subnet.get("error") else []
        netuids[netuid] = {
            "netuid": int(netuid),
            "exists": bool(subnet.get("exists")),
            "errors": errors,
            "registered_uids": subnet.get("registered_miners"),
            "validators": subnet.get("validators"),
            "emission_sum_rao": subnet.get("emission_total_rao"),
            "emission_top1_rao": subnet.get("top1_emission_rao"),
            "emission_top1_share_bp": _share_bp(
                subnet.get("top1_emission_rao"), subnet.get("emission_total_rao")
            ),
        }
    prices: dict[str, Any] = {}
    for pair, entry in snapshot["prices"].items():
        candle_open = entry.get("candle_open") or f"{entry['date']}T00:00:00Z"
        close_e8 = entry.get("close_e8")
        if close_e8 is None and entry.get("close_raw") is not None:
            close_e8 = int((Decimal(str(entry["close_raw"])) * 10**8).quantize(Decimal(1), rounding=ROUND_HALF_UP))
        prices[pair] = {
            "exchange": entry.get("exchange", "gateio"),
            "pair": pair,
            "candle_open": candle_open,
            "close_e8": close_e8,
            "window_closed": bool(entry.get("window_closed")),
        }
    return {"netuids": netuids, "prices": prices}


def _anchor_for(question: dict[str, Any], snapshot: dict[str, Any]) -> dict[str, Any]:
    source = question["resolution_source"]
    if source["kind"] == "chain":
        chain = snapshot.get("chain") or {}
        return {
            "chain_id": source["chain_id"],
            "block_number": snapshot.get("block_number") or chain.get("block"),
            "block_hash": snapshot.get("block_hash") or chain.get("block_hash"),
        }
    return {
        "kind": "candle_close",
        "exchange": source["exchange"],
        "pair": source["pair"],
        "candle_open": source["candle_open"],
        "must_be_closed": True,
    }


def _attest(body: dict[str, Any], keypair: Any) -> dict[str, Any]:
    signed = {**body, "attestations": []}
    signature = sign_body(signed, keypair)
    return {
        "scheme": signature["scheme"],
        "validator_hotkey": signature["signer_hotkey"],
        "signature_hex": signature["signature_hex"],
        "payload_sha256": signature["payload_sha256"],
    }


def verify_attestations(record: dict[str, Any]) -> bool:
    from taotell.subnet.protocol import verify_body_signature

    body = {
        key: value
        for key, value in record.items()
        if key not in ("id", "signature", "attestations")
    }
    signed = {**body, "attestations": []}
    attestations = record.get("attestations") or []
    if not attestations:
        return False
    for attestation in attestations:
        candidate = {
            "scheme": attestation.get("scheme"),
            "signer_hotkey": attestation.get("validator_hotkey"),
            "signature_hex": attestation.get("signature_hex"),
            "payload_sha256": attestation.get("payload_sha256"),
        }
        if not verify_body_signature(signed, candidate):
            return False
    return True


def resolution_records(store: Store, question_id: str) -> list[dict[str, Any]]:
    return store.records.records(question_id, {"resolution"})


def _resolution_order(record: dict[str, Any]) -> tuple[str, int, str]:
    return (
        str(record.get("proposed_at", "")),
        1 if record.get("status") == "finalized" else 0,
        str(record.get("id", "")),
    )


def latest_resolution(store: Store, question_id: str) -> dict[str, Any] | None:
    found = sorted(resolution_records(store, question_id), key=_resolution_order)
    return found[-1] if found else None


def finalized_resolution(store: Store, question_id: str) -> dict[str, Any] | None:
    latest = latest_resolution(store, question_id)
    if latest is not None and latest.get("status") == "finalized":
        return latest
    return None


def resolve(
    store: Store,
    question: dict[str, Any],
    snapshot_file: str | Path,
    keypair: Any,
    *,
    now: str | datetime,
    supersede: bool = False,
    dispute_window: timedelta = DISPUTE_WINDOW,
) -> dict[str, Any]:
    moment = parse_utc(now) if isinstance(now, str) else now
    resolves_at = parse_utc(question["resolves_at"])
    if moment < resolves_at:
        raise ResolutionTooEarly(f"{question['id']} resolves at {question['resolves_at']}, now is {now}")
    previous = latest_resolution(store, question["id"])
    if previous is not None and not supersede:
        raise AlreadyExists(f"{question['id']} already has a resolution; use supersede for a correction")

    snapshot, snapshot_sha = load_snapshot_artifact(snapshot_file)
    captured_at = parse_utc(snapshot["captured_at"])
    if captured_at < resolves_at:
        raise SnapshotTooEarly(
            f"snapshot captured_at {snapshot['captured_at']} precedes resolves_at {question['resolves_at']}"
        )
    state = state_from_snapshot(snapshot)
    settlement = settle(question, state)

    source = question["resolution_source"]
    body = {
        "type": "resolution",
        "schema": 2,
        "question_id": question["id"],
        "chain_id": source.get("chain_id", "mainnet"),
        "anchor": _anchor_for(question, snapshot),
        "source_snapshot": {
            "path": str(snapshot_file),
            "sha256": snapshot_sha,
            "state_hash": digest(state),
        },
        "observed": {
            "raw": settlement["observed_raw"],
            "value": settlement["observed_value"],
        },
        "outcome": settlement["outcome"],
        "void": settlement["void"],
        "void_reason": settlement["void_reason"],
        "status": "proposed",
        "proposed_at": format_utc(moment),
        "dispute_window_ends_at": format_utc(moment + dispute_window),
        "finalized_at": None,
        "supersedes": None if previous is None else previous["id"],
    }
    body["attestations"] = [_attest(body, keypair)]
    record = seal(body, keypair)
    store.records.append(record)
    store.save_resolution(question["id"], record)
    store.journal_append(
        "resolution_proposed", question["id"], {"resolution_id": record["id"]}, at=format_utc(moment)
    )
    return record


def finalize(
    store: Store,
    question_id: str,
    keypair: Any,
    *,
    now: str | datetime,
) -> dict[str, Any]:
    """Promote the newest proposed resolution after its dispute window."""
    moment = parse_utc(now) if isinstance(now, str) else now
    previous = latest_resolution(store, question_id)
    if previous is None:
        raise ResolutionError(f"{question_id} has no resolution")
    if previous.get("status") == "finalized":
        return previous
    window_end = parse_utc(previous["dispute_window_ends_at"])
    if moment < window_end:
        raise ResolutionNotFinal(
            f"{question_id} dispute window ends at {previous['dispute_window_ends_at']}"
        )
    if not verify_attestations(previous):
        raise ResolutionError("proposed resolution has no valid attestation")

    body = {
        key: value
        for key, value in previous.items()
        if key not in ("id", "signature", "attestations")
    }
    body["status"] = "finalized"
    body["finalized_at"] = format_utc(moment)
    body["supersedes"] = previous["id"]
    body["attestations"] = [_attest(body, keypair)]
    record = seal(body, keypair)
    store.records.append(record)
    store.save_resolution(question_id, record)
    store.journal_append(
        "resolution_finalized", question_id, {"resolution_id": record["id"]}, at=format_utc(moment)
    )
    return record


def verify_resolution(record: dict[str, Any]) -> list[str]:
    """Re-verify a signed resolution and its attestation."""
    problems: list[str] = []
    try:
        verify_record(record)
    except Exception as exc:  # noqa: BLE001 - report, do not crash the verifier
        problems.append(f"resolution record: {exc}")
    if not verify_attestations(record):
        problems.append("resolution attests no valid validator signature")
    if record.get("void") and record.get("outcome") is not None:
        problems.append("void resolution has a non-null outcome")
    if record.get("status") == "finalized" and not record.get("finalized_at"):
        problems.append("finalized resolution has no finalized_at")
    return problems
