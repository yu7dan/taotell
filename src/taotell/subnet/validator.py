"""Validator runtime: accept commits/reveals, resolve, finalize, score, weight.

Lifecycle (contract v2 §5):

    commit  ->  reveal  ->  resolution.proposed  ->  resolution.finalized  ->  score

Nothing is mutated: finalization writes a *new* resolution record with
``status=finalized`` that ``supersedes`` the proposed one, and scores are only
written after that. Scores are per question; weights are aggregated across every
finalized question in the store (contract §6), so the five-question eligibility
gate is evaluated on real history rather than on one question.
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
from .snapshot import Snapshot
from .store import RecordStore

DEFAULT_DISPUTE_WINDOW = timedelta(hours=24)


@dataclass
class ValidatorService:
    """Pure service layer; the HTTP server and scripts call into this."""

    question: dict[str, Any]
    store: RecordStore
    operator: Any  # sr25519 Keypair of the operator/validator hotkey
    dispute_window: timedelta = DEFAULT_DISPUTE_WINDOW
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def __post_init__(self) -> None:
        check_windows(self.question)
        if self.question.get("chain_id") is None:
            raise ProtocolError("invalid_question", "question has no chain_id")
        if self.dispute_window < timedelta(0):
            raise ProtocolError("invalid_question", "dispute window cannot be negative")

    # --- intake -----------------------------------------------------------

    def submit_commit(self, record: dict[str, Any]) -> dict[str, Any]:
        verify_record(record)
        self._require(record, "commit")
        existing = self.store.commit_for_submission(record["question_id"], record["submission_id"])
        if existing is not None:
            return existing
        self._require_open(parse_utc(record["created_at"]))
        latest = self.store.latest_commit(
            record["question_id"], record["miner_hotkey"], parse_utc(self.question["closes_at"])
        )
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
        latest = self.store.latest_commit(
            record["question_id"], commit["miner_hotkey"], parse_utc(self.question["closes_at"])
        )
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
        if record_type in ("commit", "reveal"):
            signer = (record.get("signature") or {}).get("signer_hotkey")
            if signer != record.get("miner_hotkey"):
                raise ProtocolError(
                    "invalid_question", "miner record must be signed by the miner hotkey"
                )
        # Commits carry chain_id; reveals bind the chain through the commit
        # preimage they must match (contract §3), so only check when present.
        if "chain_id" in record and record["chain_id"] != self.question["chain_id"]:
            raise ProtocolError(
                "invalid_question",
                "record was signed for another chain",
                expected=self.question["chain_id"],
            )

    def _require_open(self, moment: datetime) -> None:
        if moment < parse_utc(self.question["opens_at"]):
            raise ProtocolError(
                "question_closed",
                "question is not open yet",
                question_id=self.question["id"],
                opens_at=self.question["opens_at"],
            )
        if moment >= parse_utc(self.question["closes_at"]):
            raise ProtocolError(
                "question_closed",
                "question is closed",
                question_id=self.question["id"],
                closes_at=self.question["closes_at"],
            )

    # --- revealed submissions ---------------------------------------------

    def revealed_submissions(
        self, question_id: str | None = None
    ) -> list[tuple[dict[str, Any], dict[str, Any]]]:
        """``(commit, reveal)`` for the latest commit before close that was revealed.

        A newer commit without a reveal invalidates the older revealed version,
        because the latest version before close is the only scoreable one.
        """
        question_id = question_id or self.question["id"]
        question = self._question(question_id)
        closes = parse_utc(question["closes_at"])
        reveals = {
            record["submission_id"]: record
            for record in self.store.records(question_id, {"reveal"})
        }
        latest: dict[str, dict[str, Any]] = {}
        for commit in self.store.records(question_id, {"commit"}):
            if parse_utc(commit["created_at"]) >= closes:
                continue
            hotkey = commit["miner_hotkey"]
            current = latest.get(hotkey)
            newer = current is None or int(commit["version"]) > int(current["version"])
            if newer:
                latest[hotkey] = commit
        pairs = []
        for commit in latest.values():
            reveal = reveals.get(commit["submission_id"])
            if reveal is not None:
                pairs.append((commit, reveal))
        pairs.sort(key=lambda pair: pair[0]["miner_hotkey"])
        return pairs

    def _question(self, question_id: str) -> dict[str, Any]:
        if question_id == self.question["id"]:
            return self.question
        path = self.store.root / "questions" / f"{question_id}.json"
        if not path.exists():
            raise ProtocolError("not_found", "unknown question", question_id=question_id)
        return json.loads(path.read_text(encoding="utf-8"))

    # --- resolution lifecycle ---------------------------------------------

    def resolutions(self, question_id: str | None = None) -> list[dict[str, Any]]:
        return self.store.records(question_id or self.question["id"], {"resolution"})

    def finalized_resolution(
        self, question_id: str | None = None, resolution_id: str | None = None
    ) -> dict[str, Any] | None:
        """Latest finalized resolution for a question (optionally by id)."""
        candidates = [
            record
            for record in self.resolutions(question_id)
            if record.get("status") == "finalized"
        ]
        if resolution_id is not None:
            return next((record for record in candidates if record["id"] == resolution_id), None)
        if not candidates:
            return None
        return max(candidates, key=lambda record: (record.get("finalized_at") or "", record["id"]))

    def proposed_resolution(self, question_id: str | None = None) -> dict[str, Any] | None:
        pending = [
            record
            for record in self.resolutions(question_id)
            if record.get("status") == "proposed"
        ]
        if not pending:
            return None
        return max(pending, key=lambda record: (record.get("proposed_at") or "", record["id"]))

    def propose_resolution(
        self,
        *,
        observed: dict[str, Any],
        outcome: int | None,
        snapshot: Snapshot,
        now: datetime | None = None,
        void: bool = False,
        void_reason: str | None = None,
        supersedes: str | None = None,
    ) -> dict[str, Any]:
        """Write the ``proposed`` resolution record (no scores yet)."""
        existing = self.finalized_resolution()
        if existing is not None and supersedes is None:
            return existing
        proposed = self.proposed_resolution()
        if proposed is not None and supersedes is None:
            return proposed
        moment = now or datetime.now().astimezone()
        snapshot.check()
        anchor = snapshot.anchor
        if anchor["chain_id"] != self.question["chain_id"]:
            raise ProtocolError(
                "invalid_question",
                "snapshot belongs to another chain",
                expected=self.question["chain_id"],
            )
        if moment < parse_utc(anchor["timestamp"]):
            raise ProtocolError(
                "invalid_question",
                "cannot propose a resolution before the anchor block time",
                anchor_timestamp=anchor["timestamp"],
            )
        if void and outcome is not None:
            raise ProtocolError("invalid_question", "void resolutions have outcome=null")
        if not void and outcome not in (0, 1):
            raise ProtocolError("invalid_question", "outcome must be 0 or 1")

        body = {
            "type": "resolution",
            "schema": SCHEMA,
            "question_id": self.question["id"],
            "chain_id": self.question["chain_id"],
            "anchor": anchor,
            "source_snapshot": snapshot.reference(),
            "observed": observed,
            "outcome": None if void else int(outcome),
            "void": bool(void),
            "void_reason": void_reason,
            "status": "proposed",
            "proposed_at": format_utc(moment),
            "dispute_window_ends_at": format_utc(moment + self.dispute_window),
            "finalized_at": None,
            "supersedes": supersedes,
        }
        body["attestations"] = [_attest(self.operator, body)]
        resolution = seal(body, self.operator)
        with self._lock:
            self.store.append(resolution)
        return resolution

    def confirm_resolution(
        self, resolution_id: str, *, now: datetime | None = None
    ) -> dict[str, Any]:
        """Finalize a proposed resolution after its dispute window, then score."""
        moment = now or datetime.now().astimezone()
        record = self.store.read(self.question["id"], resolution_id)
        if record.get("type") != "resolution":
            raise ProtocolError("invalid_question", "record is not a resolution")
        if record.get("status") == "finalized":
            return record
        if record.get("status") != "proposed":
            raise ProtocolError("invalid_question", "only proposed resolutions can be finalized")
        if moment < parse_utc(record["dispute_window_ends_at"]):
            raise ProtocolError(
                "invalid_question",
                "dispute window has not ended",
                dispute_window_ends_at=record["dispute_window_ends_at"],
            )
        anchor = record["anchor"]
        if moment < parse_utc(anchor["timestamp"]):
            raise ProtocolError(
                "invalid_question",
                "cannot finalize before the anchor block time",
                anchor_timestamp=anchor["timestamp"],
            )
        existing = self.finalized_resolution()
        # Idempotent for a retry, but a correction (which names the current
        # finalized record in ``supersedes``) is allowed to finalize.
        if existing is not None and record.get("supersedes") != existing["id"]:
            return existing

        body = {
            "type": "resolution",
            "schema": SCHEMA,
            "question_id": record["question_id"],
            "chain_id": record["chain_id"],
            "anchor": anchor,
            "source_snapshot": record["source_snapshot"],
            "observed": record["observed"],
            "outcome": record["outcome"],
            "void": record["void"],
            "void_reason": record.get("void_reason"),
            "status": "finalized",
            "proposed_at": record["proposed_at"],
            "dispute_window_ends_at": record["dispute_window_ends_at"],
            "finalized_at": format_utc(moment),
            "supersedes": record["id"],
        }
        body["attestations"] = [_attest(self.operator, body)]
        finalized = seal(body, self.operator)
        with self._lock:
            self.store.append(finalized)
        self._write_scores(finalized, moment)
        return finalized

    def finalize(
        self,
        *,
        observed: dict[str, Any],
        outcome: int | None,
        snapshot: Snapshot,
        now: datetime | None = None,
        void: bool = False,
        void_reason: str | None = None,
        supersedes: str | None = None,
    ) -> dict[str, Any]:
        """Propose and (when the dispute window has already passed) finalize."""
        moment = now or datetime.now().astimezone()
        resolution = self.propose_resolution(
            observed=observed,
            outcome=outcome,
            snapshot=snapshot,
            now=moment,
            void=void,
            void_reason=void_reason,
            supersedes=supersedes,
        )
        if resolution.get("status") == "finalized":
            return resolution
        return self.confirm_resolution(resolution["id"], now=moment)

    def _write_scores(self, resolution: dict[str, Any], moment: datetime) -> list[dict[str, Any]]:
        if resolution.get("void"):
            return []
        rows: list[tuple[dict[str, Any], dict[str, Any], int, int]] = []
        for commit, reveal in self.revealed_submissions(resolution["question_id"]):
            probability_bp = int(reveal["probability_bp"])
            rows.append(
                (
                    commit,
                    reveal,
                    probability_bp,
                    brier_bp(probability_bp, int(resolution["outcome"])),
                )
            )
        snapshot = Snapshot.load(resolution["source_snapshot"]["path"])
        snapshot.check(resolution["source_snapshot"])
        metagraph = snapshot.metagraph()
        stakes = {hotkey: int(row.get("alpha_stake_rao", 0)) for hotkey, row in metagraph.items()}
        coldkeys = {hotkey: row["coldkey"] for hotkey, row in metagraph.items()}

        # Score rows are written with the weight that the frozen §6 rule assigns
        # once this question is included (aggregate over every finalized
        # question in the store, so eligibility is real, not per question).
        written: list[dict[str, Any]] = []
        for commit, _reveal, probability_bp, brier in rows:
            hotkey = commit["miner_hotkey"]
            score_record = {
                "type": "score",
                "schema": SCHEMA,
                "question_id": resolution["question_id"],
                "chain_id": resolution["chain_id"],
                "miner_hotkey": hotkey,
                "probability_bp": probability_bp,
                "outcome": int(resolution["outcome"]),
                "brier_bp": brier,
                "score_bp": score_bp(probability_bp, int(resolution["outcome"])),
                "stake_rao": str(stakes.get(hotkey, 0)),
                "weight_bp": 0,
                "computed_at": format_utc(moment),
                "resolution_id": resolution["id"],
                "supersedes": self._previous_score_id(resolution["question_id"], hotkey),
            }
            sealed = seal(score_record, self.operator)
            with self._lock:
                self.store.append(sealed)
            written.append(sealed)

        weights = self.weights(coldkeys, now=moment)
        for sealed in written:
            hotkey = sealed["miner_hotkey"]
            weight = weights.weights_bp.get(hotkey, 0)
            if sealed["weight_bp"] != weight:
                # append-only: the first score keeps weight 0, the corrected
                # record supersedes it with the aggregate weight
                corrected = {
                    key: value
                    for key, value in sealed.items()
                    if key not in ("id", "signature", "supersedes")
                }
                corrected["supersedes"] = sealed["id"]
                corrected["weight_bp"] = weight
                with self._lock:
                    self.store.append(seal(corrected, self.operator))
        return written

    def _previous_score_id(self, question_id: str, hotkey: str) -> str | None:
        previous = [
            record
            for record in self.store.records(question_id, {"score"})
            if record.get("miner_hotkey") == hotkey
        ]
        if not previous:
            return None
        return max(previous, key=lambda record: record["computed_at"])["id"]

    # --- scores and weights -----------------------------------------------

    def score_rows(
        self,
        coldkeys: dict[str, str],
        question_ids: list[str] | None = None,
    ) -> list[ScoreRow]:
        """Every final score in the store, one row per (question, miner).

        ``coldkeys`` maps hotkey -> coldkey, read from the chain at the anchor
        block. A hotkey without a coldkey is an error: the per-coldkey weight cap
        cannot be applied without it.
        """
        question_ids = question_ids or self.all_questions()
        rows: list[ScoreRow] = []
        for question_id in question_ids:
            resolution = self.finalized_resolution(question_id)
            if resolution is None or resolution.get("void"):
                continue
            latest_by_miner: dict[str, dict[str, Any]] = {}
            for record in self.store.records(question_id, {"score"}):
                if record.get("resolution_id") != resolution["id"]:
                    continue
                current = latest_by_miner.get(record["miner_hotkey"])
                if current is None or record["computed_at"] >= current["computed_at"]:
                    latest_by_miner[record["miner_hotkey"]] = record
            for record in latest_by_miner.values():
                hotkey = record["miner_hotkey"]
                if hotkey not in coldkeys:
                    raise ValueError(f"coldkey missing for hotkey {hotkey}")
                rows.append(
                    ScoreRow(
                        question_id=question_id,
                        miner_hotkey=hotkey,
                        coldkey=coldkeys[hotkey],
                        score_bp=int(record["score_bp"]),
                        finalized_at=parse_utc(resolution["finalized_at"]),
                        stake_rao=int(record["stake_rao"]),
                    )
                )
        return rows

    def all_questions(self) -> list[str]:
        directory = self.store.root / "questions"
        if directory.exists():
            ids = [path.stem for path in sorted(directory.glob("*.json"))]
            if self.question["id"] not in ids:
                ids.append(self.question["id"])
            return ids
        return [self.question["id"]]

    def weights(self, coldkeys: dict[str, str], now: datetime | None = None) -> WeightResult:
        return aggregate_weights(self.score_rows(coldkeys), now or datetime.now().astimezone())

    def push_weights(
        self, chain: Any, wallet: Any, netuid: int, weights: WeightResult
    ) -> dict[str, Any]:
        return chain.set_weights(netuid, weights.u16, wallet)


def _attest(operator: Any, body: dict[str, Any]) -> dict[str, Any]:
    """Validator attestation over the resolution without the attestation list."""
    signed = {**body, "attestations": []}
    payload = canonical_json(signed).encode("utf-8")
    return {
        "scheme": "sr25519",
        "validator_hotkey": operator.ss58_address,
        "signature_hex": "0x" + bytes(operator.sign(payload)).hex(),
        "payload_sha256": digest(signed),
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

    def __init__(
        self, service: ValidatorService, host: str = "127.0.0.1", port: int = 8091
    ) -> None:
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
                self._respond(
                    HTTPStatus.OK, _ok({"status": "ok", "question_id": service.question["id"]})
                )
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
            try:
                payload = self._read_json()
                if parsed.path == "/commit":
                    record = service.submit_commit(payload)
                elif parsed.path == "/reveal":
                    record = service.submit_reveal(payload)
                else:
                    self._respond(
                        HTTPStatus.NOT_FOUND, _error("not_found", "unknown path", path=parsed.path)
                    )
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


__all__ = [
    "DEFAULT_DISPUTE_WINDOW",
    "ValidatorHTTPServer",
    "ValidatorService",
    "build_commit_for_question",
    "verify_attestation",
]
