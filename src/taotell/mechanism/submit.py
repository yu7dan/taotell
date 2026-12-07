"""Accept a browser-signed receipt: ``taotell miner submit --file receipt.json``.

The console (``/mine``) is a signing surface, not a submitter. It builds the
canonical Commit/Reveal body exactly as :mod:`taotell.subnet.protocol` does,
has the hotkey in the Polkadot.js extension sign it, and writes a receipt file.
This module is the other half of that contract: it trusts nothing in the
receipt except the signature, and it re-derives every rule from the frozen
question in the store.

A receipt is::

    {
      "kind": "taotell.receipt.v1",
      "schema": 1,
      "receipt_id": "sha256:<digest of the whole signed record>",
      "network": {"question_chain_id": ..., "question_genesis_hash": ..., ...},
      "record": {...contract v2 record with id and sr25519 signature...},
      "preimage": {...commit preimage, commit receipts only...}
    }

The commit record carries only ``commit = sha256(canonical(preimage))``; the
preimage is what the reveal needs (``nonce``, ``reason``, ``probability_bp``).
The receipt therefore carries it, and the first thing this module checks is
that hashing that preimage reproduces the signed ``commit`` field. A receipt
whose preimage was edited fails before anything is written.

What is checked, in order: the envelope, the record id and sr25519 signature
against the hotkey inside the record, the question in the store, its record
domain, the window stamped in the record, the **arrival** time, duplicates, and
the commit/reveal link. Nothing is appended unless every check passes.

Arrival matters because ``created_at`` is chosen by the signer. The record
timestamp is what scoring uses, but it is not proof of when the signature was
made, so this command is also the time gate for the only documented ingestion
path: a commit that reaches the store after ``closes_at`` (plus a small clock
drift tolerance) and a reveal that arrives after ``reveal_ends_at`` are refused
even when the record itself claims to be inside the window.

The domain is not decided here. :func:`taotell.subnet.protocol.question_domain`
owns the rule — a top-level ``chain_id``, else ``resolution_source.chain_id``,
else a refusal — and this module only maps its refusal to a receipt error, so a
console receipt can never be accepted on a domain ``build_commit`` would not
sign.
"""

from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path
from typing import Any

from taotell.subnet.canonical import digest, format_utc, parse_utc, utc_now
from taotell.subnet.protocol import (
    COMMIT_DOMAIN,
    ProtocolError,
    question_domain,
    verify_body_signature,
    verify_record,
    verify_reveal,
)

from .store import Store, StoreError, safe_hotkey, safe_question_id
from .submission import protocol_question

RECEIPT_KIND = "taotell.receipt.v1"
RECEIPT_SCHEMA = 1

#: How late a receipt may arrive and still be accepted. The window check uses
#: the signer's own ``created_at`` for the record, so arrival is the only clock
#: this side controls; a couple of minutes covers honest clock drift and a slow
#: copy of the file, and nothing more.
ARRIVAL_TOLERANCE_MINUTES = 2

RECEIPT_FIELDS = ("kind", "schema", "receipt_id", "network", "record", "preimage")
NETWORK_FIELDS = (
    "question_chain_id",
    "question_genesis_hash",
    "question_label",
    "scoring_chain_id",
    "scoring_netuid",
    "scoring_genesis_hash",
)
COMMIT_FIELDS = (
    "type",
    "schema",
    "question_id",
    "submission_id",
    "version",
    "replaces_id",
    "miner_hotkey",
    "commit",
    "chain_id",
    "tx_hash",
    "anchor",
    "created_at",
)
REVEAL_FIELDS = (
    "type",
    "schema",
    "question_id",
    "submission_id",
    "miner_hotkey",
    "probability_bp",
    "reason",
    "nonce",
    "created_at",
)
PREIMAGE_FIELDS = (
    "domain",
    "chain_id",
    "question_id",
    "miner_hotkey",
    "probability_bp",
    "reason",
    "nonce",
)


