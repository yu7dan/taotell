"""End-to-end: miner commits and reveals over HTTP, validator scores, weights set.

The chain is replaced by ``FakeChain`` which records the exact
``{hotkey: u16}`` mapping handed to ``set_weights``. No network is touched.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest
from bittensor.keyfiles import Keypair

from taotell.subnet.miner import Miner
from taotell.subnet.protocol import ProtocolError, build_commit, build_reveal, new_nonce
from taotell.subnet.scoring import WeightResult, normalize_bp
from taotell.subnet.store import RecordStore
from taotell.subnet.validator import (
    ValidatorHTTPServer,
    ValidatorService,
    verify_attestation,
)

NOW = datetime(2026, 12, 12, 12, 5, tzinfo=UTC)

QUESTION = {
    "id": "sn42-uids-450-20261213",
    "schema": 2,
    "chain_id": "test",
    "title": "Will CADmind reach 450 registered UIDs?",
    "opens_at": "2026-12-07T00:00:00Z",
    "closes_at": "2026-12-12T12:00:00Z",
    "reveal_ends_at": "2026-12-12T18:00:00Z",
    "resolves_at": "2026-12-13T00:00:00Z",
    "status": "open",
}


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(UTC)


class FakeChain:
    """Records set_weights calls instead of touching a chain."""

    def __init__(self) -> None:
        self.calls: list[tuple[int, dict[str, int]]] = []

    def set_weights(self, netuid: int, u16: dict[str, int], wallet: object) -> dict:
        self.calls.append((netuid, dict(u16)))
        return {
            "success": True,
            "block_hash": "0x" + "ab" * 32,
            "extrinsic_id": "0x" + "cd" * 32,
            "uids": sorted(u16),
            "weights": list(u16.values()),
        }


@pytest.fixture()
def operator() -> Keypair:
    return Keypair.create_from_seed(bytes([2]) * 32)


@pytest.fixture()
def service(tmp_path: Path, operator: Keypair) -> ValidatorService:
    return ValidatorService(
        question=QUESTION, store=RecordStore(tmp_path / "data"), operator=operator
    )


@pytest.fixture()
def server(service: ValidatorService):
    http = ValidatorHTTPServer(service, port=0)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        yield http
    finally:
        http.shutdown()
        thread.join(timeout=5)


def test_end_to_end_commit_reveal_score_weights(service: ValidatorService, server) -> None:
    miner_key = Keypair.create_from_seed(bytes([1]) * 32)
    miner = Miner(question=QUESTION, keypair=miner_key, validator_url=server.url)
    assert miner.health()["status"] == "ok"

    nonce = new_nonce()
    commit = miner.commit(
        probability_bp=7200,
        reason="Linear growth continues",
        nonce=nonce,
        created_at=utc("2026-12-10T12:00:00Z"),
    )
    assert commit["type"] == "commit"
    assert commit["anchor"] == "validator_log"

    # a duplicate submission is idempotent: same record, no second version
    retry = service.submit_commit(commit)
    assert retry["id"] == commit["id"]

    reveal = miner.reveal(
        commit_record=commit,
        probability_bp=7200,
        reason="Linear growth continues",
        nonce=nonce,
        created_at=utc("2026-12-12T12:30:00Z"),
    )
    assert reveal["type"] == "reveal"

    result = service.finalize(
        observed={"raw": "461", "value": 461},
        outcome=1,
        anchor={"chain_id": "test", "block_number": 8597450, "block_hash": "0x" + "cd" * 32},
        source_snapshot={
            "path": "data/snapshots/test/8597450.json",
            "sha256": "sha256:" + "1" * 64,
            "state_hash": "sha256:" + "2" * 64,
        },
        stakes_rao={miner_key.ss58_address: 12 * 10**9},
        coldkeys={miner_key.ss58_address: "5ColdkeyPlaceholder"},
        now=NOW,
    )

    resolution = result["resolution"]
    assert resolution["status"] == "finalized"
    assert verify_attestation(resolution)

    scores = result["scores"]
    assert len(scores) == 1
    assert (scores[0]["brier_bp"], scores[0]["score_bp"]) == (784, 9216)
    assert scores[0]["stake_rao"] == str(12 * 10**9)

    weights = service.weights({miner_key.ss58_address: "5ColdkeyPlaceholder"}, now=NOW)
    # one question cannot reach the five-question eligibility gate of §6
    assert weights.not_ranked == [miner_key.ss58_address]
    assert weights.weights_bp == {}

    chain = FakeChain()
    bootstrap = WeightResult(
        weights_bp=normalize_bp({miner_key.ss58_address: 1}),
        u16={miner_key.ss58_address: 65535},
    )
    payload = service.push_weights(chain, miner_key, 42, bootstrap)
    assert payload["success"] is True
    assert chain.calls == [(42, {miner_key.ss58_address: 65535})]

    integrity = service.store.verify()
    assert integrity["ok"], integrity["problems"]


def test_validator_rejects_reveal_without_commit(service: ValidatorService) -> None:
    miner_key = Keypair.create_from_seed(bytes([7]) * 32)
    orphan_commit = {
        "type": "commit",
        "schema": 2,
        "id": "sha256:" + "3" * 64,
        "question_id": QUESTION["id"],
        "submission_id": "missing",
        "version": 1,
        "replaces_id": None,
        "miner_hotkey": miner_key.ss58_address,
        "commit": "sha256:" + "4" * 64,
        "chain_id": "test",
        "tx_hash": None,
        "anchor": "validator_log",
        "created_at": "2026-12-10T12:00:00Z",
    }
    reveal = build_reveal(
        commit_record=orphan_commit,
        probability_bp=5000,
        reason="x",
        nonce=new_nonce(),
        created_at=utc("2026-12-12T12:30:00Z"),
        miner_hotkey=miner_key.ss58_address,
        keypair=miner_key,
    )
    with pytest.raises(ProtocolError) as error:
        service.submit_reveal(reveal)
    assert error.value.code == "not_revealed"


def test_latest_version_before_close_must_be_the_revealed_one(service: ValidatorService) -> None:
    miner_key = Keypair.create_from_seed(bytes([5]) * 32)
    first_nonce = new_nonce()
    first = build_commit(
        question=QUESTION,
        miner_hotkey=miner_key.ss58_address,
        probability_bp=4000,
        reason="first",
        nonce=first_nonce,
        created_at=utc("2026-12-09T12:00:00Z"),
        keypair=miner_key,
    )
    service.submit_commit(first)

    second = build_commit(
        question=QUESTION,
        miner_hotkey=miner_key.ss58_address,
        probability_bp=6100,
        reason="second",
        nonce=new_nonce(),
        created_at=utc("2026-12-11T12:00:00Z"),
        version=2,
        replaces_id=first["id"],
        keypair=miner_key,
    )
    service.submit_commit(second)

    stale_reveal = build_reveal(
        commit_record=first,
        probability_bp=4000,
        reason="first",
        nonce=first_nonce,
        created_at=utc("2026-12-12T12:10:00Z"),
        miner_hotkey=miner_key.ss58_address,
        keypair=miner_key,
    )
    with pytest.raises(ProtocolError) as error:
        service.submit_reveal(stale_reveal)
    assert error.value.code == "invalid_question"


def test_commit_version_must_be_next_free(service: ValidatorService) -> None:
    miner_key = Keypair.create_from_seed(bytes([6]) * 32)
    gap = build_commit(
        question=QUESTION,
        miner_hotkey=miner_key.ss58_address,
        probability_bp=5000,
        reason="skipped version",
        nonce=new_nonce(),
        created_at=utc("2026-12-10T12:00:00Z"),
        version=3,
        keypair=miner_key,
    )
    with pytest.raises(ProtocolError):
        service.submit_commit(gap)


def test_tampered_record_is_rejected(service: ValidatorService) -> None:
    miner_key = Keypair.create_from_seed(bytes([8]) * 32)
    commit = build_commit(
        question=QUESTION,
        miner_hotkey=miner_key.ss58_address,
        probability_bp=5000,
        reason="x",
        nonce=new_nonce(),
        created_at=utc("2026-12-10T12:00:00Z"),
        keypair=miner_key,
    )
    with pytest.raises(ProtocolError):
        service.submit_commit({**commit, "commit": "sha256:" + "9" * 64})
