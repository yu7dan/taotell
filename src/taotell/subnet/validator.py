"""Validator runtime: accept commits/reveals, finalize, score, set weights.

The validator is the operator authority in v1 (contract §7): it verifies
signed records, writes them to the append-only store, and only after a
resolution is finalized does it compute scores and push weights on chain.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from .canonical import SCHEMA, canonical_json, digest, format_utc, parse_utc, utc_now
from .protocol import (
    ProtocolError,
    build_commit,
    check_windows,
    seal,
    verify_record,
    verify_reveal,
)
from .scoring import ScoreRow, WeightResult, aggregate_weights, brier_bp, score_bp
from .store import RecordStore

DISPUTE_WINDOW = timedelta(hours=24)


@dataclass
class ValidatorService:
    """Pure service layer; the HTTP server and scripts call into this."""

    question: dict[str, Any]
    store: RecordStore
    operator: Any  # sr25519 Keypair of the operator/validator hotkey
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def __post_init__(self) -> None:
        check_windows(self.question)
        if self.question.get("chain_id") is None:
            raise ProtocolError("invalid_question", "question has no chain_id")

    # --- intake -----------------------------------------------------------

    def submit_commit(self, record: dict[str, Any]) -> dict[str, Any]:
        verify_record(record)
        self._require(record, "commit")
        existing = self.store.commit_for_submission(record["question_id"], record["submission_id"])
        if existing is not None:
            return existing
        closes = parse_utc(self.question["closes_at"])
        if parse_utc(record["created_at"]) >= closes:
            raise ProtocolError(
                "question_closed", "question is closed", question_id=record["question_id"]
            )
        latest = self.store.latest_commit(record["question_id"], record["miner_hotkey"], closes)
        expected_version = 1 if latest is None else int(latest["version"]) + 1
        if int(record["version"]) != expected_version:
            raise ProtocolError(
                "invalid_question",
                "commit version is not the next free version",
                expected_version=expected_version,
                received=int(record["version"]),
            )
        if latest is not None and record.get("replaces_id") != latest["id"]:
            raise ProtocolError(
                "invalid_question",
                "commit replaces_id must point at the previous version",
                previous_id=latest["id"],
            )
        with self._lock:
            self.store.append(record)
        return record

    def submit_reveal(self, record: dict[str, Any]) -> dict[str, Any]:
        verify_record(record)
        self._require(record, "reveal")
        existing = self.store.reveal_for_submission(record["question_id"], record["submission_id"])
        if existing is not None:
            return existing
        commit = self.store.commit_for_submission(record["question_id"], record["submission_id"])
        if commit is None:
            raise ProtocolError(
                "not_revealed",
                "reveal has no matching commit",
                submission_id=record["submission_id"],
            )
        closes = parse_utc(self.question["closes_at"])
        latest = self.store.latest_commit(record["question_id"], commit["miner_hotkey"], closes)
        if latest is None or latest["submission_id"] != commit["submission_id"]:
            raise ProtocolError(
                "invalid_question",
                "reveal does not target the latest commit version before close",
                expected_submission_id=None if latest is None else latest["submission_id"],
            )
        verify_reveal(commit_record=commit, reveal_record=record, question=self.question)
        with self._lock:
            self.store.append(record)
        return record

    def _require(self, record: dict[str, Any], record_type: str) -> None:
        if record.get("type") != record_type:
            raise ProtocolError("invalid_question", f"expected a {record_type} record")
        if int(record.get("schema", 0)) != SCHEMA:
            raise ProtocolError("invalid_question", "record schema must be 2")
        if record.get("question_id") != self.question["id"]:
            raise ProtocolError(
                "invalid_question",
                "record belongs to another question",
                expected=self.question["id"],
            )
        # Commits carry chain_id; reveals bind the chain through the commit
        # preimage they must match (contract §3), so only check when present.
        if record_type in ("commit", "reveal"):
            signer = (record.get("signature") or {}).get("signer_hotkey")
            if signer != record.get("miner_hotkey"):
                raise ProtocolError(
                    "invalid_question", "miner record must be signed by the miner hotkey"
                )
        if "chain_id" in record and record["chain_id"] != self.question["chain_id"]:
            raise ProtocolError(
                "invalid_question",
                "record was signed for another chain",
                expected=self.question["chain_id"],
            )

    # --- resolution and scores -------------------------------------------

    def revealed_submissions(self) -> list[dict[str, Any]]:
        """Latest valid commit per hotkey that has a matching reveal."""
        closes = parse_utc(self.question["closes_at"])
        reveals = {
            record["submission_id"]: record
            for record in self.store.records(self.question["id"], {"reveal"})
        }
        latest: dict[str, dict[str, Any]] = {}
        for commit in self.store.records(self.question["id"], {"commit"}):
            if parse_utc(commit["created_at"]) >= closes:
                continue
            hotkey = commit["miner_hotkey"]
            current = latest.get(hotkey)
            newer = current is None or int(commit["version"]) > int(current["version"])
            if newer and commit["submission_id"] in reveals:
                latest[hotkey] = commit
        return list(latest.values())

    def finalize(
        self,
        *,
        observed: dict[str, Any],
        outcome: int | None,
        anchor: dict[str, Any],
        source_snapshot: dict[str, Any],
        stakes_rao: dict[str, int],
        coldkeys: dict[str, str],
        now: datetime | None = None,
        void: bool = False,
        void_reason: str | None = None,
    ) -> dict[str, Any]:
        """Write a finalized resolution and the score set it implies."""
        moment = now or datetime.now().astimezone()
        if void and outcome is not None:
            raise ProtocolError("invalid_question", "void resolutions have outcome=null")
        if not void and outcome not in (0, 1):
            raise ProtocolError("invalid_question", "outcome must be 0 or 1")

        resolution_body = {
            "type": "resolution",
            "schema": SCHEMA,
            "question_id": self.question["id"],
            "chain_id": self.question["chain_id"],
            "anchor": anchor,
            "source_snapshot": source_snapshot,
            "observed": observed,
            "outcome": outcome,
            "void": bool(void),
            "void_reason": void_reason,
            "status": "finalized",
            "proposed_at": format_utc(moment),
            "dispute_window_ends_at": format_utc(moment + DISPUTE_WINDOW),
            "finalized_at": format_utc(moment),
            "supersedes": None,
        }
        attestation = _attest(self.operator, resolution_body)
        resolution_body["attestations"] = [attestation]
        resolution = seal(resolution_body, self.operator)
        with self._lock:
            self.store.append(resolution)

        scores: list[dict[str, Any]] = []
        if not void:
            for commit in self.revealed_submissions():
                reveal = self.store.reveal_for_submission(
                    self.question["id"], commit["submission_id"]
                )
                if reveal is None:
                    continue
                probability_bp = int(reveal["probability_bp"])
                hotkey = commit["miner_hotkey"]
                score_record = {
                    "type": "score",
                    "schema": SCHEMA,
                    "question_id": self.question["id"],
                    "chain_id": self.question["chain_id"],
                    "miner_hotkey": hotkey,
                    "probability_bp": probability_bp,
                    "outcome": int(outcome),
                    "brier_bp": brier_bp(probability_bp, int(outcome)),
                    "score_bp": score_bp(probability_bp, int(outcome)),
                    "stake_rao": str(int(stakes_rao.get(hotkey, 0))),
                    "weight_bp": 0,
                    "computed_at": format_utc(moment),
                    "resolution_id": resolution["id"],
                }
                sealed = seal(score_record, self.operator)
                with self._lock:
                    self.store.append(sealed)
                scores.append(sealed)

        return {"resolution": resolution, "scores": scores}

    # --- weights ----------------------------------------------------------

    def score_rows(self, coldkeys: dict[str, str]) -> list[ScoreRow]:
        rows: list[ScoreRow] = []
        resolutions = {
            record["id"]: record
            for record in self.store.records(self.question["id"], {"resolution"})
            if record.get("status") == "finalized"
        }
        for record in self.store.records(self.question["id"], {"score"}):
            resolution = resolutions.get(record.get("resolution_id"))
            if resolution is None:
                continue
            rows.append(
                ScoreRow(
                    question_id=record["question_id"],
                    miner_hotkey=record["miner_hotkey"],
                    coldkey=coldkeys.get(record["miner_hotkey"], record["miner_hotkey"]),
                    score_bp=int(record["score_bp"]),
                    finalized_at=parse_utc(resolution["finalized_at"]),
                    stake_rao=int(record["stake_rao"]),
                )
            )
        return rows

    def weights(self, coldkeys: dict[str, str], now: datetime | None = None) -> WeightResult:
        moment = now or datetime.now().astimezone()
        return aggregate_weights(self.score_rows(coldkeys), moment)

    def push_weights(self, chain: Any, wallet: Any, netuid: int, weights: WeightResult) -> dict[str, Any]:
        payload = chain.set_weights(netuid, weights.u16, wallet)
        return payload


def _attest(operator: Any, body: dict[str, Any]) -> dict[str, Any]:
    """Validator attestation over the resolution without the attestation list."""
    payload = canonical_json({**body, "attestations": []}).encode("utf-8")
    return {
        "scheme": "sr25519",
        "validator_hotkey": operator.ss58_address,
        "signature_hex": "0x" + bytes(operator.sign(payload)).hex(),
        "payload_sha256": digest({**body, "attestations": []}),
    }


def verify_attestation(resolution: dict[str, Any]) -> bool:
    """Check every validator attestation on a sealed resolution."""
    from bittensor.keyfiles import Keypair
    from bittensor.sp_core import CRYPTO_SR25519

    body = {
        key: value
        for key, value in resolution.items()
        if key not in ("id", "signature", "attestations")
    }
    signed = {**body, "attestations": []}
    payload = canonical_json(signed).encode("utf-8")
    attestations = resolution.get("attestations") or []
    if not attestations:
        return False
    for attestation in attestations:
        if attestation.get("scheme") != "sr25519":
            return False
        if attestation.get("payload_sha256") != digest(signed):
            return False
        try:
            public = Keypair(
                ss58_address=attestation["validator_hotkey"], crypto_type=CRYPTO_SR25519
            )
            if not public.verify(payload, bytes.fromhex(attestation["signature_hex"][2:])):
                return False
        except Exception:  # noqa: BLE001 - bad address or hex means "not attested"
            return False
    return True


# --- HTTP server -----------------------------------------------------------

ERROR_STATUS = {
    "invalid_question": HTTPStatus.BAD_REQUEST,
    "question_closed": HTTPStatus.CONFLICT,
    "already_committed": HTTPStatus.CONFLICT,
    "not_revealed": HTTPStatus.CONFLICT,
    "not_found": HTTPStatus.NOT_FOUND,
    "rate_limited": HTTPStatus.TOO_MANY_REQUESTS,
    "internal": HTTPStatus.INTERNAL_SERVER_ERROR,
}


def _ok(data: Any) -> dict[str, Any]:
    return {"ok": True, "data": data, "updated_at": utc_now(), "next_cursor": None}


def _error(code: str, message: str, **details: Any) -> dict[str, Any]:
    return {"ok": False, "error": {"code": code, "message": message, "details": details}}


class ValidatorHTTPServer:
    """Minimal HTTP surface for miners: POST /commit, POST /reveal, GET /records."""

    def __init__(self, service: ValidatorService, host: str = "127.0.0.1", port: int = 8091) -> None:
        self.service = service
        handler = _make_handler(service)
        self.httpd = ThreadingHTTPServer((host, port), handler)
        self.host = self.httpd.server_address[0]
        self.port = int(self.httpd.server_address[1])

    def serve_forever(self) -> None:
        self.httpd.serve_forever()

    def shutdown(self) -> None:
        self.httpd.shutdown()

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"


def _make_handler(service: ValidatorService) -> Callable[..., BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # keep test output clean
            return

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            if parsed.path == "/health":
                self._respond(HTTPStatus.OK, _ok({"status": "ok", "question_id": service.question["id"]}))
                return
            if parsed.path == "/records":
                query = parse_qs(parsed.query)
                question_id = (query.get("question_id") or [service.question["id"]])[0]
                records = service.store.records(question_id)
                self._respond(HTTPStatus.OK, _ok(records))
                return
            self._respond(HTTPStatus.NOT_FOUND, _error("not_found", "unknown path", path=parsed.path))

        def do_POST(self) -> None:
            parsed = urlparse(self.path)
            payload = self._read_json()
            try:
                if parsed.path == "/commit":
                    record = service.submit_commit(payload)
                elif parsed.path == "/reveal":
                    record = service.submit_reveal(payload)
                else:
                    self._respond(HTTPStatus.NOT_FOUND, _error("not_found", "unknown path", path=parsed.path))
                    return
            except ProtocolError as error:
                self._respond(
                    ERROR_STATUS.get(error.code, HTTPStatus.BAD_REQUEST),
                    _error(error.code, error.message, **error.details),
                )
                return
            except Exception as error:  # noqa: BLE001 - pragma: no cover - defensive
                self._respond(HTTPStatus.INTERNAL_SERVER_ERROR, _error("internal", str(error)))
                return
            self._respond(HTTPStatus.OK, _ok(record))

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError as error:
                raise ProtocolError("invalid_question", f"body is not JSON: {error}") from error
            if not isinstance(payload, dict):
                raise ProtocolError("invalid_question", "body must be a JSON object")
            return payload

        def _respond(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
            body = json.dumps(payload, sort_keys=True).encode("utf-8")
            self.send_response(int(status))
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    return Handler


def build_commit_for_question(
    *,
    question: dict[str, Any],
    keypair: Any,
    probability_bp: int,
    reason: str,
    nonce: str,
    created_at: datetime | None = None,
    version: int = 1,
    replaces_id: str | None = None,
) -> dict[str, Any]:
    """Convenience wrapper used by miners and replay scripts."""
    return build_commit(
        question=question,
        miner_hotkey=keypair.ss58_address,
        probability_bp=probability_bp,
        reason=reason,
        nonce=nonce,
        created_at=created_at or datetime.now().astimezone(),
        version=version,
        replaces_id=replaces_id,
        keypair=keypair,
    )
