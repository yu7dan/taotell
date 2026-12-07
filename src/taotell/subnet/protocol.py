"""Commit / reveal protocol and signed record envelopes (contract v2 §2–§4).

The module is pure: it builds and verifies records but never touches the
network, the filesystem or the chain. Time is always an explicit argument so
tests can freeze it.
"""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any

from .canonical import (
    SCHEMA,
    canonical_json,
    digest,
    parse_utc,
    sha256_hex,
)

COMMIT_DOMAIN = "taotell.commit.v2"
SIGNATURE_SCHEME = "sr25519"


class ProtocolError(ValueError):
    """A record violates the contract; ``code`` matches the API error table."""

    def __init__(self, code: str, message: str, **details: Any) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details


# --- signing ---------------------------------------------------------------


def sign_body(body: dict[str, Any], keypair: Any) -> dict[str, Any]:
    """Signature block over the canonical JSON of ``body``."""
    payload = canonical_json(body).encode("utf-8")
    signature = keypair.sign(payload)
    return {
        "scheme": SIGNATURE_SCHEME,
        "signer_hotkey": keypair.ss58_address,
        "signature_hex": "0x" + bytes(signature).hex(),
        "payload_sha256": sha256_hex(payload),
    }


def verify_body_signature(body: dict[str, Any], signature: dict[str, Any]) -> bool:
    """Check scheme, payload digest and the sr25519 signature itself."""
    from bittensor.keyfiles import Keypair
    from bittensor.sp_core import CRYPTO_SR25519

    if not isinstance(signature, dict):
        return False
    if signature.get("scheme") != SIGNATURE_SCHEME:
        return False
    hotkey = signature.get("signer_hotkey")
    signature_hex = signature.get("signature_hex") or ""
    if not isinstance(hotkey, str) or not hotkey or not signature_hex.startswith("0x"):
        return False
    payload = canonical_json(body).encode("utf-8")
    if signature.get("payload_sha256") != sha256_hex(payload):
        return False
    try:
        public = Keypair(ss58_address=hotkey, crypto_type=CRYPTO_SR25519)
        return bool(public.verify(payload, bytes.fromhex(signature_hex[2:])))
    except Exception:  # noqa: BLE001 - bad hex, bad address, unsupported crypto
        return False


def seal(record: dict[str, Any], keypair: Any) -> dict[str, Any]:
    """Content-address a record and sign it (contract §4).

    ``id`` is the digest of the record without ``id`` and ``signature``; the
    signature covers the canonical body *including* ``id``, so neither can be
    swapped afterwards.
    """
    body = {key: value for key, value in record.items() if key not in ("id", "signature")}
    body["id"] = digest(body)
    return {**body, "signature": sign_body(body, keypair)}


def verify_record(record: dict[str, Any]) -> None:
    """Raise :class:`ProtocolError` unless the record is intact and signed."""
    signature = record.get("signature")
    body = {key: value for key, value in record.items() if key not in ("id", "signature")}
    if not isinstance(record.get("id"), str):
        raise ProtocolError("invalid_question", "record has no id")
    if record["id"] != digest(body):
        raise ProtocolError("invalid_question", "record id does not match its body")
    signed_body = {**body, "id": record["id"]}
    if not verify_body_signature(signed_body, signature):
        raise ProtocolError("invalid_question", "record signature is not valid")
    actor = record.get("actor")
    if actor and signature.get("signer_hotkey") != actor:
        raise ProtocolError("invalid_question", "signer is not the record actor")


# --- commit ----------------------------------------------------------------


def commit_preimage(
    *,
    chain_id: str,
    question_id: str,
    miner_hotkey: str,
    probability_bp: int,
    reason: str,
    nonce: str,
) -> dict[str, Any]:
    return {
        "domain": COMMIT_DOMAIN,
        "chain_id": chain_id,
        "question_id": question_id,
        "miner_hotkey": miner_hotkey,
        "probability_bp": probability_bp,
        "reason": reason,
        "nonce": nonce,
    }


