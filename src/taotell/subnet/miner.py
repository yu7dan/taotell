"""Miner runtime: commit and reveal forecasts against a validator endpoint.

bittensor v11 has no axon/dendrite stack, so the transport is plain JSON over
HTTP. The records themselves are signed by the miner hotkey and stored by the
validator, which is the v1 trust model described in contract §7.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from .canonical import format_utc
from .protocol import ProtocolError, build_commit, build_reveal, commit_hash, new_nonce
from .store import RecordStore


@dataclass
class Miner:
    """A miner hotkey plus the validator URL it submits to."""

    question: dict[str, Any]
    keypair: Any  # sr25519 keypair of the miner hotkey
    validator_url: str
    timeout_seconds: float = 15.0

    def commit(
        self,
        *,
        probability_bp: int,
        reason: str,
        nonce: str | None = None,
        created_at: datetime | None = None,
        version: int = 1,
        replaces_id: str | None = None,
    ) -> dict[str, Any]:
        record = build_commit(
            question=self.question,
            miner_hotkey=self.keypair.ss58_address,
            probability_bp=probability_bp,
            reason=reason,
            nonce=nonce or new_nonce(),
            created_at=created_at or datetime.now().astimezone(),
            version=version,
            replaces_id=replaces_id,
            keypair=self.keypair,
        )
        return self._post("/commit", record)

    def reveal(
        self,
        *,
        commit_record: dict[str, Any],
        probability_bp: int,
        reason: str,
        nonce: str,
        created_at: datetime | None = None,
    ) -> dict[str, Any]:
        record = build_reveal(
            commit_record=commit_record,
            probability_bp=probability_bp,
            reason=reason,
            nonce=nonce,
            created_at=created_at or datetime.now().astimezone(),
            miner_hotkey=self.keypair.ss58_address,
            keypair=self.keypair,
        )
        return self._post("/reveal", record)

    def health(self) -> dict[str, Any]:
        return self._get("/health")

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        return _request(self.validator_url + path, payload, self.timeout_seconds)

    def _get(self, path: str) -> dict[str, Any]:
        return _request(self.validator_url + path, None, self.timeout_seconds)


def _request(url: str, payload: dict[str, Any] | None, timeout: float) -> dict[str, Any]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        method="POST" if payload is not None else "GET",
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raw = error.read().decode("utf-8", errors="replace")
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            parsed = {"ok": False, "error": {"code": "internal", "message": raw}}
        detail = parsed.get("error", {})
        raise ProtocolError(
            detail.get("code", "internal"), detail.get("message", raw), **detail.get("details", {})
        ) from error
    if not body.get("ok"):
        detail = body.get("error", {})
        raise ProtocolError(
            detail.get("code", "internal"), detail.get("message", "request failed")
        )
    return body["data"]


def offline_commit(
    *,
    question: dict[str, Any],
    keypair: Any,
    probability_bp: int,
    reason: str,
    store: RecordStore,
    nonce: str | None = None,
) -> dict[str, Any]:
    """Build and store a commit without a validator (replay/tests)."""
    record = build_commit(
        question=question,
        miner_hotkey=keypair.ss58_address,
        probability_bp=probability_bp,
        reason=reason,
        nonce=nonce or new_nonce(),
        created_at=datetime.now().astimezone(),
        keypair=keypair,
    )
    store.append(record)
    return record


def recompute_commit(commit_record: dict[str, Any], probability_bp: int, reason: str, nonce: str) -> str:
    """Recompute the commit hash from revealed values (used by evidence scripts)."""
    return commit_hash(
        chain_id=commit_record["chain_id"],
        question_id=commit_record["question_id"],
        miner_hotkey=commit_record["miner_hotkey"],
        probability_bp=probability_bp,
        reason=reason,
        nonce=nonce,
    )


def format_created_at(moment: datetime) -> str:
    return format_utc(moment)
