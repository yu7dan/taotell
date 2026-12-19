"""End-to-end: HTTP intake, real snapshot files, resolution lifecycle, weights.

No chain is touched: ``FakeChain`` records the ``set_weights`` call and the
snapshots are written from fixture chain state in a temp directory.
"""

from __future__ import annotations

import json
import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from bittensor.keyfiles import Keypair

from taotell.subnet.miner import Miner
from taotell.subnet.protocol import (
    ProtocolError,
    build_commit,
    build_reveal,
    new_nonce,
)
from taotell.subnet.scoring import WeightResult, normalize_bp
from taotell.subnet.snapshot import Snapshot, write_snapshot
from taotell.subnet.store import RecordStore
from taotell.subnet.validator import (
    ValidatorHTTPServer,
    ValidatorService,
    verify_attestation,
)

ANCHOR = {
    "chain_id": "test",
    "block_number": 8597701,
    "block_hash": "0x" + "ab" * 32,
    "timestamp": "2026-12-05T23:51:48Z",
}
NOW = datetime(2026, 12, 5, 23, 52, tzinfo=UTC)

QUESTION = {
    "id": "sn42-uids-450-20261205",
    "schema": 2,
    "chain_id": "test",
    "title": "Will the subnet reach 450 registered UIDs?",
    "opens_at": "2026-12-05T23:00:00Z",
    "closes_at": "2026-12-05T23:50:00Z",
    "reveal_ends_at": "2026-12-05T23:51:00Z",
    "resolves_at": "2026-12-05T23:51:45Z",
    "resolution_source": {
        "kind": "chain",
        "chain_id": "test",
        "pallet": "SubtensorModule",
        "item": "SubnetworkN",
        "netuid": 42,
    },
    "resolution_rule": {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 450},
    "status": "open",
}


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text).astimezone(UTC)


class FakeChain:
    def __init__(self) -> None:
        self.calls: list[tuple[int, dict[str, int]]] = []

    def set_weights(self, netuid: int, u16: dict[str, int], wallet: object) -> dict:
        self.calls.append((netuid, dict(u16)))
        return {"success": True, "block_hash": "0x" + "ab" * 32, "uids": sorted(u16)}


@pytest.fixture()
def operator() -> Keypair:
    return Keypair.create_from_seed(bytes([2]) * 32)


@pytest.fixture()
def store(tmp_path: Path) -> RecordStore:
    return RecordStore(tmp_path / "data")


def make_snapshot(store: RecordStore, meta: dict[str, dict], anchor: dict = ANCHOR) -> Snapshot:
    document = {
        "schema": 2,
        "chain_id": anchor["chain_id"],
        "anchor": {
            "block_number": anchor["block_number"],
            "block_hash": anchor["block_hash"],
            "timestamp": anchor["timestamp"],
        },
        "previous_block": {
            "block_number": anchor["block_number"] - 1,
            "block_hash": "0x" + "ac" * 32,
            "timestamp": "2026-12-05T23:51:42Z",
        },
        "captured_at": "2026-12-05T23:51:50Z",
        "queries": {"SubnetworkN": [42, 461]},
        "metagraph": [
            {
                "uid": row["uid"],
                "hotkey": row["hotkey"],
                "coldkey": row["coldkey"],
                "active": True,
                "validator_permit": bool(row.get("validator_permit", False)),
                "alpha_stake_rao": row.get("alpha_stake_rao", 0),
                "tao_stake_rao": 0,
                "emission_rao": 0,
                "last_update": 0,
            }
            for row in meta.values()
        ],
    }
    return write_snapshot(
        store.root / "snapshots" / anchor["chain_id"] / f"{anchor['block_number']}.json",
        document,
    )


def make_service(store: RecordStore, operator: Keypair, question: dict = QUESTION,
                 window: timedelta = timedelta(0)) -> ValidatorService:
    return ValidatorService(
        question=question, store=store, operator=operator, dispute_window=window
    )


def persist_question(store: RecordStore, question: dict) -> None:
    directory = store.root / "questions"
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{question['id']}.json").write_text(json.dumps(question), encoding="utf-8")