def commit_hash(**kwargs: Any) -> str:
    """``commit = sha256(canonical_json(preimage))``."""
    return digest(commit_preimage(**kwargs))


def new_nonce() -> str:
    """Commit nonce: 32 random bytes, lowercase hex (contract §2 preimage)."""
    return secrets.token_hex(32)


def new_submission_id() -> str:
    """Opaque 32-hex submission handle (contract §2, stable across versions)."""
    return secrets.token_hex(16)


def _check_probability(probability_bp: int) -> None:
    if not isinstance(probability_bp, int) or isinstance(probability_bp, bool):
        raise ProtocolError("invalid_question", "probability_bp must be an integer")
    if not 0 <= probability_bp <= 10000:
        raise ProtocolError(
            "invalid_question", "probability_bp must be within 0..10000", value=probability_bp
        )


def _check_nonce(nonce: str) -> None:
    if not isinstance(nonce, str) or len(nonce) != 64:
        raise ProtocolError("invalid_question", "nonce must be 32 bytes hex")
    try:
        bytes.fromhex(nonce)
    except ValueError as error:
        raise ProtocolError("invalid_question", "nonce must be lowercase hex") from error
    if nonce != nonce.lower():
        raise ProtocolError("invalid_question", "nonce must be lowercase hex")


def question_domain(question: dict[str, Any]) -> str:
    """The record domain a question declares (contract v2 §1/§7).

    One rule for every path that signs or verifies a record: a top-level
    ``chain_id`` wins; a chain-sourced question may declare it as
    ``resolution_source.chain_id``; a venue question must declare its own
    domain. Nothing is derived from a venue name and no network is assumed, so
    a domainless exchange question is refused before anything is signed.
    """
    declared = question.get("chain_id")
    source = question.get("resolution_source")
    source_chain = source.get("chain_id") if isinstance(source, dict) else None
    if declared:
        if source_chain and str(source_chain) != str(declared):
            raise ProtocolError(
                "invalid_question",
                f"question chain_id {declared!r} disagrees with "
                f"resolution_source.chain_id {source_chain!r}",
            )
        return str(declared)
    if source_chain:
        return str(source_chain)
    if isinstance(source, dict) and source.get("kind") == "exchange":
        raise ProtocolError(
            "invalid_question",
            "question has no chain_id; refusing to sign (exchange source)",
        )
    raise ProtocolError(
        "invalid_question",
        "question has no chain_id; contract v2 needs one in every signature",
    )


def build_commit(
    *,
    question: dict[str, Any],
    miner_hotkey: str,
    probability_bp: int,
    reason: str,
    nonce: str,
    created_at: datetime,
    version: int = 1,
    replaces_id: str | None = None,
    submission_id: str | None = None,
    keypair: Any,
    anchor: str = "validator_log",
    tx_hash: str | None = None,
) -> dict[str, Any]:
    """Build the Commit record of contract §2 and sign it."""
    _check_probability(probability_bp)
    _check_nonce(nonce)
    chain_id = question_domain(question)
    if created_at < parse_utc(question["opens_at"]):
        raise ProtocolError(
            "question_closed",
            "question is not open yet",
            question_id=question["id"],
            opens_at=question["opens_at"],
        )
    if created_at >= parse_utc(question["closes_at"]):
        raise ProtocolError(
            "question_closed",
            "question is closed",
            question_id=question["id"],
            closes_at=question["closes_at"],
        )
    if anchor not in ("validator_log", "chain"):
        raise ProtocolError("invalid_question", "anchor must be validator_log or chain")
    if anchor == "chain" and not tx_hash:
        raise ProtocolError("invalid_question", "anchor=chain requires tx_hash")
    record = {
        "type": "commit",
        "schema": SCHEMA,
        "question_id": question["id"],
        "submission_id": submission_id or new_submission_id(),
        "version": version,
        "replaces_id": replaces_id,
        "miner_hotkey": miner_hotkey,
        "commit": commit_hash(
            chain_id=chain_id,
            question_id=question["id"],
            miner_hotkey=miner_hotkey,
            probability_bp=probability_bp,
            reason=reason,
            nonce=nonce,
        ),
        "chain_id": chain_id,
        "tx_hash": tx_hash,
        "anchor": anchor,
        "created_at": _format(created_at),
    }
    return seal(record, keypair)


