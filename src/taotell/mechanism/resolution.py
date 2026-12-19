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
from pathlib import Path
from typing import Any

from taotell.subnet.canonical import digest, format_utc, parse_utc
from taotell.subnet.protocol import seal, sign_body, verify_record

from .canonical import sha256_file
from .questions_v2 import settle, state_from_snapshot, validate_question_document
from .store import AlreadyExists, Store, read_json, unseal
from .submission import question_chain_id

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


def load_snapshot_artifact(path: str | Path) -> tuple[dict[str, Any], str, str]:
    """Return ``(document, file_sha256, state_hash)`` for sealed or plain files.

    Sealed mechanism artifacts keep the historical ``digest(state)`` state
    hash. A plain schema-2 runtime snapshot uses the core snapshot convention:
    ``chain_id`` + ``anchor`` + ``queries`` + uid-sorted ``metagraph``.
    """
    raw = read_json(path)
    if "sha256" in raw:
        payload = unseal(raw)
        if "netuids" not in payload:
            validate_snapshot(payload)
        return payload, raw["sha256"], digest(state_from_snapshot(payload))

    payload = raw
    file_sha = sha256_file(path)
    if payload.get("schema") == 2 and {"queries", "metagraph", "anchor"} <= set(payload):
        from taotell.subnet.snapshot import Snapshot

        snapshot = Snapshot.load(path)
        return payload, file_sha, snapshot.state_hash
    if "subnets" in payload:
        validate_snapshot(payload)
        return payload, file_sha, digest(state_from_snapshot(payload))
    raise InvalidSnapshot(
        "unsupported plain snapshot shape: expected schema-2 queries/metagraph/anchor "
        "or a legacy schema-1 subnets/prices document"
    )


def snapshot_path_for(store: Store, source_path: str) -> Path:
    candidate = Path(source_path)
    if candidate.is_absolute() and candidate.exists():
        return candidate
    for base in (Path.cwd(), store.root.parent, store.root):
        if (base / candidate).exists():
            return base / candidate
    # A store can be relocated (copied into the repository, cloned onto another
    # machine) without rewriting the signed resolution that recorded the path.
    # The file is still pinned by the sha256 in that record, so finding it under
    # this store by its position below ``snapshots/`` or by its name is safe.
    parts = candidate.parts
    if "snapshots" in parts:
        index = len(parts) - 1 - parts[::-1].index("snapshots")
        relocated = store.root.joinpath("snapshots", *parts[index + 1 :])
        if relocated.exists():
            return relocated
    relocated = store.root / "snapshots" / candidate.name
    if relocated.exists():
        return relocated
    matches = sorted((store.root / "snapshots").rglob(candidate.name))
    if len(matches) == 1:
        return matches[0]
    raise InvalidSnapshot(f"snapshot file not found for recorded path {source_path!r}")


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
    validate_question_document(question)
    resolves_at = parse_utc(question["resolves_at"])
    if moment < resolves_at:
        raise ResolutionTooEarly(f"{question['id']} resolves at {question['resolves_at']}, now is {now}")
    previous = latest_resolution(store, question["id"])
    if previous is not None and not supersede:
        raise AlreadyExists(f"{question['id']} already has a resolution; use supersede for a correction")

    snapshot, snapshot_sha, snapshot_state_hash = load_snapshot_artifact(snapshot_file)
    captured_at = parse_utc(snapshot["captured_at"])
    if captured_at < resolves_at:
        raise SnapshotTooEarly(
            f"snapshot captured_at {snapshot['captured_at']} precedes resolves_at {question['resolves_at']}"
        )
    state = state_from_snapshot(snapshot)
    settlement = settle(question, state, validate=False)

    # The record domain is the question's frozen ``chain_id``; there is no
    # fallback to a network here. An exchange question declares the network its
    # records belong to, just like a chain question (contract v2 §1/§7).
    chain_id = question_chain_id(question)
    body = {
        "type": "resolution",
        "schema": 2,
        "question_id": question["id"],
        "chain_id": chain_id,
        "anchor": _anchor_for(question, snapshot),
        "source_snapshot": {
            "path": str(snapshot_file),
            "sha256": snapshot_sha,
            "state_hash": snapshot_state_hash,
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