def test_end_to_end_commit_reveal_resolve_finalize(store: RecordStore, operator: Keypair) -> None:
    service = make_service(store, operator)
    clock = {"now": utc("2026-12-05T23:10:00Z")}
    server = ValidatorHTTPServer(service, port=0, clock=lambda: clock["now"])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        miner_key = Keypair.create_from_seed(bytes([1]) * 32)
        miner = Miner(question=QUESTION, keypair=miner_key, validator_url=server.url)
        assert miner.health()["status"] == "ok"

        nonce = new_nonce()
        commit = miner.commit(
            probability_bp=7200,
            reason="Linear growth continues",
            nonce=nonce,
            created_at=utc("2026-12-05T23:10:00Z"),
        )
        # duplicate submission is idempotent: same record, no second version
        assert service.submit_commit(commit)["id"] == commit["id"]

        clock["now"] = utc("2026-12-05T23:50:30Z")
        reveal = miner.reveal(
            commit_record=commit,
            probability_bp=7200,
            reason="Linear growth continues",
            nonce=nonce,
            created_at=utc("2026-12-05T23:50:30Z"),
        )
        assert reveal["type"] == "reveal"

        snapshot = make_snapshot(
            store,
            {
                miner_key.ss58_address: {
                    "uid": 1,
                    "hotkey": miner_key.ss58_address,
                    "coldkey": "5ColdkeyA",
                    "alpha_stake_rao": 12 * 10**9,
                }
            },
        )
        proposed = service.propose_resolution(
            observed={"raw": "461", "value": 461},
            outcome=1,
            snapshot=snapshot,
            now=NOW,
        )
        assert proposed["status"] == "proposed"
        assert service.store.records(QUESTION["id"], {"score"}) == []

        finalized = service.confirm_resolution(proposed["id"], now=NOW)
        assert finalized["status"] == "finalized"
        assert finalized["supersedes"] == proposed["id"]
        assert finalized["finalized_at"] >= finalized["anchor"]["timestamp"]
        assert verify_attestation(finalized)
        assert snapshot.reference() == finalized["source_snapshot"]
        assert Snapshot.load(finalized["source_snapshot"]["path"]).state_hash == snapshot.state_hash

        scores = [s for s in store.records(QUESTION["id"], {"score"}) if s["supersedes"] is None]
        assert len(scores) == 1
        assert (scores[0]["brier_bp"], scores[0]["score_bp"]) == (784, 9216)
        assert scores[0]["stake_rao"] == str(12 * 10**9)

        weights = service.weights(now=NOW)
        assert weights.not_ranked == [miner_key.ss58_address]  # one question < five
        # coldkeys come from the anchored snapshot, not from the caller
        assert service.score_rows()[0].coldkey == "5ColdkeyA"

        chain = FakeChain()
        payload = service.push_weights(
            chain,
            miner_key,
            42,
            WeightResult(
                weights_bp=normalize_bp({miner_key.ss58_address: 1}),
                u16={miner_key.ss58_address: 65535},
            ),
        )
        assert payload["success"] is True
        assert chain.calls == [(42, {miner_key.ss58_address: 65535})]

        integrity = store.verify()
        assert integrity["ok"], integrity["problems"]
        assert integrity["journal_head"].startswith("sha256:")
    finally:
        server.shutdown()
        thread.join(timeout=5)


def test_commit_before_open_is_rejected(store: RecordStore, operator: Keypair) -> None:
    miner = Keypair.create_from_seed(bytes([3]) * 32)
    with pytest.raises(ProtocolError) as error:
        build_commit(
            question=QUESTION,
            miner_hotkey=miner.ss58_address,
            probability_bp=5000,
            reason="too early",
            nonce=new_nonce(),
            created_at=utc("2026-12-05T22:00:00Z"),
            keypair=miner,
        )
    assert error.value.code == "question_closed"


def test_reveal_before_close_is_rejected(store: RecordStore, operator: Keypair) -> None:
    service = make_service(store, operator)
    miner = Keypair.create_from_seed(bytes([4]) * 32)
    nonce = new_nonce()
    commit = build_commit(
        question=QUESTION,
        miner_hotkey=miner.ss58_address,
        probability_bp=5000,
        reason="x",
        nonce=nonce,
        created_at=utc("2026-12-05T23:10:00Z"),
        keypair=miner,
    )
    service.submit_commit(commit)
    early = build_reveal(
        commit_record=commit,
        probability_bp=5000,
        reason="x",
        nonce=nonce,
        created_at=utc("2026-12-05T23:40:00Z"),
        miner_hotkey=miner.ss58_address,
        keypair=miner,
    )
    with pytest.raises(ProtocolError) as error:
        service.submit_reveal(early)
    assert error.value.code == "question_closed"