def build_reveal(
    *,
    commit_record: dict[str, Any],
    probability_bp: int,
    reason: str,
    nonce: str,
    created_at: datetime,
    miner_hotkey: str,
    keypair: Any,
) -> dict[str, Any]:
    """Build the Reveal record of contract §3 (commit hash is recomputed)."""
    _check_probability(probability_bp)
    _check_nonce(nonce)
    record = {
        "type": "reveal",
        "schema": SCHEMA,
        "question_id": commit_record["question_id"],
        "submission_id": commit_record["submission_id"],
        "miner_hotkey": miner_hotkey,
        "probability_bp": probability_bp,
        "reason": reason,
        "nonce": nonce,
        "created_at": _format(created_at),
    }
    return seal(record, keypair)


# --- verification ----------------------------------------------------------


def check_windows(question: dict[str, Any]) -> None:
    """``closes_at < reveal_ends_at < resolves_at`` (invariant §11.1)."""
    try:
        closes = parse_utc(question["closes_at"])
        reveal_ends = parse_utc(question["reveal_ends_at"])
        resolves = parse_utc(question["resolves_at"])
    except KeyError as error:
        raise ProtocolError("invalid_question", f"question misses {error.args[0]}") from error
    except ValueError as error:
        raise ProtocolError("invalid_question", str(error)) from error
    if not closes < reveal_ends < resolves:
        raise ProtocolError(
            "invalid_question",
            "closes_at < reveal_ends_at < resolves_at must hold",
            question_id=question.get("id"),
        )


def verify_reveal(
    *,
    commit_record: dict[str, Any],
    reveal_record: dict[str, Any],
    question: dict[str, Any],
) -> None:
    """The four validator checks of contract §3, or :class:`ProtocolError`."""
    verify_record(commit_record)
    verify_record(reveal_record)
    if commit_record.get("type") != "commit" or reveal_record.get("type") != "reveal":
        raise ProtocolError("invalid_question", "wrong record type")
    if reveal_record["question_id"] != commit_record["question_id"]:
        raise ProtocolError("invalid_question", "reveal belongs to another question")
    if reveal_record["miner_hotkey"] != commit_record["miner_hotkey"]:
        raise ProtocolError("invalid_question", "reveal signed by another hotkey")
    if reveal_record["submission_id"] != commit_record["submission_id"]:
        raise ProtocolError("invalid_question", "reveal targets another submission")
    expected_domain = question_domain(question)
    if commit_record.get("chain_id") != expected_domain:
        raise ProtocolError(
            "invalid_question",
            "commit signed for another chain",
            expected=expected_domain,
            found=commit_record.get("chain_id"),
        )

    recomputed = commit_hash(
        chain_id=commit_record["chain_id"],
        question_id=commit_record["question_id"],
        miner_hotkey=commit_record["miner_hotkey"],
        probability_bp=reveal_record["probability_bp"],
        reason=reveal_record["reason"],
        nonce=reveal_record["nonce"],
    )
    if recomputed != commit_record["commit"]:
        raise ProtocolError(
            "invalid_question",
            "reveal does not match the commit",
            question_id=commit_record["question_id"],
        )
    revealed_at = parse_utc(reveal_record["created_at"])
    if revealed_at < parse_utc(question["closes_at"]):
        raise ProtocolError(
            "question_closed",
            "reveal arrived before the question closed",
            closes_at=question["closes_at"],
        )
    if revealed_at >= parse_utc(question["reveal_ends_at"]):
        raise ProtocolError(
            "not_revealed",
            "reveal arrived after reveal_ends_at",
            reveal_ends_at=question["reveal_ends_at"],
        )


def _format(moment: datetime) -> str:
    from .canonical import format_utc

    return format_utc(moment)