class ReceiptError(ValueError):
    """A receipt the CLI refuses; ``code`` is stable, ``message`` is for humans."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def read_receipt(path: str | Path) -> dict[str, Any]:
    path = Path(path)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as error:
        raise ReceiptError("missing_file", f"no receipt at {path}") from error
    except json.JSONDecodeError as error:
        raise ReceiptError("invalid_receipt", f"{path} is not JSON: {error}") from error
    if not isinstance(payload, dict):
        raise ReceiptError("invalid_receipt", f"{path} does not hold a JSON object")
    return payload


def _missing(mapping: dict[str, Any], fields: tuple[str, ...]) -> list[str]:
    return [field for field in fields if field not in mapping]


def _check_envelope(receipt: dict[str, Any]) -> None:
    extra = sorted(set(receipt) - set(RECEIPT_FIELDS))
    if extra:
        raise ReceiptError("invalid_receipt", f"receipt has unexpected fields: {', '.join(extra)}")
    missing = _missing(receipt, ("kind", "schema", "receipt_id", "record"))
    if missing:
        raise ReceiptError("invalid_receipt", f"receipt is missing: {', '.join(missing)}")
    if receipt["kind"] != RECEIPT_KIND:
        raise ReceiptError(
            "invalid_receipt",
            f"receipt kind is {receipt['kind']!r}; this CLI reads {RECEIPT_KIND!r} "
            "(printed by the miner console on /mine)",
        )
    if receipt["schema"] != RECEIPT_SCHEMA:
        raise ReceiptError("invalid_receipt", f"receipt schema is {receipt['schema']!r}")
    network = receipt.get("network")
    if network is not None:
        if not isinstance(network, dict):
            raise ReceiptError("invalid_receipt", "receipt network block is not an object")
        extra_network = sorted(set(network) - set(NETWORK_FIELDS))
        if extra_network:
            raise ReceiptError(
                "invalid_receipt", f"receipt network has unexpected fields: {', '.join(extra_network)}"
            )


def _check_record(record: dict[str, Any]) -> None:
    """Record shape, id digest and sr25519 signature; no store access yet."""
    if record.get("type") not in ("commit", "reveal"):
        raise ReceiptError("invalid_receipt", "receipt record is neither a commit nor a reveal")
    if record.get("schema") != 2:
        raise ReceiptError("invalid_receipt", f"record schema is {record.get('schema')!r}; contract 2 only")
    fields = COMMIT_FIELDS if record["type"] == "commit" else REVEAL_FIELDS
    extra = sorted(set(record) - set(fields) - {"id", "signature"})
    if extra:
        raise ReceiptError("invalid_receipt", f"record has unexpected fields: {', '.join(extra)}")
    missing = _missing(record, fields + ("id", "signature"))
    if missing:
        raise ReceiptError("invalid_receipt", f"record is missing: {', '.join(missing)}")

    body = {key: value for key, value in record.items() if key not in ("id", "signature")}
    if record["id"] != digest(body):
        raise ReceiptError(
            "bad_record_id",
            "the record id does not match the hash of its body: the file was edited after it was signed",
        )
    signed_body = {**body, "id": record["id"]}
    signature = record["signature"]
    if not isinstance(signature, dict):
        raise ReceiptError("invalid_receipt", "record signature block is not an object")
    if signature.get("scheme") != "sr25519":
        raise ReceiptError(
            "wrong_scheme", f"signature scheme is {signature.get('scheme')!r}; TaoTell records are sr25519"
        )
    if signature.get("signer_hotkey") != record["miner_hotkey"]:
        raise ReceiptError(
            "wrong_hotkey",
            "the signature was made by "
            f"{signature.get('signer_hotkey')!r} but the record names {record['miner_hotkey']!r}",
        )
    if not verify_body_signature(signed_body, signature):
        raise ReceiptError(
            "bad_signature",
            "the sr25519 signature does not verify over the canonical payload bytes. "
            "The payload hash in the receipt is checked first, so this is either a different "
            "key or an extension that wrapped the bytes before signing (the CLI signs and "
            "verifies the bare canonical JSON); if you have the hotkey on disk, re-commit "
            "with `taotell miner commit`.",
        )
    try:
        verify_record(record)
    except ProtocolError as error:  # pragma: no cover - covered by the checks above
        raise ReceiptError("bad_signature", f"record does not verify: {error.message}") from error
    safe_hotkey(record["miner_hotkey"])
    submission_id = record["submission_id"]
    if not isinstance(submission_id, str) or not re.fullmatch(r"[0-9a-f]{32}", submission_id):
        raise ReceiptError(
            "invalid_receipt",
            "submission_id must be the contract's 32 lowercase hex characters; the console mints it",
        )
    try:
        parse_utc(record["created_at"])
    except (TypeError, ValueError) as error:
        raise ReceiptError(
            "invalid_receipt",
            f"created_at {record['created_at']!r} is not an RFC3339 UTC timestamp with a Z suffix",
        ) from error


def _check_preimage(receipt: dict[str, Any], record: dict[str, Any]) -> dict[str, Any] | None:
    """Bind the commit preimage in the receipt to the signed ``commit`` field."""
    if record["type"] != "commit":
        if "preimage" in receipt:
            raise ReceiptError("invalid_receipt", "a reveal receipt carries no preimage block")
        return None
    preimage = receipt.get("preimage")
    if not isinstance(preimage, dict):
        raise ReceiptError(
            "invalid_receipt",
            "a commit receipt must carry the preimage (probability, reason, nonce) or the reveal is impossible",
        )
    extra = sorted(set(preimage) - set(PREIMAGE_FIELDS))
    if extra:
        raise ReceiptError("invalid_receipt", f"preimage has unexpected fields: {', '.join(extra)}")
    missing = _missing(preimage, PREIMAGE_FIELDS)
    if missing:
        raise ReceiptError("invalid_receipt", f"preimage is missing: {', '.join(missing)}")
    if preimage["domain"] != COMMIT_DOMAIN:
        raise ReceiptError(
            "preimage_mismatch",
            f"the preimage signs domain {preimage['domain']!r}, but a TaoTell commit is "
            f"{COMMIT_DOMAIN!r}; a reveal recomputes the hash with that constant, so this forecast "
            "could never be revealed",
        )
    for field in ("chain_id", "question_id", "miner_hotkey"):
        if preimage[field] != record[field]:
            raise ReceiptError(
                "preimage_mismatch",
                f"preimage {field} is {preimage[field]!r} but the signed record says {record[field]!r}",
            )
    _check_forecast(preimage["probability_bp"], preimage["reason"], preimage["nonce"], prefix="preimage")
    try:
        recomputed = digest(preimage)
    except (TypeError, ValueError) as error:
        raise ReceiptError("invalid_receipt", f"preimage does not hash: {error}") from error
    if recomputed != record["commit"]:
        raise ReceiptError(
            "preimage_mismatch",
            "the preimage in the receipt does not hash to the commit in the signed record: "
            "probability, reason or nonce was edited after signing",
        )
    return preimage


def _check_forecast(probability_bp: Any, reason: Any, nonce: Any, *, prefix: str = "record") -> None:
    if not isinstance(probability_bp, int) or isinstance(probability_bp, bool):
        raise ReceiptError("invalid_receipt", f"{prefix} probability_bp must be an integer")
    if not 0 <= probability_bp <= 10000:
        raise ReceiptError("invalid_receipt", f"{prefix} probability_bp {probability_bp} is outside 0..10000")
    if not isinstance(reason, str) or not reason.strip():
        raise ReceiptError("invalid_receipt", f"{prefix} reason must be a non-empty string")
    if len(reason) > 500:
        raise ReceiptError("invalid_receipt", f"{prefix} reason is longer than 500 characters")
    if not isinstance(nonce, str) or len(nonce) != 64:
        raise ReceiptError("invalid_receipt", f"{prefix} nonce must be 64 hex characters")
    try:
        bytes.fromhex(nonce)
    except ValueError as error:
        raise ReceiptError("invalid_receipt", f"{prefix} nonce is not hex") from error
    if nonce != nonce.lower():
        raise ReceiptError("invalid_receipt", f"{prefix} nonce must be lowercase hex")


def _check_question(
    store: Store, record: dict[str, Any], receipt: dict[str, Any]
) -> tuple[dict[str, Any], str]:
    """Load the frozen question and resolve its record domain with the one rule.

    ``protocol.question_domain`` owns the precedence — top-level ``chain_id``,
    then ``resolution_source.chain_id``, then a refusal — so this command cannot
    drift from ``build_commit`` or from ``verify``. Nothing here re-implements it.
    """
    question_id = record["question_id"]
    try:
        safe_question_id(question_id)
        if not store.question_path(question_id).exists():
            raise ReceiptError(
                "unknown_question",
                f"question {question_id} is not in the store at {store.root}; "
                "the receipt was made for a question this store does not hold",
            )
        question = store.load_question(question_id)
    except ReceiptError:
        raise
    except (StoreError, ValueError) as error:
        raise ReceiptError("unknown_question", f"question {question_id} cannot be read: {error}") from error

    try:
        domain = question_domain(question)
    except ProtocolError as error:
        raise ReceiptError(
            "no_question_domain",
            f"question {question_id} declares no usable record domain: {error.message}. "
            "Contract v2 signs a chain_id in every record, so there is nothing to verify against.",
        ) from error

    declared = (receipt.get("network") or {}).get("question_chain_id")
    if declared is not None and declared != domain:
        raise ReceiptError(
            "wrong_chain_domain",
            f"the receipt was signed for chain {declared!r} but the frozen question signs on {domain!r}",
        )
    if record["type"] == "commit" and record["chain_id"] != domain:
        raise ReceiptError(
            "wrong_chain_domain",
            f"the commit signs chain {record['chain_id']!r} but the frozen question signs on {domain!r}; "
            "signatures are bound to the question's record domain, not to the scoring subnet",
        )
    return question, domain


def _check_window(question: dict[str, Any], record: dict[str, Any]) -> None:
    created = parse_utc(record["created_at"])
    if record["type"] == "commit":
        opens = parse_utc(question["opens_at"])
        closes = parse_utc(question["closes_at"])
        if created < opens:
            raise ReceiptError(
                "question_not_open",
                f"the commit is stamped {record['created_at']}, before the window opens at {question['opens_at']}",
            )
        if created >= closes:
            raise ReceiptError(
                "question_closed",
                f"the commit is stamped {record['created_at']}, at or after closes_at {question['closes_at']}",
            )
        return
    closes = parse_utc(question["closes_at"])
    reveal_ends = parse_utc(question["reveal_ends_at"])
    if created < closes:
        raise ReceiptError(
            "reveal_not_open",
            f"the reveal is stamped {record['created_at']}, before closes_at {question['closes_at']}",
        )
    if created >= reveal_ends:
        raise ReceiptError(
            "reveal_closed",
            f"the reveal is stamped {record['created_at']}, at or after reveal_ends_at {question['reveal_ends_at']}",
        )


def _check_arrival(question: dict[str, Any], record: dict[str, Any], now: str | None) -> str:
    """Refuse a receipt that arrives after the window, whatever it claims.

    ``created_at`` is signed by the miner, so it can say anything; the arrival
    clock is the one the store owns. A commit is refused from ``closes_at`` and
    a reveal from ``reveal_ends_at``, each plus :data:`ARRIVAL_TOLERANCE_MINUTES`
    of clock-drift tolerance.
    """
    received = parse_utc(now or utc_now())
    cutoff = parse_utc(
        question["closes_at"] if record["type"] == "commit" else question["reveal_ends_at"]
    )
    limit = cutoff + timedelta(minutes=ARRIVAL_TOLERANCE_MINUTES)
    if received >= limit:
        window = "closes_at" if record["type"] == "commit" else "reveal_ends_at"
        raise ReceiptError(
            "too_late",
            f"the {record['type']} arrived at {format_utc(received)}, after {window} "
            f"{format_utc(cutoff)} plus {ARRIVAL_TOLERANCE_MINUTES} minutes of clock-drift tolerance. "
            "The signed created_at says otherwise, but that timestamp is chosen by the signer and is "
            "not evidence of when it was signed: the CLI is the arrival-time gate, so nothing was written.",
        )
    return format_utc(received)


def _check_commit_record(record: dict[str, Any], domain: str) -> None:
    if record["version"] != 1 or record["replaces_id"] is not None:
        raise ReceiptError(
            "invalid_receipt",
            "a console receipt is always version 1 with no predecessor; a re-commit must be signed "
            "by `taotell miner commit`, which owns the version chain",
        )
    if record["anchor"] != "validator_log" or record["tx_hash"] is not None:
        raise ReceiptError(
            "invalid_receipt",
            "a console commit is anchored to the validator log; anchor=chain and tx_hash need a chain "
            "anchor the browser cannot produce",
        )
    if record["chain_id"] != domain:
        raise ReceiptError("wrong_chain_domain", "commit chain_id does not match the frozen question")


def _check_duplicates(store: Store, record: dict[str, Any]) -> None:
    question_id = record["question_id"]
    hotkey = record["miner_hotkey"]
    stored = store.records.records(question_id)
    if any(item.get("id") == record["id"] for item in stored):
        raise ReceiptError(
            "duplicate",
            f"record {record['id'][:20]}… is already in the store; nothing was written",
        )
    if record["type"] == "commit":
        same_handle = [
            item for item in stored if item.get("submission_id") == record["submission_id"]
        ]
        if same_handle:
            raise ReceiptError(
                "duplicate",
                f"submission_id {record['submission_id']} is already used on {question_id}",
            )
        earlier = [item for item in stored if item.get("type") == "commit" and item.get("miner_hotkey") == hotkey]
        if earlier:
            raise ReceiptError(
                "duplicate",
                f"hotkey {hotkey} already committed on {question_id} (version "
                f"{max(int(item['version']) for item in earlier)}). A console receipt is version 1; "
                "use `taotell miner commit` to sign a replacement version.",
            )
        return
    existing = store.records.reveal_for_submission(question_id, record["submission_id"])
    if existing is not None:
        raise ReceiptError(
            "duplicate",
            f"submission_id {record['submission_id']} already has reveal {existing['id'][:20]}…",
        )


def _check_reveal_link(
    store: Store, question: dict[str, Any], domain: str, record: dict[str, Any]
) -> dict[str, Any]:
    from .submission import pair_problem

    _check_forecast(record["probability_bp"], record["reason"], record["nonce"])
    commit_record = store.records.commit_for_submission(question["id"], record["submission_id"])
    if commit_record is None:
        raise ReceiptError(
            "no_commit",
            f"no commit with submission_id {record['submission_id']} is stored for {question['id']}; "
            "submit the commit receipt first (or check you are pointing at the right store)",
        )
    if commit_record.get("miner_hotkey") != record["miner_hotkey"]:
        raise ReceiptError(
            "no_commit",
            f"submission {record['submission_id']} belongs to hotkey "
            f"{commit_record.get('miner_hotkey')}, not {record['miner_hotkey']}",
        )
    latest = store.records.latest_commit(
        question["id"], record["miner_hotkey"], parse_utc(question["closes_at"])
    )
    if latest is None or latest.get("id") != commit_record.get("id"):
        raise ReceiptError(
            "stale_commit",
            "the reveal must target the latest commit version before closes_at; a newer version exists",
        )
    if commit_record.get("chain_id") != domain:
        raise ReceiptError(
            "wrong_chain_domain",
            f"the stored commit signs chain {commit_record.get('chain_id')!r}, not {domain!r}",
        )
    try:
        verify_reveal(commit_record=commit_record, reveal_record=record, question=protocol_question(question))
    except ProtocolError as error:
        raise ReceiptError("reveal_mismatch", f"the reveal does not pair with the commit: {error.message}") from error
    problem = pair_problem(question, commit_record, record)
    if problem:
        raise ReceiptError("reveal_mismatch", problem)
    return commit_record


def submit_receipt(
    store: Store, receipt: dict[str, Any], *, now: str | None = None
) -> dict[str, Any]:
    """Verify one receipt and append its record. Returns a JSON-ready summary.

    ``now`` is the arrival clock, RFC3339 UTC; omit it for the real one. Tests
    and replays pin it, because arrival time is a check, not decoration.
    """
    _check_envelope(receipt)
    record = receipt["record"]
    if not isinstance(record, dict):
        raise ReceiptError("invalid_receipt", "receipt record is not an object")
    _check_record(record)
    if receipt["receipt_id"] != digest(record):
        raise ReceiptError(
            "bad_receipt_id",
            "the receipt_id does not match the signed record it carries; the file was edited",
        )
    preimage = _check_preimage(receipt, record)
    question, domain = _check_question(store, record, receipt)
    _check_window(question, record)
    received_at = _check_arrival(question, record, now)
    if record["type"] == "commit":
        _check_commit_record(record, domain)
    _check_duplicates(store, record)
    commit_record = (
        _check_reveal_link(store, question, domain, record) if record["type"] == "reveal" else None
    )

    store.records.append(record)
    store.journal_append(
        record["type"],
        record["question_id"],
        {
            "miner_hotkey": record["miner_hotkey"],
            "submission_id": record["submission_id"],
            "via": "console_receipt",
        },
        at=record["created_at"],
    )

    path = store.root / "records" / record["question_id"] / f"{record['id']}.json"
    summary: dict[str, Any] = {
        "type": record["type"],
        "question_id": record["question_id"],
        "record_id": record["id"],
        "miner_hotkey": record["miner_hotkey"],
        "submission_id": record["submission_id"],
        "chain_id": commit_record["chain_id"] if commit_record else domain,
        "created_at": record["created_at"],
        "received_at": received_at,
        "path": str(path),
        "store": str(store.root),
    }
    if record["type"] == "commit":
        summary["version"] = record["version"]
        summary["commit"] = record["commit"]
        summary["nonce"] = preimage["nonce"] if preimage else None
        summary["probability_bp"] = preimage["probability_bp"] if preimage else None
        summary["note"] = (
            "keep this receipt: the reveal needs submission_id and nonce, and losing them makes "
            "the forecast unrevealable"
        )
    else:
        summary["commit_id"] = commit_record["id"] if commit_record else None
        summary["probability_bp"] = record["probability_bp"]
    return summary


def submit_file(store: Store, path: str | Path, *, now: str | None = None) -> dict[str, Any]:
    return submit_receipt(store, read_receipt(path), now=now)