def test_newer_unrevealed_version_invalidates_earlier_reveal(
    store: RecordStore, operator: Keypair
) -> None:
    service = make_service(store, operator)
    miner = Keypair.create_from_seed(bytes([5]) * 32)
    persist_question(store, QUESTION)

    first_nonce = new_nonce()
    first = build_commit(
        question=QUESTION,
        miner_hotkey=miner.ss58_address,
        probability_bp=4000,
        reason="first",
        nonce=first_nonce,
        created_at=utc("2026-12-05T23:10:00Z"),
        keypair=miner,
    )
    service.submit_commit(first)
    first_reveal = build_reveal(
        commit_record=first,
        probability_bp=4000,
        reason="first",
        nonce=first_nonce,
        created_at=utc("2026-12-05T23:50:10Z"),
        miner_hotkey=miner.ss58_address,
        keypair=miner,
    )
    service.submit_reveal(first_reveal)

    second = build_commit(
        question=QUESTION,
        miner_hotkey=miner.ss58_address,
        probability_bp=6100,
        reason="second",
        nonce=new_nonce(),
        created_at=utc("2026-12-05T23:49:00Z"),
        version=2,
        replaces_id=first["id"],
        keypair=miner,
    )
    service.submit_commit(second)

    # v1 reveal is still stored, but the latest version before close is v2 and
    # it has no reveal, so the miner is not scoreable
    assert service.revealed_submissions() == []


def test_finalize_requires_dispute_window_and_is_idempotent(
    store: RecordStore, operator: Keypair
) -> None:
    service = make_service(store, operator, window=timedelta(hours=24))
    miner = Keypair.create_from_seed(bytes([6]) * 32)
    nonce = new_nonce()
    commit = build_commit(
        question=QUESTION,
        miner_hotkey=miner.ss58_address,
        probability_bp=6200,
        reason="x",
        nonce=nonce,
        created_at=utc("2026-12-05T23:10:00Z"),
        keypair=miner,
    )
    service.submit_commit(commit)
    service.submit_reveal(
        build_reveal(
            commit_record=commit,
            probability_bp=6200,
            reason="x",
            nonce=nonce,
            created_at=utc("2026-12-05T23:50:10Z"),
            miner_hotkey=miner.ss58_address,
            keypair=miner,
        )
    )
    snapshot = make_snapshot(store, {miner.ss58_address: {"uid": 1, "hotkey": miner.ss58_address, "coldkey": "cold"}})
    proposed = service.propose_resolution(
        observed={"raw": "461", "value": 461}, outcome=1, snapshot=snapshot, now=NOW
    )
    with pytest.raises(ProtocolError) as error:
        service.confirm_resolution(proposed["id"], now=NOW + timedelta(hours=1))
    assert "dispute window" in str(error.value)

    # proposing again returns the same record instead of a second one
    assert service.propose_resolution(
        observed={"raw": "461", "value": 461}, outcome=1, snapshot=snapshot, now=NOW
    )["id"] == proposed["id"]

    later = NOW + timedelta(hours=25)
    finalized = service.confirm_resolution(proposed["id"], now=later)
    scores_after_first = len(store.records(QUESTION["id"], {"score"}))
    again = service.confirm_resolution(proposed["id"], now=later + timedelta(hours=1))
    assert again["id"] == finalized["id"]
    assert len([r for r in store.records(QUESTION["id"], {"resolution"}) if r["status"] == "finalized"]) == 1
    assert len(store.records(QUESTION["id"], {"score"})) == scores_after_first


def test_snapshot_must_exist_and_match_hashes(store: RecordStore, operator: Keypair) -> None:
    miner = Keypair.create_from_seed(bytes([7]) * 32)
    snapshot = make_snapshot(store, {miner.ss58_address: {"uid": 1, "hotkey": miner.ss58_address, "coldkey": "cold"}})

    reference = snapshot.reference()
    tampered = json.loads(snapshot.path.read_text(encoding="utf-8"))
    tampered["queries"]["SubnetworkN"] = [42, 999]
    snapshot.path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(ValueError):
        Snapshot.load(snapshot.path).check(reference)


def test_score_record_tamper_is_detected_after_rehash(store: RecordStore, operator: Keypair) -> None:
    """Re-signing a rewritten score with the operator key must still fail verify."""
    service = make_service(store, operator)
    miner = Keypair.create_from_seed(bytes([8]) * 32)
    nonce = new_nonce()
    commit = build_commit(
        question=QUESTION,
        miner_hotkey=miner.ss58_address,
        probability_bp=3000,
        reason="x",
        nonce=nonce,
        created_at=utc("2026-12-05T23:10:00Z"),
        keypair=miner,
    )
    service.submit_commit(commit)
    service.submit_reveal(
        build_reveal(
            commit_record=commit,
            probability_bp=3000,
            reason="x",
            nonce=nonce,
            created_at=utc("2026-12-05T23:50:10Z"),
            miner_hotkey=miner.ss58_address,
            keypair=miner,
        )
    )
    snapshot = make_snapshot(store, {miner.ss58_address: {"uid": 1, "hotkey": miner.ss58_address, "coldkey": "cold"}})
    service.finalize(observed={"raw": "461", "value": 461}, outcome=1, snapshot=snapshot, now=NOW)
    assert store.verify()["ok"] is True

    score = store.records(QUESTION["id"], {"score"})[-1]
    rewritten = {
        key: value
        for key, value in score.items()
        if key not in ("id", "signature")
    }
    rewritten["probability_bp"] = 9900
    rewritten["brier_bp"] = 1
    rewritten["score_bp"] = 9999
    from taotell.subnet.protocol import seal

    sealed = seal(rewritten, operator)
    assert sealed["id"] != score["id"]
    store._record_path(QUESTION["id"], score["id"]).write_text(json.dumps(sealed), encoding="utf-8")

    integrity = store.verify()
    assert integrity["ok"] is False
    assert any("journal" in problem or "orphan" in problem for problem in integrity["problems"])


def test_orphan_record_file_is_detected(store: RecordStore, operator: Keypair) -> None:
    service = make_service(store, operator)
    miner = Keypair.create_from_seed(bytes([9]) * 32)
    nonce = new_nonce()
    commit = build_commit(
        question=QUESTION,
        miner_hotkey=miner.ss58_address,
        probability_bp=5000,
        reason="x",
        nonce=nonce,
        created_at=utc("2026-12-05T23:10:00Z"),
        keypair=miner,
    )
    service.submit_commit(commit)
    orphan = {**commit, "id": "sha256:" + "0" * 64}
    orphan_path = store.root / "records" / QUESTION["id"] / ("sha256:" + "0" * 64 + ".json")
    orphan_path.write_text(json.dumps(orphan), encoding="utf-8")
    integrity = store.verify()
    assert integrity["ok"] is False
    assert any("orphan" in problem for problem in integrity["problems"])


def _five_question_store(store: RecordStore, operator: Keypair, stakeholders: dict[str, dict]) -> ValidatorService:
    """Five finalized questions with three miners, for the §6 eligibility gate."""
    service = None
    for index in range(5):
        question = {
            **QUESTION,
            "id": f"sn42-uids-450-202612{10 + index:02d}",
            "opens_at": f"2026-12-0{index + 1}T00:00:00Z",
            "closes_at": "2026-12-05T23:50:00Z",
            "reveal_ends_at": "2026-12-05T23:51:00Z",
            "resolves_at": "2026-12-05T23:51:45Z",
        }
        persist_question(store, question)
        service = make_service(store, operator, question=question)
        for hotkey, info in stakeholders.items():
            nonce = new_nonce()
            commit = build_commit(
                question=question,
                miner_hotkey=hotkey,
                probability_bp=info["probability_bp"],
                reason="five question set",
                nonce=nonce,
                created_at=utc("2026-12-05T23:40:00Z"),
                keypair=info["keypair"],
            )
            service.submit_commit(commit)
            service.submit_reveal(
                build_reveal(
                    commit_record=commit,
                    probability_bp=info["probability_bp"],
                    reason="five question set",
                    nonce=nonce,
                    created_at=utc("2026-12-05T23:50:30Z"),
                    miner_hotkey=hotkey,
                    keypair=info["keypair"],
                )
            )
        snapshot = make_snapshot(
            store,
            {
                hotkey: {
                    "uid": index + 1,
                    "hotkey": hotkey,
                    "coldkey": info["coldkey"],
                    "alpha_stake_rao": 10 * 10**9,
                }
                for index, (hotkey, info) in enumerate(stakeholders.items())
            },
        )
        service.finalize(
            observed={"raw": "461", "value": 461},
            outcome=1,
            snapshot=snapshot,
            now=NOW,
        )
    assert service is not None
    return service


def test_five_finalized_questions_produce_eligible_contract_weights(
    store: RecordStore, operator: Keypair
) -> None:
    miners = {
        f"5Miner{index}": {
            "keypair": Keypair.create_from_seed(bytes([20 + index]) * 32),
            "coldkey": f"5Coldkey{index}",
            "probability_bp": 9000 - index * 500,
        }
        for index in range(3)
    }
    stakeholders = {
        info["keypair"].ss58_address: {
            "keypair": info["keypair"],
            "coldkey": info["coldkey"],
            "probability_bp": info["probability_bp"],
        }
        for info in miners.values()
    }
    service = _five_question_store(store, operator, stakeholders)
    coldkeys = {hotkey: info["coldkey"] for hotkey, info in stakeholders.items()}
    weights = service.weights(now=NOW)
    assert sorted(weights.eligible) == sorted(coldkeys)
    assert weights.weights_bp
    assert sum(weights.weights_bp.values()) == 10000
    ordered = sorted(coldkeys, key=lambda hotkey: stakeholders[hotkey]["probability_bp"], reverse=True)
    assert weights.weights_bp[ordered[0]] > weights.weights_bp[ordered[-1]] > 0
    assert len(service.score_rows()) == 15
    # B9: every finalized question's latest signed score carries the same
    # weight as the aggregate vector (backfilled after the fifth question)
    for question_id in service.all_questions():
        resolution = service.finalized_resolution(question_id)
        latest: dict[str, dict] = {}
        for record in store.records(question_id, {"score"}):
            if record["resolution_id"] != resolution["id"]:
                continue
            current = latest.get(record["miner_hotkey"])
            if current is None or (
                utc(record["computed_at"]),
                record.get("supersedes") is not None,
            ) >= (
                utc(current["computed_at"]),
                current.get("supersedes") is not None,
            ):
                latest[record["miner_hotkey"]] = record
        for hotkey, record in latest.items():
            assert record["weight_bp"] == weights.weights_bp[hotkey]
            assert record["weight_bp"] > 0


def test_anchor_must_be_first_block_after_resolves_at(store: RecordStore, operator: Keypair) -> None:
    service = make_service(store, operator)
    miner = Keypair.create_from_seed(bytes([11]) * 32)
    snapshot = make_snapshot(store, {miner.ss58_address: {"uid": 1, "hotkey": miner.ss58_address, "coldkey": "cold"}})
    # fixture anchor 23:51:48 is after resolves_at 23:51:45 -> valid
    assert service.propose_resolution(
        observed={"raw": "461", "value": 461}, outcome=1, snapshot=snapshot, now=NOW
    )["status"] == "proposed"

    other = RecordStore(store.root.parent / "early")
    other_service = make_service(other, operator)
    early = make_snapshot(
        other,
        {miner.ss58_address: {"uid": 1, "hotkey": miner.ss58_address, "coldkey": "cold"}},
        anchor={**ANCHOR, "block_number": 8597700, "timestamp": "2026-12-05T23:51:40Z"},
    )
    with pytest.raises(ProtocolError) as error:
        other_service.propose_resolution(
            observed={"raw": "461", "value": 461}, outcome=1, snapshot=early, now=NOW
        )
    assert "anchor block is before resolves_at" in str(error.value)


def test_observed_is_recomputed_from_snapshot(store: RecordStore, operator: Keypair) -> None:
    service = make_service(store, operator)
    miner = Keypair.create_from_seed(bytes([12]) * 32)
    snapshot = make_snapshot(store, {miner.ss58_address: {"uid": 1, "hotkey": miner.ss58_address, "coldkey": "cold"}})
    with pytest.raises(ProtocolError) as error:
        service.propose_resolution(
            observed={"raw": "999", "value": 999}, outcome=1, snapshot=snapshot, now=NOW
        )
    assert "does not match the snapshot" in str(error.value)


def test_concurrent_appends_keep_the_journal_chain_intact(
    store: RecordStore, operator: Keypair
) -> None:
    """HTTP intake and the resolution loop append from different threads."""
    import threading

    questions = []
    for index in range(4):
        item = {
            **QUESTION,
            "id": f"sn42-uids-45{index}-20261205",
        }
        questions.append(item)
    records = []
    for index, item in enumerate(questions):
        miner = Keypair.create_from_seed(bytes([60 + index]) * 32)
        records.append(
            build_commit(
                question=item,
                miner_hotkey=miner.ss58_address,
                probability_bp=5000,
                reason="concurrent",
                nonce=new_nonce(),
                created_at=utc("2026-12-05T23:10:00Z"),
                keypair=miner,
            )
        )

    threads = [
        threading.Thread(target=store.append, args=(record,)) for record in records
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    integrity = store.verify()
    assert integrity["ok"], integrity["problems"]
    assert integrity["journal_lines"] == len(records)
