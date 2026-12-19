"""Runtime tests: multi-question intake, 3 miners x 5 questions, idempotency.

Everything is local: the chain is a fake port, the clock is a fixed step, and
the HTTP intake is a real socket on 127.0.0.1.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import os
import sys
import threading
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from bittensor.keyfiles import Keypair

from taotell.subnet import runtime
from taotell.subnet.canonical import format_utc, parse_utc
from taotell.subnet.protocol import (
    ProtocolError,
    build_commit,
    build_reveal,
    new_nonce,
    new_submission_id,
)
from taotell.subnet.snapshot import Snapshot

T0 = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


class SimClock:
    """Mutable server clock shared with simulated miners in these tests."""

    def __init__(self, moment: datetime = T0) -> None:
        self.moment = moment

    def __call__(self) -> datetime:
        return self.moment

    def set(self, moment: datetime) -> None:
        self.moment = moment


class CandleError(RuntimeError):
    """Stands in for taotell.mechanism.gate.PriceUnavailable in offline tests."""


@dataclass
class FakeChain:
    """Pinned fake chain state; wrapped in a real port with as_port() for runtime use."""

    hotkeys: dict[str, dict[str, Any]]
    chain_id: str = "test"
    block: int = 900_000
    value: int = 10
    pushes: list[dict[str, Any]] = field(default_factory=list)
    captures: list[int] = field(default_factory=list)
    anchors: dict[int, datetime] = field(default_factory=dict)
    permits: list[bool] = field(default_factory=lambda: [True, False, True, False])
    emission: list[int] = field(default_factory=lambda: [300, 100, 0, 0])
    incentive: list[int] = field(default_factory=lambda: [50, 50, 0, 0])
    query_overrides: dict[str, Any] | None = None
    pending_commit: bool = False
    revealed: dict[int, dict[int, float]] = field(default_factory=dict)
    ledger_uids: dict[str, int] = field(default_factory=dict)

    async def head(self) -> dict[str, Any]:
        return {
            "chain_id": self.chain_id,
            "block_number": self.block,
            "block_hash": "0x" + "aa" * 32,
            "timestamp": format_utc(T0 + timedelta(minutes=30)),
        }

    async def block_at_or_after(self, moment: str) -> dict[str, Any]:
        resolves_at = parse_utc(moment)
        anchor_time = max(resolves_at, T0 + timedelta(minutes=5))
        self.block += 1
        self.anchors[self.block] = anchor_time
        return {
            "chain_id": self.chain_id,
            "block_number": self.block,
            "block_hash": "0x" + "bb" * 32,
            "timestamp": format_utc(anchor_time),
        }

    async def capture(self, netuid: int, block: int) -> dict[str, Any]:
        self.captures.append(block)
        anchor_time = self.anchors.get(block, T0 + timedelta(minutes=5))
        queries: dict[str, Any] = {
            "SubnetworkN": [netuid, self.value],
            "MaxAllowedUids": [netuid, 256],
            "ValidatorPermit": [netuid, list(self.permits)],
            "Emission": [netuid, list(self.emission)],
            "Incentive": [netuid, list(self.incentive)],
        }
        if self.query_overrides is not None:
            queries.update(self.query_overrides)
            for key, value in self.query_overrides.items():
                if value is None:
                    queries.pop(key, None)
        # the adapter voids vectors whose length differs from SubnetworkN, so
        # keep every vector exactly as long as the reported UID count
        for key in ("ValidatorPermit", "Emission", "Incentive"):
            entry = queries.get(key)
            if isinstance(entry, list) and isinstance(entry[1], list):
                values = entry[1]
                padding = (values * (self.value // max(1, len(values)) + 1))[: self.value]
                queries[key] = [entry[0], padding]
        return {
            "schema": 2,
            "chain_id": self.chain_id,
            "anchor": {
                "block_number": block,
                "block_hash": "0x" + "bb" * 32,
                "timestamp": format_utc(anchor_time),
            },
            "previous_block": {
                "block_number": block - 1,
                "block_hash": "0x" + "bc" * 32,
                "timestamp": format_utc(anchor_time - timedelta(seconds=10)),
            },
            "captured_at": format_utc(T0 + timedelta(minutes=6)),
            "queries": queries,
            "metagraph": [
                {
                    "uid": index,
                    "hotkey": hotkey,
                    "coldkey": info["coldkey"],
                    "active": True,
                    "validator_permit": False,
                    "alpha_stake_rao": info["stake_rao"],
                    "tao_stake_rao": 0,
                    "emission_rao": 0,
                    "last_update": 0,
                }
                for index, (hotkey, info) in enumerate(self.hotkeys.items())
            ],
        }

    async def uid_of(self, netuid: int, hotkey: str) -> int | None:
        return None

    async def pending_weight_commit(self, netuid: int, hotkey: str) -> bool:
        return self.pending_commit

    async def revealed_weights(self, netuid: int) -> dict[int, dict[int, float]]:
        return {uid: dict(row) for uid, row in self.revealed.items()}

    async def metagraph(self, netuid: int) -> list[dict[str, Any]]:
        if not self.hotkeys:  # keep a usable delivery identity in unit tests
            return [
                {
                    "uid": 0,
                    "hotkey": "5ValidatorPlaceholderHotkey",
                    "coldkey": "5ValidatorPlaceholderColdkey",
                    "active": True,
                    "validator_permit": True,
                    "alpha_stake_rao": 0,
                }
            ]
        return [
            {
                "uid": index,
                "hotkey": hotkey,
                "coldkey": info["coldkey"],
                "active": True,
                "validator_permit": False,
                "alpha_stake_rao": info["stake_rao"],
            }
            for index, (hotkey, info) in enumerate(self.hotkeys.items())
        ]

    async def uids_for(self, netuid: int, hotkeys: list[str]) -> dict[str, int]:
        return {hotkey: self.ledger_uids[hotkey] for hotkey in hotkeys if hotkey in self.ledger_uids}

    async def set_weights(self, netuid: int, u16: dict[str, int], wallet: Any) -> dict[str, Any]:
        self.pushes.append({"netuid": netuid, "u16": dict(u16), "block": self.block})
        return {
            "success": True,
            "extrinsic_id": f"tx-{len(self.pushes)}",
            "block_hash": "0x" + "cc" * 32,
            "block_number": self.block,
        }


def question(index: int, *, open_at: datetime = T0, close_after: int = 60) -> dict[str, Any]:
    closes = open_at + timedelta(seconds=close_after)
    return {
        "id": f"rt-uids-{index}-20261214",
        "schema": 2,
        "category": "subnet-growth",
        "status": "open",
        "title": f"Will netuid 42 reach {5 + index} UIDs?",
        "opens_at": format_utc(open_at - timedelta(minutes=5)),
        "closes_at": format_utc(closes),
        "reveal_ends_at": format_utc(closes + timedelta(minutes=5)),
        "resolves_at": format_utc(closes + timedelta(minutes=10)),
        "resolution_source": {
            "kind": "chain",
            "chain_id": "test",
            "pallet": "SubtensorModule",
            "item": "SubnetworkN",
            "netuid": 42,
        },
        "resolution_anchor": {
            "kind": "block_time",
            "chain_id": "test",
            "at": format_utc(closes + timedelta(minutes=10)),
            "selection": "first_block_at_or_after",
        },
        "resolution_rule": {
            "kind": "threshold",
            "unit": "uids",
            "op": ">=",
            "threshold": 5 + index,
        },
        "void_conditions": [
            {"kind": "netuid_missing", "netuid": 42, "at": "anchor"},
            {"kind": "storage_item_missing", "item": "SubnetworkN", "netuid": 42, "at": "anchor"},
        ],
    }


def as_port(fake: FakeChain) -> runtime.SubnetChainPort:
    """A real (final) SubnetChainPort whose methods are monkeypatched to the fake.

    SubnetChainPort cannot be subclassed, so tests patch the methods on a real
    instance; ScoringIdentity.from_chain_port's nominal check then sees a genuine
    port, exactly like production.
    """
    port = runtime.SubnetChainPort("test")
    port.head = fake.head  # type: ignore[method-assign]
    port.metagraph = fake.metagraph  # type: ignore[method-assign]
    port.block_at_or_after = fake.block_at_or_after  # type: ignore[method-assign]
    port.capture = fake.capture  # type: ignore[method-assign]
    port.set_weights = fake.set_weights  # type: ignore[method-assign]
    port.pending_weight_commit = fake.pending_weight_commit  # type: ignore[method-assign]
    port.revealed_weights = fake.revealed_weights  # type: ignore[method-assign]
    port.uids_for = fake.uids_for  # type: ignore[method-assign]
    return port


def write_questions(data_dir: Path, questions: list[dict[str, Any]]) -> None:
    directory = data_dir / "questions"
    directory.mkdir(parents=True, exist_ok=True)
    for item in questions:
        (directory / f"{item['id']}.json").write_text(json.dumps(item), encoding="utf-8")


def make_miner(
    index: int,
    data_dir: Path,
    url: str,
    chain: FakeChain,
    clock: SimClock | None = None,
) -> runtime.RuntimeMiner:
    keypair = Keypair.create_from_seed(bytes([40 + index]) * 32)
    chain.hotkeys[keypair.ss58_address] = {
        "coldkey": f"5Coldkey{index}",
        "stake_rao": 10 * 10**9,
    }
    miner = runtime.RuntimeMiner(
        data_dir=data_dir,
        validator_url=url,
        keypair=keypair,
        seed=index,
        poll_seconds=0,
    )
    if clock is not None:
        original = miner.tick

        def tick(now: datetime | None = None) -> dict[str, Any]:
            if now is not None:
                clock.set(now)
            return original(now)

        miner.tick = tick  # type: ignore[method-assign]
    return miner


def make_runtime(
    data_dir: Path, chain: FakeChain, operator: Keypair
) -> runtime.RuntimeValidator:
    return runtime.RuntimeValidator(
        data_dir=data_dir,
        network="test",
        netuid=42,
        wallet=object(),
        operator=operator,
        dispute_window=timedelta(0),
        chain=as_port(chain),
        clock=SimClock(),
    )


def test_three_miners_five_questions_end_to_end(tmp_path: Path) -> None:
    questions = [question(index) for index in range(5)]
    write_questions(tmp_path, questions)
    operator = Keypair.create_from_seed(bytes([77]) * 32)
    chain = FakeChain(hotkeys={})
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        miners = [make_miner(index, tmp_path, server.url, chain, validator.clock) for index in range(3)]

        # open window: every miner commits on every question
        commits = [miner.tick(T0 + timedelta(seconds=10)) for miner in miners]
        assert all(not report["errors"] for report in commits), commits
        assert [report["actions"][0]["action"] for report in commits] == ["commit"] * 3
        # a second tick in the same window must not commit again
        assert [miner.tick(T0 + timedelta(seconds=20))["actions"] for miner in miners] == [[], [], []]

        # validator tick inside the open window: nothing to resolve yet
        early = validator.tick(T0 + timedelta(seconds=30))
        assert early["finalized"] == 0 and early["proposed"] == 0

        # close the questions, then reveal
        reveals = [miner.tick(T0 + timedelta(seconds=70)) for miner in miners]
        assert all(not report["errors"] for report in reveals), reveals
        assert {action["action"] for report in reveals for action in report["actions"]} == {"reveal"}
        assert [miner.tick(T0 + timedelta(seconds=80))["actions"] for miner in miners] == [[], [], []]

        # resolve + finalize + score + weights
        report = validator.tick(T0 + timedelta(minutes=15))
        assert report["errors"] == [], report["errors"]
        assert report["proposed"] == 5
        assert report["finalized"] == 5
        assert report["questions"]["finalized"] == 5
        assert report["questions"]["pending"] == 0
        assert report["questions"]["scored"] == 15
        assert report["weights"]["pushed"] is True
        vector = report["weights"]["u16"]
        assert len(vector) == 3
        assert sum(vector.values()) <= 65535
        assert chain.pushes and chain.pushes[0]["netuid"] == 42

        # every latest score carries the same weight as the pushed vector
        weights_bp = report["weights"]["weights_bp"]
        for item in questions:
            service = validator.services[item["id"]]
            latest: dict[str, dict[str, Any]] = {}
            for record in service.store.records(item["id"], {"score"}):
                current = latest.get(record["miner_hotkey"])
                if current is None or (
                    parse_utc(record["computed_at"]), record.get("supersedes") is not None
                ) >= (
                    parse_utc(current["computed_at"]), current.get("supersedes") is not None
                ):
                    latest[record["miner_hotkey"]] = record
            assert len(latest) == 3
            for hotkey, record in latest.items():
                assert record["weight_bp"] == weights_bp[hotkey] > 0

        heartbeat = json.loads((tmp_path / "runtime" / "validator.json").read_text())
        assert heartbeat["ok"] is True
        assert heartbeat["questions"]["finalized"] == 5
        assert heartbeat["weights"]["pushed"] is True

        # idempotent re-poll and restart: no new scores, no new weight tx
        score_count = sum(
            len(service.store.records(item["id"], {"score"})) for service in validator.services.values()
        )
        again = validator.tick(T0 + timedelta(minutes=16))
        assert again["proposed"] == 0 and again["finalized"] == 0
        assert again["weights"]["pushed"] is False
        assert sum(
            len(service.store.records(item["id"], {"score"})) for service in validator.services.values()
        ) == score_count
        restarted = make_runtime(tmp_path, chain, operator)
        third = restarted.tick(T0 + timedelta(minutes=17))
        assert third["proposed"] == 0 and third["finalized"] == 0
        assert third["weights"]["pushed"] is False
        assert len(chain.pushes) == 1
        assert restarted.store.verify()["ok"] is True
    finally:
        server.shutdown()


def test_http_routes_commit_by_question_id(tmp_path: Path) -> None:
    questions = [question(0), question(1)]
    write_questions(tmp_path, questions)
    operator = Keypair.create_from_seed(bytes([78]) * 32)
    validator = make_runtime(tmp_path, FakeChain(hotkeys={}), operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        miner = Keypair.create_from_seed(bytes([30]) * 32)
        first = validator.services[questions[0]["id"]].question
        record = build_commit(
            question=first,
            miner_hotkey=miner.ss58_address,
            probability_bp=7200,
            reason="routing",
            nonce=new_nonce(),
            submission_id=new_submission_id(),
            created_at=T0 + timedelta(seconds=5),
            keypair=miner,
        )
        validator.clock.set(T0 + timedelta(seconds=5))
        stored = runtime_http(server.url + "/commit", record)
        assert stored["id"] == record["id"]
        assert validator.services[first["id"]].store.records(first["id"], {"commit"})

        wrong = {**record, "question_id": "missing-question"}
        with pytest.raises(ProtocolError):
            runtime_http(server.url + "/commit", wrong)

        health = json.loads(_get(server.url + "/health"))
        assert health["ok"] is True
        assert health["data"]["questions"]["total"] == 2
    finally:
        server.shutdown()


def runtime_http(url: str, payload: dict[str, Any]) -> dict[str, Any]:
    from taotell.subnet.miner import _request

    return _request(url, payload, 10)


def _get(url: str) -> str:
    from urllib.request import urlopen

    with urlopen(url, timeout=10) as response:
        return response.read().decode("utf-8")


def test_weight_push_respects_interval(tmp_path: Path) -> None:
    questions = [question(index) for index in range(5)]
    write_questions(tmp_path, questions)
    operator = Keypair.create_from_seed(bytes([79]) * 32)
    chain = FakeChain(hotkeys={})
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        miners = [make_miner(index, tmp_path, server.url, chain, validator.clock) for index in range(3)]
        for miner in miners:
            miner.tick(T0 + timedelta(seconds=10))
        for miner in miners:
            miner.tick(T0 + timedelta(seconds=70))
        validator.tick(T0 + timedelta(minutes=15))
        assert len(chain.pushes) == 1
        chain.block += 10  # inside the default 100-block interval
        validator.tick(T0 + timedelta(minutes=16))
        assert len(chain.pushes) == 1
        chain.block += 200
        validator.tick(T0 + timedelta(minutes=17))
        assert len(chain.pushes) == 2
    finally:
        server.shutdown()


def price_question(
    *,
    threshold_e8: int = 3_000_000_00,
    resolves_at: datetime = datetime(2026, 12, 15, 0, 0, tzinfo=UTC),
    candle_open: str = "2026-12-14T00:00:00Z",
) -> dict[str, Any]:
    """A mechanism-valid price question (suffix must match resolves_at's date)."""
    resolves = resolves_at
    question_id = f"taousdt-close-{threshold_e8}-{resolves.strftime('%Y%m%d')}"
    return {
        "id": question_id,
        "schema": 2,
        "title": "Will TAO/USDT close at or above 3.00 on the 2026-12-13 candle?",
        "category": "price",
        # exchange questions must declare their record domain (contract v2 §1)
        "chain_id": "test",
        "status": "open",
        "opens_at": "2026-12-10T00:00:00Z",
        "closes_at": "2026-12-11T00:00:00Z",
        "reveal_ends_at": "2026-12-12T00:00:00Z",
        "resolves_at": format_utc(resolves),
        "resolution_source": {
            "kind": "exchange",
            "exchange": "gateio",
            "pair": "TAO_USDT",
            "interval": "1d",
            "candle_open": candle_open,
            "field": "close",
            "must_be_closed": True,
        },
        "resolution_anchor": {
            "kind": "candle",
            "candle_open": candle_open,
            "must_be_closed": True,
        },
        "resolution_rule": {
            "kind": "threshold",
            "unit": "price_e8",
            "op": ">=",
            "threshold": threshold_e8,
        },
        "void_conditions": [
            {
                "kind": "exchange_candle_missing",
                "exchange": "gateio",
                "pair": "TAO_USDT",
                "candle_open": candle_open,
            },
            {
                "kind": "exchange_candle_not_closed",
                "exchange": "gateio",
                "pair": "TAO_USDT",
                "candle_open": candle_open,
            },
        ],
    }


def candle(close_e8: int = 3_250_000_00, closed: bool = True) -> dict[str, Any]:
    return {
        "exchange": "gateio",
        "pair": "TAO_USDT",
        "candle_open": "2026-12-14T00:00:00Z",
        "close_e8": close_e8,
        "window_closed": closed,
    }


def make_price_runtime(tmp_path: Path, chain: FakeChain, operator: Keypair, fetcher) -> runtime.RuntimeValidator:
    return runtime.RuntimeValidator(
        data_dir=tmp_path,
        network="test",
        netuid=42,
        wallet=object(),
        operator=operator,
        dispute_window=timedelta(0),
        chain=as_port(chain),
        candle_fetcher=fetcher,
    )


def make_price_runtime_with_ports(
    tmp_path: Path,
    delivery: FakeChain,
    mainnet: FakeChain,
    fetcher,
    *,
    operator_seed: int = 88,
) -> runtime.RuntimeValidator:
    """A --network test runtime whose mainnet RPC is a separate fake port."""
    return runtime.RuntimeValidator(
        data_dir=tmp_path,
        network="test",
        netuid=42,
        wallet=object(),
        operator=Keypair.create_from_seed(bytes([operator_seed]) * 32),
        dispute_window=timedelta(0),
        chain=as_port(delivery),
        chain_factory=lambda network: as_port(mainnet)
        if network == "finney"
        else as_port(delivery),
        candle_fetcher=fetcher,
    )


def test_price_question_resolves_from_closed_candle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    item = price_question()
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([81]) * 32)
    called: list[str] = []
    from taotell.mechanism import questions_v2

    original_settle = questions_v2.settle

    def fake_settle(question: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
        called.append(question["id"])
        return original_settle(question, state)

    monkeypatch.setattr(questions_v2, "settle", fake_settle)

    miner_key = Keypair.create_from_seed(bytes([31]) * 32)
    chain = FakeChain(hotkeys={miner_key.ss58_address: {"coldkey": "5ColdkeyP", "stake_rao": 10 * 10**9}})
    validator = make_price_runtime(tmp_path, chain, operator, lambda source: candle())
    service = validator.services[item["id"]]

    nonce = new_nonce()
    commit = build_commit(
        question=service.question,
        miner_hotkey=miner_key.ss58_address,
        probability_bp=7400,
        reason="price baseline",
        nonce=nonce,
        submission_id=new_submission_id(),
        created_at=parse_utc("2026-12-10T12:00:00Z"),
        keypair=miner_key,
    )
    service.submit_commit(commit)
    service.submit_reveal(
        build_reveal(
            commit_record=commit,
            probability_bp=7400,
            reason="price baseline",
            nonce=nonce,
            created_at=parse_utc("2026-12-11T12:00:00Z"),
            miner_hotkey=miner_key.ss58_address,
            keypair=miner_key,
        )
    )

    report = validator.tick(T0 + timedelta(days=1, hours=2))
    assert report["errors"] == [], report["errors"]
    assert report["proposed"] == 1 and report["finalized"] == 1
    assert called == [item["id"]]  # mechanism settle is the authority
    resolution = service.finalized_resolution()
    assert resolution["outcome"] == 1
    assert resolution["void"] is False
    assert resolution["observed"]["value"] == 3_250_000_00
    snapshot = json.loads(
        (tmp_path / "snapshots" / "test" / "price" / f"{item['id']}.json").read_text()
    )
    assert snapshot["queries"]["CandleClose"] == ["TAO_USDT", 3_250_000_00]
    assert snapshot["queries"]["CandleWindowClosed"] == ["TAO_USDT", True]
    scores = service.store.records(item["id"], {"score"})
    assert scores and scores[-1]["probability_bp"] == 7400
    assert scores[-1]["brier_bp"] == 676  # (7400-10000)^2/10000 = 676


def test_price_candle_still_open_waits(tmp_path: Path) -> None:
    item = price_question()
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([82]) * 32)

    def open_candle(source: dict[str, Any]) -> dict[str, Any]:
        raise CandleError("TAO_USDT candle for 2026-12-14 is still open")

    validator = make_price_runtime(
        tmp_path, FakeChain(hotkeys={}), operator, open_candle
    )
    report = validator.tick(T0 + timedelta(days=1, hours=2))
    assert report["errors"] == []
    assert report["finalized"] == 0
    heartbeat = json.loads((tmp_path / "runtime" / "validator.json").read_text())
    assert heartbeat["price_waiting"] == [
        {"question_id": item["id"], "reason": "candle_not_closed"}
    ]
    assert validator.tick(T0 + timedelta(days=1, hours=2, minutes=1))["finalized"] == 0


def test_price_missing_candle_voids_when_a_void_condition_exists(tmp_path: Path) -> None:
    item = price_question()
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([83]) * 32)

    def missing_candle(source: dict[str, Any]) -> dict[str, Any]:
        raise CandleError("TAO_USDT has no daily candle for 2026-12-14")

    validator = make_price_runtime(tmp_path, FakeChain(hotkeys={}), operator, missing_candle)
    report = validator.tick(T0 + timedelta(days=1, hours=2))
    assert report["errors"] == []
    assert report["finalized"] == 1
    resolution = validator.services[item["id"]].finalized_resolution()
    assert resolution["void"] is True
    assert resolution["outcome"] is None
    assert resolution["void_reason"] == "exchange_candle_missing"
    assert validator.services[item["id"]].store.records(item["id"], {"score"}) == []


def test_price_question_anchors_on_its_declared_mainnet(tmp_path: Path) -> None:
    """--network test registers and scores; the anchor block is mainnet's."""
    item = {**price_question(), "chain_id": "mainnet"}
    write_questions(tmp_path, [item])
    miner_key = Keypair.create_from_seed(bytes([37]) * 32)
    delivery = FakeChain(
        hotkeys={miner_key.ss58_address: {"coldkey": "5ColdkeyM", "stake_rao": 10 * 10**9}}
    )
    # the port reports its endpoint name, exactly like SubnetChainPort("finney")
    mainnet = FakeChain(hotkeys={}, chain_id="finney", block=970_000)
    validator = make_price_runtime_with_ports(tmp_path, delivery, mainnet, lambda source: candle())
    service = validator.services[item["id"]]

    nonce = new_nonce()
    commit = build_commit(
        question=service.question,
        miner_hotkey=miner_key.ss58_address,
        probability_bp=7400,
        reason="price baseline",
        nonce=nonce,
        submission_id=new_submission_id(),
        created_at=parse_utc("2026-12-10T12:00:00Z"),
        keypair=miner_key,
    )
    service.submit_commit(commit)
    service.submit_reveal(
        build_reveal(
            commit_record=commit,
            probability_bp=7400,
            reason="price baseline",
            nonce=nonce,
            created_at=parse_utc("2026-12-11T12:00:00Z"),
            miner_hotkey=miner_key.ss58_address,
            keypair=miner_key,
        )
    )
    report = validator.tick(T0 + timedelta(days=1, hours=2))
    assert report["errors"] == [], report["errors"]
    assert report["finalized"] == 1

    resolution = service.finalized_resolution()
    assert resolution["chain_id"] == "mainnet"
    assert resolution["anchor"]["chain_id"] == "mainnet"
    assert resolution["anchor"]["block_number"] == 970_000
    assert resolution["anchor"]["block_hash"] == "0x" + "aa" * 32
    # neither chain was captured: the price anchor is a head read on mainnet only
    assert delivery.captures == []
    assert mainnet.captures == []

    snapshot_file = tmp_path / "snapshots" / "mainnet" / "price" / f"{item['id']}.json"
    assert snapshot_file.is_file()
    snapshot = json.loads(snapshot_file.read_text(encoding="utf-8"))
    assert snapshot["chain_id"] == "mainnet"
    assert snapshot["anchor"] == {
        "block_number": resolution["anchor"]["block_number"],
        "block_hash": resolution["anchor"]["block_hash"],
        "timestamp": resolution["anchor"]["timestamp"],
    }
    assert not (tmp_path / "snapshots" / "test" / "price").exists()

    scores = service.store.records(item["id"], {"score"})
    assert scores and scores[-1]["brier_bp"] == 676

    from taotell.mechanism.store import Store
    from taotell.mechanism.verify import verify_question

    verified = verify_question(Store.open(tmp_path), item["id"])
    assert verified["ok"], verified["errors"]
    checks = {check["name"]: check for check in verified["checks"]}
    assert checks["snapshot_state_hash"]["ok"]
    assert checks["resolution_recomputes"]["ok"]


def test_price_anchor_failure_names_the_declared_chain(tmp_path: Path) -> None:
    """An unreachable mainnet RPC stops settlement; no delivery-chain fallback."""
    item = {**price_question(), "chain_id": "mainnet"}
    write_questions(tmp_path, [item])
    delivery = FakeChain(hotkeys={})
    mainnet = FakeChain(hotkeys={}, chain_id="finney")

    async def unreachable() -> dict[str, Any]:
        raise ConnectionError("rpc down")

    mainnet.head = unreachable  # type: ignore[method-assign]
    validator = make_price_runtime_with_ports(tmp_path, delivery, mainnet, lambda source: candle())

    report = validator.tick(T0 + timedelta(days=1, hours=2))
    assert report["proposed"] == 0
    assert report["finalized"] == 0
    assert any(
        "price anchor unavailable on mainnet" in str(entry.get("error"))
        for entry in report["errors"]
    ), report["errors"]
    assert validator.services[item["id"]].finalized_resolution() is None
    assert not list((tmp_path / "snapshots").rglob("*.json"))
    assert delivery.captures == [] and mainnet.captures == []


def test_price_anchor_rejects_a_wrong_chain_answer(tmp_path: Path) -> None:
    """A mainnet port that answers with another chain id is not relabelled."""
    item = {**price_question(), "chain_id": "mainnet"}
    write_questions(tmp_path, [item])
    delivery = FakeChain(hotkeys={})
    wrong = FakeChain(hotkeys={}, chain_id="test")
    validator = make_price_runtime_with_ports(tmp_path, delivery, wrong, lambda source: candle())

    report = validator.tick(T0 + timedelta(days=1, hours=2))
    assert report["finalized"] == 0
    assert any(
        "price anchor unavailable on mainnet" in str(entry.get("error"))
        for entry in report["errors"]
    ), report["errors"]
    assert validator.services[item["id"]].finalized_resolution() is None
    assert not list((tmp_path / "snapshots").rglob("*.json"))


def test_probability_and_rule_helpers() -> None:
    rule_question = question(0)
    baseline = {"value": 9.0, "scale": 2.0}
    probabilities = {
        runtime.probability_from_baseline(rule_question, baseline, seed=seed) for seed in range(3)
    }
    assert len(probabilities) == 3  # seeds disagree deterministically
    for value in probabilities:
        assert 200 <= value <= 9800
        assert value % 100 == 0
    assert probabilities == {
        runtime.probability_from_baseline(rule_question, baseline, seed=seed) for seed in range(3)
    }
    assert runtime.outcome_from_rule({"op": ">=", "threshold": 5}, 5) == 1
    assert runtime.outcome_from_rule({"op": ">", "threshold": 5}, 5) == 0
    assert runtime.outcome_from_rule({"op": "<=", "threshold": 5}, 5) == 1
    ratio = {
        "resolution_rule": {"kind": "ratio", "op": ">=", "threshold": 0.5},
        "id": "ratio-q",
    }
    assert 0 < runtime.probability_from_baseline(
        ratio, {"numerator": 9, "denominator": 10, "scale": 0.1}, seed=0
    ) < 10000


def test_cli_help_and_missing_kind(capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    assert runtime.main(["validator", "run", "--help"]) == 0
    assert runtime.main(["miner", "run", "--help"]) == 0
    assert runtime.main([]) == 2
    # product CLI forwards only the tail; the kind comes from sys.argv
    monkeypatch.setattr(sys, "argv", ["taotell", "validator", "run", "--help"])
    assert runtime.main(["--help"]) == 0
    assert runtime.validator_main(["--help"]) == 0
    assert runtime.miner_main(["--help"]) == 0
    parser = runtime.build_parser("validator")
    args = parser.parse_args(["--netuid", "674", "--once"])
    assert args.netuid == 674 and args.once is True
    assert args.dispute_seconds == 86400 and args.port == 8091


def test_mainnet_and_test_questions_use_their_own_chain_ports(tmp_path: Path) -> None:
    mainnet = question(0)
    mainnet["resolution_source"]["chain_id"] = "mainnet"
    mainnet["resolution_anchor"]["chain_id"] = "mainnet"
    test = question(1)
    test["resolution_source"]["chain_id"] = "test"
    write_questions(tmp_path, [mainnet, test])
    operator = Keypair.create_from_seed(bytes([90]) * 32)
    ports = {"finney": FakeChain(hotkeys={}), "test": FakeChain(hotkeys={})}
    validator = runtime.RuntimeValidator(
        data_dir=tmp_path,
        network="test",
        netuid=42,
        wallet=object(),
        operator=operator,
        dispute_window=timedelta(0),
        chain=as_port(ports["test"]),
        chain_factory=lambda network: as_port(ports[network]),
    )
    report = validator.tick(T0 + timedelta(minutes=30))
    assert report["errors"] == [], report["errors"]
    assert report["finalized"] == 2
    assert len(ports["finney"].captures) == 1
    assert len(ports["test"].captures) == 1
    assert (tmp_path / "snapshots" / "mainnet").is_dir()
    assert list((tmp_path / "snapshots" / "mainnet").glob("*.json"))
    assert list((tmp_path / "snapshots" / "test").glob("*.json"))
    assert validator.services[mainnet["id"]].finalized_resolution()["chain_id"] == "mainnet"


def test_miner_prior_prefers_the_pinned_baseline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    item = question(0)
    write_questions(tmp_path, [item])
    miner = make_miner(1, tmp_path, "http://127.0.0.1:1", FakeChain(hotkeys={}))

    # no data/baselines/mainnet/9659014.json in this temp dir -> fallback
    assert miner.baseline_value(item) is None
    fallback = miner.prior(item)
    assert fallback["source"] == "fallback:threshold*1.1"
    assert fallback["value"] == float(item["resolution_rule"]["threshold"]) * 1.1

    monkeypatch.setattr(runtime.RuntimeMiner, "baseline_value", lambda self, question: 9.0)
    pinned = miner.prior(item)
    assert pinned == {"value": 9.0, "source": "baseline:9659014"}
    # the commit uses it rather than the fallback
    expected = runtime.probability_from_baseline(
        item, {"value": 9.0}, seed=miner.seed, noise=miner.noise
    )
    assert expected == runtime.probability_from_baseline(
        item, pinned, seed=miner.seed, noise=miner.noise
    )
    assert expected != runtime.probability_from_baseline(
        item, fallback, seed=miner.seed, noise=miner.noise
    )


def test_miner_prior_reads_the_real_pinned_baseline() -> None:
    repo = Path(__file__).resolve().parents[4]
    baseline = repo / "data" / "baselines" / "mainnet" / "9659014.json"
    question_file = repo / "data" / "questions" / "sn11-top1-emission-4500-20261224.json"
    if not baseline.exists() or not question_file.exists():
        pytest.skip("pinned baseline or registry question is not in this checkout")
    official = json.loads(question_file.read_text(encoding="utf-8"))
    miner = runtime.RuntimeMiner(
        data_dir=repo / "data",
        validator_url="http://127.0.0.1:1",
        keypair=Keypair.create_from_seed(bytes([99]) * 32),
    )
    value = miner.baseline_value(official)
    assert value is not None
    assert value >= 0
    assert miner.prior(official)["source"] == "baseline:9659014"


FORMULA_CASES = [
    (None, "subnet-growth", "SubnetworkN", "uids", 5, 10),
    ("validator_permit_true_count", "validators", "ValidatorPermit", "uids", 1, 2),
    ("emission_sum_rao", "concentration", "Emission", "rao", 250, 400),
    ("emission_top1_share_bp", "concentration", "Emission", "bp", 5000, 7500),
]


def formula_question(
    name: str | None,
    category: str | None,
    item: str,
    unit: str,
    threshold: int,
) -> dict[str, Any]:
    """A mechanism-valid chain question for one settlement kind."""
    base = question(0)
    slug = (name or "threshold").replace("_", "-")
    base["id"] = f"rt-{slug}-20261214"
    base["title"] = f"{slug} settlement"
    base["category"] = category or "subnet-growth"
    base["resolution_source"] = {
        "kind": "chain",
        "chain_id": "test",
        "pallet": "SubtensorModule",
        "item": item,
        "netuid": 42,
    }
    conditions = [
        {"kind": "netuid_missing", "netuid": 42, "at": "anchor"},
        {"kind": "storage_item_missing", "item": item, "netuid": 42, "at": "anchor"},
    ]
    if name == "emission_top1_share_bp":
        conditions.append({"kind": "undefined_share", "item": item, "netuid": 42, "at": "anchor"})
    base["void_conditions"] = conditions
    if name is None:
        base["resolution_rule"] = {"kind": "threshold", "unit": unit, "op": ">=", "threshold": threshold}
    else:
        base["resolution_rule"] = {
            "kind": "formula",
            "name": name,
            "args": {},
            "unit": unit,
            "op": ">=",
            "threshold": threshold,
        }
    return base


@pytest.mark.parametrize(
    "name,category,item,unit,threshold,expected",
    FORMULA_CASES,
    ids=["threshold", "validator-permit-count", "emission-sum", "emission-top1-share"],
)
def test_chain_settlement_uses_mechanism_formulas(
    tmp_path: Path,
    name: str | None,
    category: str | None,
    item: str,
    unit: str,
    threshold: int,
    expected: int,
) -> None:
    item_question = formula_question(name, category, item, unit, threshold)
    write_questions(tmp_path, [item_question])
    operator = Keypair.create_from_seed(bytes([70]) * 32)
    uid_count = 10 if name is None else 4
    validator = make_runtime(tmp_path, FakeChain(hotkeys={}, value=uid_count), operator)
    report = validator.tick(T0 + timedelta(minutes=30))
    assert report["errors"] == [], report["errors"]
    assert report["finalized"] == 1
    resolution = validator.services[item_question["id"]].finalized_resolution()
    assert resolution["void"] is False
    assert resolution["outcome"] == 1
    assert resolution["observed"]["value"] == expected


def test_chain_voids_when_the_netuid_is_missing(tmp_path: Path) -> None:
    item_question = formula_question(
        "emission_top1_share_bp", "concentration", "Emission", "bp", 5000
    )
    write_questions(tmp_path, [item_question])
    operator = Keypair.create_from_seed(bytes([71]) * 32)
    chain = FakeChain(hotkeys={}, query_overrides={"NetworksAdded": [42, False]})
    validator = make_runtime(tmp_path, chain, operator)
    report = validator.tick(T0 + timedelta(minutes=30))
    assert report["errors"] == [], report["errors"]
    resolution = validator.services[item_question["id"]].finalized_resolution()
    assert resolution["void"] is True
    assert resolution["void_reason"] == "netuid_missing"
    assert validator.services[item_question["id"]].store.records(
        item_question["id"], {"score"}
    ) == []


def test_chain_voids_when_the_storage_item_is_missing(tmp_path: Path) -> None:
    item_question = formula_question(None, "subnet-growth", "SubnetworkN", "uids", 5)
    write_questions(tmp_path, [item_question])
    operator = Keypair.create_from_seed(bytes([72]) * 32)
    chain = FakeChain(hotkeys={}, query_overrides={"SubnetworkN": None})
    validator = make_runtime(tmp_path, chain, operator)
    report = validator.tick(T0 + timedelta(minutes=30))
    assert report["errors"] == [], report["errors"]
    resolution = validator.services[item_question["id"]].finalized_resolution()
    assert resolution["void"] is True
    assert resolution["void_reason"] == "storage_item_missing"
    assert validator.services[item_question["id"]].store.records(
        item_question["id"], {"score"}
    ) == []


def test_chain_voids_when_a_share_denominator_is_zero(tmp_path: Path) -> None:
    item_question = formula_question(
        "emission_top1_share_bp", "concentration", "Emission", "bp", 5000
    )
    write_questions(tmp_path, [item_question])
    operator = Keypair.create_from_seed(bytes([73]) * 32)
    chain = FakeChain(hotkeys={}, query_overrides={"Emission": [42, [0, 0, 0, 0]]})
    validator = make_runtime(tmp_path, chain, operator)
    report = validator.tick(T0 + timedelta(minutes=30))
    assert report["errors"] == [], report["errors"]
    resolution = validator.services[item_question["id"]].finalized_resolution()
    assert resolution["void"] is True
    assert resolution["void_reason"] == "undefined_share"
    assert validator.services[item_question["id"]].store.records(
        item_question["id"], {"score"}
    ) == []


def test_formula_prior_varies_with_baseline_value() -> None:
    item_question = formula_question("emission_sum_rao", "concentration", "Emission", "rao", 200)
    high = runtime.probability_from_baseline(item_question, {"value": 400.0}, seed=1, noise=0.0)
    low = runtime.probability_from_baseline(item_question, {"value": 50.0}, seed=1, noise=0.0)
    assert high > 9000
    assert low < 1000
    assert high != 5000 and low != 5000
    threshold_question = question(0)
    assert runtime.probability_from_baseline(
        threshold_question, {"value": 999.0}, seed=1, noise=0.0
    ) > runtime.probability_from_baseline(threshold_question, {"value": 0.0}, seed=1, noise=0.0)


def test_miner_prior_uses_baseline_close_for_price_questions() -> None:
    repo = Path(__file__).resolve().parents[4]
    question_file = repo / "data" / "questions" / "btcusdt-close-45000-20261225.json"
    baseline = repo / "data" / "baselines" / "mainnet" / "9659014.json"
    if not question_file.exists() or not baseline.exists():
        pytest.skip("registry question or pinned baseline is not in this checkout")
    official = json.loads(question_file.read_text(encoding="utf-8"))
    miner = runtime.RuntimeMiner(
        data_dir=repo / "data",
        validator_url="http://127.0.0.1:1",
        keypair=Keypair.create_from_seed(bytes([98]) * 32),
    )
    expected = json.loads(baseline.read_text(encoding="utf-8"))["prices"]["BTC_USDT"]["close_e8"]
    prior = miner.prior(official)
    assert prior["source"] == "baseline:9659014"
    assert prior["value"] == float(expected)
    assert miner.baseline_value({**official, "resolution_source": {**official["resolution_source"], "pair": "NOPE_USDT"}}) is None


def test_miner_action_records_which_prior_was_used(tmp_path: Path) -> None:
    item = question(0)
    write_questions(tmp_path, [item])
    chain = FakeChain(hotkeys={})
    miner = make_miner(1, tmp_path, "http://127.0.0.1:8765", chain)
    baseline = miner.prior(item)
    assert "source" in baseline
    from taotell.subnet.runtime import probability_from_baseline

    probability = probability_from_baseline(item, baseline, seed=miner.seed, noise=miner.noise)
    action = {"prior_source": baseline["source"], "prior_value": baseline["value"]}
    assert action["prior_source"] in ("baseline:9659014", "fallback:threshold*1.1")
    assert action["prior_value"] is not None
    assert 200 <= probability <= 9800


def _six_question_run(
    tmp_path: Path, chain: FakeChain
) -> tuple[runtime.RuntimeValidator, runtime.RuntimeHTTPServer]:
    questions = [question(index) for index in range(5)]
    write_questions(tmp_path, questions)
    operator = Keypair.create_from_seed(bytes([88]) * 32)
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    miners = [make_miner(index, tmp_path, server.url, chain, validator.clock) for index in range(3)]
    for miner in miners:
        miner.tick(T0 + timedelta(seconds=10))
    for miner in miners:
        miner.tick(T0 + timedelta(seconds=70))
    return validator, server


def _ledger(chain: FakeChain, operator: Keypair) -> dict[str, int]:
    """uid ledger for the operator and the three seeded miners."""
    ledger = {operator.ss58_address: 0}
    for index in range(3):
        ledger[Keypair.create_from_seed(bytes([40 + index]) * 32).ss58_address] = index + 1
    chain.ledger_uids = ledger
    return ledger


def test_weight_push_skips_while_a_commit_waits_for_reveal(tmp_path: Path) -> None:
    chain = FakeChain(hotkeys={}, pending_commit=True)
    validator, server = _six_question_run(tmp_path, chain)
    try:
        report = validator.tick(T0 + timedelta(minutes=15))
        assert report["questions"]["finalized"] == 5
        assert report["weights"]["pushed"] is False
        assert report["weights"]["reason"] == "pending_reveal"
        assert chain.pushes == []
    finally:
        server.shutdown()


def test_weight_push_skips_when_the_same_vector_is_already_revealed_within_interval(
    tmp_path: Path,
) -> None:
    chain = FakeChain(hotkeys={})
    operator = Keypair.create_from_seed(bytes([88]) * 32)
    ledger = _ledger(chain, operator)
    validator, server = _six_question_run(tmp_path, chain)
    try:
        first = validator.tick(T0 + timedelta(minutes=15))
        assert first["weights"]["pushed"] is True
        first_u16 = first["weights"]["u16"]
        total = sum(first_u16.values())
        chain.revealed = {
            0: {
                ledger[hotkey]: weight / total
                for hotkey, weight in first_u16.items()
                if hotkey in ledger
            }
        }
        chain.block += 10  # still inside the 100-block weight interval
        again = validator.tick(T0 + timedelta(minutes=30))
        assert again["weights"]["pushed"] is False
        assert again["weights"]["reason"] == "already revealed on chain"
        assert len(chain.pushes) == 1
    finally:
        server.shutdown()


def test_weight_push_renews_after_interval_even_when_chain_already_matches(
    tmp_path: Path,
) -> None:
    chain = FakeChain(hotkeys={})
    operator = Keypair.create_from_seed(bytes([88]) * 32)
    ledger = _ledger(chain, operator)
    validator, server = _six_question_run(tmp_path, chain)
    try:
        first = validator.tick(T0 + timedelta(minutes=15))
        assert first["weights"]["pushed"] is True
        first_u16 = first["weights"]["u16"]
        total = sum(first_u16.values())
        chain.revealed = {
            0: {
                ledger[hotkey]: weight / total
                for hotkey, weight in first_u16.items()
                if hotkey in ledger
            }
        }
        chain.block += 1000  # interval elapsed; renew set_weights to stay active
        again = validator.tick(T0 + timedelta(minutes=30))
        assert again["weights"]["pushed"] is True
        assert len(chain.pushes) == 2
        assert chain.pushes[-1]["u16"] == first["weights"]["u16"]
    finally:
        server.shutdown()


def test_weight_push_resumes_when_the_vector_changes(tmp_path: Path) -> None:
    chain = FakeChain(hotkeys={})
    operator = Keypair.create_from_seed(bytes([88]) * 32)
    ledger = _ledger(chain, operator)
    validator, server = _six_question_run(tmp_path, chain)
    try:
        assert validator.tick(T0 + timedelta(minutes=15))["weights"]["pushed"] is True
        miner_uids = sorted(uid for hotkey, uid in ledger.items() if uid != 0)
        chain.revealed = {0: {uid: 1.0 / 3 for uid in miner_uids}}
        chain.block += 1000
        service = next(iter(validator.services.values()))
        hotkeys = [hotkey for hotkey in ledger if ledger[hotkey] != 0]
        from taotell.subnet.scoring import WeightResult

        weights_bp = {hotkey: [5000, 3000, 2000][index] for index, hotkey in enumerate(hotkeys)}
        u16 = {hotkey: [32768, 19660, 13107][index] for index, hotkey in enumerate(hotkeys)}
        service.weights = lambda now=None: WeightResult(  # type: ignore[method-assign]
            weights_bp=weights_bp, u16=u16, eligible=hotkeys
        )
        head = asyncio.run(chain.head())
        report = asyncio.run(validator._push_weights(T0 + timedelta(minutes=31), head))
        assert report["pushed"] is True
        assert len(chain.pushes) == 2
    finally:
        server.shutdown()


def test_weight_push_is_off_when_another_validator_owns_the_vector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    chain = FakeChain(hotkeys={})
    operator = Keypair.create_from_seed(bytes([88]) * 32)
    _ledger(chain, operator)
    validator, server = _six_question_run(tmp_path, chain)
    try:
        monkeypatch.setenv("TAOTELL_SET_WEIGHTS", "off")
        report = validator.tick(T0 + timedelta(minutes=15))["weights"]
        assert report["pushed"] is False
        assert "oracle validator" in report["reason"]
        assert chain.pushes == []
        monkeypatch.setenv("TAOTELL_SET_WEIGHTS", "on")
        assert validator.tick(T0 + timedelta(minutes=16))["weights"]["pushed"] is True
    finally:
        server.shutdown()


def test_evidence_join_runs_once_after_finalize(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    item = question(0)
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([89]) * 32)
    validator = make_runtime(tmp_path, FakeChain(hotkeys={}), operator)
    calls: list[str] = []

    def fake_record_question(store: Any, question_id: str, **_kwargs: Any) -> dict[str, Any]:
        calls.append(question_id)
        directory = tmp_path / "evidence"
        directory.mkdir(parents=True, exist_ok=True)
        payload = {"question_id": question_id, "question_sha256": "sha256:" + "a" * 64}
        (directory / f"{question_id}.json").write_text(json.dumps(payload), encoding="utf-8")
        return payload

    monkeypatch.setattr("taotell.mechanism.records.record_question", fake_record_question)
    report = validator.tick(T0 + timedelta(minutes=30))
    assert report["finalized"] == 1
    assert calls == [item["id"]]
    evidence = json.loads((tmp_path / "evidence" / f"{item['id']}.json").read_text())
    assert evidence["question_sha256"].startswith("sha256:")

    # a restart and another tick must not append a second join
    restarted = make_runtime(tmp_path, FakeChain(hotkeys={}), operator)
    restarted.tick(T0 + timedelta(minutes=31))
    assert calls == [item["id"]]


def test_evidence_join_failure_is_reported_not_fatal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = question(0)
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([90]) * 32)
    validator = make_runtime(tmp_path, FakeChain(hotkeys={}), operator)

    def broken(store: Any, question_id: str, **_kwargs: Any) -> dict[str, Any]:
        raise RuntimeError("no scores artifact yet")

    monkeypatch.setattr("taotell.mechanism.records.record_question", broken)
    report = validator.tick(T0 + timedelta(minutes=30))
    assert report["finalized"] == 1  # scores/resolution are unaffected
    heartbeat = json.loads((tmp_path / "runtime" / "validator.json").read_text())
    assert heartbeat["evidence_errors"] == [
        {"question_id": item["id"], "error": "RuntimeError: no scores artifact yet"}
    ]


def test_large_anchor_skew_waits_for_the_next_tick(tmp_path: Path) -> None:
    item = question(0)
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([91]) * 32)

    clock_skew = parse_utc(item["resolves_at"]) + timedelta(seconds=2)

    class SkewedChain(FakeChain):
        async def block_at_or_after(self, moment: str) -> dict[str, Any]:
            anchor = await super().block_at_or_after(moment)
            ahead = clock_skew + timedelta(seconds=300)
            anchor["timestamp"] = format_utc(ahead)
            self.anchors[anchor["block_number"]] = ahead
            return anchor

    chain = SkewedChain(hotkeys={})
    validator = make_runtime(tmp_path, chain, operator)
    first = validator.tick(clock_skew)
    assert first["errors"] == [], first["errors"]
    assert first["proposed"] == 0 and first["finalized"] == 0


def test_small_anchor_skew_adopts_chain_time(tmp_path: Path) -> None:
    """The chain's block time can run a few seconds ahead of the host clock."""
    item = question(0)
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([98]) * 32)
    resolves_at = parse_utc(item["resolves_at"])

    class SlightlyAheadChain(FakeChain):
        async def block_at_or_after(self, moment: str) -> dict[str, Any]:
            anchor = await super().block_at_or_after(moment)
            ahead = resolves_at + timedelta(seconds=6)
            anchor["timestamp"] = format_utc(ahead)
            self.anchors[anchor["block_number"]] = ahead
            return anchor

    validator = make_runtime(tmp_path, SlightlyAheadChain(hotkeys={}), operator)
    report = validator.tick(resolves_at + timedelta(seconds=2))
    assert report["errors"] == [], report["errors"]
    assert report["finalized"] == 1


def test_mainnet_question_is_scored_with_the_delivery_subnet_identity(tmp_path: Path) -> None:
    """The 674 metagraph scores a mainnet question; its snapshot only settles it."""
    testnet = question(0)
    mainnet = question(1)
    mainnet["resolution_source"]["chain_id"] = "mainnet"
    mainnet["resolution_anchor"]["chain_id"] = "mainnet"
    write_questions(tmp_path, [testnet, mainnet])
    operator = Keypair.create_from_seed(bytes([92]) * 32)
    testnet_chain = FakeChain(hotkeys={})
    mainnet_chain = FakeChain(hotkeys={})  # netuid 18 metagraph has no 674 miner
    ports = {"test": testnet_chain, "finney": mainnet_chain}
    validator = runtime.RuntimeValidator(
        data_dir=tmp_path,
        network="test",
        netuid=42,
        wallet=object(),
        operator=operator,
        dispute_window=timedelta(0),
        chain=as_port(testnet_chain),
        chain_factory=lambda network: as_port(ports[network]),
        clock=SimClock(),
    )
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        miner = make_miner(0, tmp_path, server.url, testnet_chain, validator.clock)
        miner.tick(T0 + timedelta(seconds=10))
        miner.tick(T0 + timedelta(seconds=70))
        report = validator.tick(T0 + timedelta(minutes=30))
        assert report["errors"] == [], report["errors"]
        assert report["finalized"] == 2
        assert report["questions"]["scored"] == 2
        mainnet_scores = validator.services[mainnet["id"]].store.records(
            mainnet["id"], {"score"}
        )
        assert mainnet_scores
        assert mainnet_scores[-1]["stake_rao"] == str(10 * 10**9)  # from 674, not netuid 18
        assert validator.services[mainnet["id"]].score_rows()[
            0
        ].coldkey == "5Coldkey0"
    finally:
        server.shutdown()


def test_service_without_a_scoring_metagraph_excludes_unknown_miners(tmp_path: Path) -> None:
    """Default behaviour stays: the resolution snapshot is the identity source."""
    from taotell.subnet.snapshot import write_snapshot
    from taotell.subnet.validator import ValidatorService

    item = question(0)
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([93]) * 32)
    miner = Keypair.create_from_seed(bytes([41]) * 32)
    service = ValidatorService(
        question={**item, "chain_id": "test"},
        store=runtime.RecordStore(tmp_path),
        operator=operator,
        dispute_window=timedelta(0),
    )
    nonce = new_nonce()
    commit = build_commit(
        question=service.question,
        miner_hotkey=miner.ss58_address,
        probability_bp=6000,
        reason="snapshot identity",
        nonce=nonce,
        submission_id=new_submission_id(),
        created_at=T0 + timedelta(seconds=10),
        keypair=miner,
    )
    service.submit_commit(commit)
    service.submit_reveal(
        build_reveal(
            commit_record=commit,
            probability_bp=6000,
            reason="snapshot identity",
            nonce=nonce,
            created_at=T0 + timedelta(seconds=70),
            miner_hotkey=miner.ss58_address,
            keypair=miner,
        )
    )
    document = {
        "schema": 2,
        "chain_id": "test",
        "anchor": {
            "block_number": 900010,
            "block_hash": "0x" + "ab" * 32,
            "timestamp": format_utc(T0 + timedelta(minutes=11, seconds=2)),
        },
        "previous_block": {
            "block_number": 900009,
            "block_hash": "0x" + "ac" * 32,
            "timestamp": format_utc(T0 + timedelta(minutes=10, seconds=52)),
        },
        "captured_at": format_utc(T0 + timedelta(minutes=6)),
        "queries": {"SubnetworkN": [42, 10], "MaxAllowedUids": [42, 256]},
        "metagraph": [],  # the miner is not on this question's chain
    }
    snapshot = write_snapshot(tmp_path / "snapshots" / "test" / "900010.json", document)
    service.finalize(
        observed={"raw": "10", "value": 10}, outcome=1, snapshot=snapshot,
        now=T0 + timedelta(minutes=30),
    )
    assert service.store.records(item["id"], {"score"}) == []


def test_anchor_timestamp_with_offset_is_normalised(tmp_path: Path) -> None:
    item = question(0)
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([94]) * 32)

    class OffsetChain(FakeChain):
        async def block_at_or_after(self, moment: str) -> dict[str, Any]:
            anchor = await super().block_at_or_after(moment)
            anchor["timestamp"] = anchor["timestamp"].replace("Z", "+00:00")
            return anchor

    validator = make_runtime(tmp_path, OffsetChain(hotkeys={}), operator)
    report = validator.tick(T0 + timedelta(minutes=30))
    assert report["errors"] == [], report["errors"]
    assert report["finalized"] == 1


def test_weights_match_ignores_zero_weight_destinations() -> None:
    u16 = {"a": 13107, "b": 0, "c": 13107}
    uids = {"a": 1, "b": 2, "c": 3}
    # the chain keeps the zero destination in the row
    row = {1: 0.5, 2: 0.0, 3: 0.5}
    assert runtime._weights_match(row, u16, uids) is True
    changed = {1: 0.6, 2: 0.0, 3: 0.4}
    assert runtime._weights_match(changed, u16, uids) is False


def test_failed_set_weights_is_retried_and_not_persisted(tmp_path: Path) -> None:
    class RejectingChain(FakeChain):
        async def set_weights(self, netuid: int, u16: dict[str, int], wallet: Any) -> dict[str, Any]:
            self.pushes.append({"netuid": netuid, "u16": dict(u16), "block": self.block})
            return {"success": False, "message": "SettingWeightsTooFast"}

    chain = RejectingChain(hotkeys={})
    operator = Keypair.create_from_seed(bytes([95]) * 32)
    _ledger(chain, operator)
    validator, server = _six_question_run(tmp_path, chain)
    try:
        report = validator.tick(T0 + timedelta(minutes=15))
        assert report["weights"]["pushed"] is False
        assert "will retry" in report["weights"]["reason"]
        assert not (tmp_path / "runtime" / "weights.json").exists()
        second = validator.tick(T0 + timedelta(minutes=16))
        assert second["weights"]["pushed"] is False
        assert len(chain.pushes) == 2  # retried, not skipped by the interval
    finally:
        server.shutdown()


def test_finalize_is_deferred_when_the_scoring_identity_is_unavailable(tmp_path: Path) -> None:
    class NoIdentityChain(FakeChain):
        async def metagraph(self, netuid: int) -> list[dict[str, Any]]:
            raise RuntimeError("metagraph read failed")

    item = question(0)
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([96]) * 32)
    chain = NoIdentityChain(hotkeys={})
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        miner = make_miner(0, tmp_path, server.url, chain, validator.clock)
        miner.tick(T0 + timedelta(seconds=10))
        miner.tick(T0 + timedelta(seconds=70))
        report = validator.tick(T0 + timedelta(minutes=30))
        assert report["finalized"] == 0
        assert any("scoring identity unavailable" in err["error"] for err in report["errors"])
        service = validator.services[item["id"]]
        assert service.finalized_resolution() is None
        assert service.store.records(item["id"], {"score"}) == []
    finally:
        server.shutdown()


def test_scoring_identity_can_only_come_from_a_chain_port(tmp_path: Path) -> None:
    from taotell.subnet.validator import ScoringIdentity, ValidatorService

    item = question(0)
    operator = Keypair.create_from_seed(bytes([97]) * 32)

    # a raw dict is rejected by the service
    with pytest.raises(TypeError):
        ValidatorService(
            question={**item, "chain_id": "test"},
            store=runtime.RecordStore(tmp_path),
            operator=operator,
            scoring_identity={"5Hotkey": {"coldkey": "5Cold", "alpha_stake_rao": 1}},
        )

    # and the identity itself cannot be hand-built
    with pytest.raises(TypeError):
        ScoringIdentity(
            netuid=42,
            network="test",
            block_number=1,
            block_hash="ab" * 32,
            rows=(("5Hotkey", (("coldkey", "5Cold"), ("alpha_stake_rao", 1))),),
        )

    # a real port with monkeypatched methods is the only accepted construction
    port = runtime.SubnetChainPort("test")

    async def port_head() -> dict[str, Any]:
        return {
            "chain_id": "test",
            "block_number": 900100,
            "block_hash": "0x" + "cd" * 32,
            "timestamp": format_utc(T0),
        }

    async def port_metagraph(netuid: int) -> list[dict[str, Any]]:
        return [{"hotkey": "5H", "coldkey": "5C", "alpha_stake_rao": 1, "uid": 1}]

    port.head = port_head  # type: ignore[method-assign]
    port.metagraph = port_metagraph  # type: ignore[method-assign]

    identity = asyncio.run(
        ScoringIdentity.from_chain_port(port, netuid=42, network="test")
    )
    assert identity.netuid == 42 and identity.network == "test"
    assert identity.block_hash == "cd" * 32
    # frozen rows: mutation is rejected
    with pytest.raises(TypeError):
        identity.rows[0][1][0][1] = "tampered"  # type: ignore[index]

    # dataclasses.replace must not be able to forge rows: _token is init=False,
    # so the copy is built without it and __post_init__ raises TypeError
    forged = (("5Hotkey", (("coldkey", "5Cold"), ("alpha_stake_rao", 1))),)
    with pytest.raises(TypeError):
        dataclasses.replace(identity, rows=forged)
    # and the token itself is not an accepted replace() keyword
    with pytest.raises(ValueError):
        dataclasses.replace(identity, _token=object())
    # a port for another chain cannot be relabelled
    with pytest.raises(ValueError):
        asyncio.run(ScoringIdentity.from_chain_port(port, netuid=42, network="mainnet"))

    # SubnetChainPort is final: a subclass cannot be defined at all, even if the
    # caller imports the capability token
    from taotell.subnet.runtime import _PORT_TOKEN

    with pytest.raises(TypeError) as subclass_error:

        class Forged(runtime.SubnetChainPort):
            def __init__(self) -> None:
                object.__setattr__(self, "_port_token", _PORT_TOKEN)

    assert "final" in str(subclass_error.value)

    # an object can fake isinstance() with a __class__ property; the factory
    # requires the exact type, so this spoof is rejected even with the token
    class Spoof:
        __class__ = property(lambda self: runtime.SubnetChainPort)

        def __init__(self) -> None:
            object.__setattr__(self, "_port_token", _PORT_TOKEN)

        async def head(self) -> dict[str, Any]:
            return {
                "chain_id": "test",
                "block_number": 1,
                "block_hash": "0x" + "12" * 32,
                "timestamp": format_utc(T0),
            }

        async def metagraph(self, netuid: int) -> list[dict[str, Any]]:
            return [{"hotkey": "5Spoof", "coldkey": "5Cold", "alpha_stake_rao": 1, "uid": 1}]

    spoof = Spoof()
    assert isinstance(spoof, runtime.SubnetChainPort)  # the spoof defeats isinstance
    assert type(spoof) is not runtime.SubnetChainPort
    with pytest.raises(TypeError) as spoof_error:
        asyncio.run(ScoringIdentity.from_chain_port(spoof, netuid=42))
    assert "real subnet.runtime.SubnetChainPort" in str(spoof_error.value)

    # ...while a real instance with monkeypatched methods (tests' fake chain)
    # is still accepted, because its exact type is unchanged
    assert type(port) is runtime.SubnetChainPort
    # a fake object without head/metagraph is not a port
    with pytest.raises(TypeError):
        asyncio.run(ScoringIdentity.from_chain_port(object(), netuid=42))

    # a duck-typed port that only implements head/metagraph is rejected: the
    # identity factory requires the nominal SubnetChainPort capability
    class DuckPort:
        async def head(self) -> dict[str, Any]:
            return {
                "chain_id": "test",
                "block_number": 1,
                "block_hash": "0x" + "ef" * 32,
                "timestamp": format_utc(T0),
            }

        async def metagraph(self, netuid: int) -> list[dict[str, Any]]:
            return [{"hotkey": "5Duck", "coldkey": "5Cold", "alpha_stake_rao": 1, "uid": 1}]

    with pytest.raises(TypeError) as duck_error:
        asyncio.run(ScoringIdentity.from_chain_port(DuckPort(), netuid=42))
    assert "SubnetChainPort" in str(duck_error.value)

    # a SubnetChainPort built without __init__ has no capability token either
    bypass = object.__new__(runtime.SubnetChainPort)
    with pytest.raises(TypeError):
        asyncio.run(ScoringIdentity.from_chain_port(bypass, netuid=42))

    service = ValidatorService(
        question={**item, "chain_id": "test"},
        store=runtime.RecordStore(tmp_path),
        operator=operator,
        scoring_identity=identity,
    )
    assert service.scoring_identity.netuid == 42


def test_miner_never_invents_a_domain_for_an_exchange_question(tmp_path: Path) -> None:
    item = {key: value for key, value in price_question().items() if key != "chain_id"}
    write_questions(tmp_path, [item])
    miner = runtime.RuntimeMiner(
        data_dir=tmp_path,
        validator_url="http://127.0.0.1:1",
        keypair=Keypair.create_from_seed(bytes([41]) * 32),
        network="test",
    )
    # An exchange question must declare its own record domain; the --network
    # shim only serves chain-sourced runtime questions.
    assert "chain_id" not in miner.questions[item["id"]]
    from taotell.mechanism.submission import SubmissionError, question_chain_id

    with pytest.raises(SubmissionError, match="no chain_id"):
        question_chain_id(miner.questions[item["id"]])


def test_miner_refuses_to_sign_a_domainless_exchange_question(tmp_path: Path) -> None:
    """No frozen domain: the miner reports a refusal, not a bare KeyError."""
    item = {key: value for key, value in price_question().items() if key != "chain_id"}
    opens = T0 - timedelta(minutes=5)
    closes = T0 + timedelta(minutes=1)
    reveal_ends = T0 + timedelta(minutes=6)
    resolves = T0 + timedelta(days=1)
    candle_open = format_utc(resolves - timedelta(days=1))
    item.update(
        {
            "id": f"taousdt-close-300-{resolves.strftime('%Y%m%d')}",
            "opens_at": format_utc(opens),
            "closes_at": format_utc(closes),
            "reveal_ends_at": format_utc(reveal_ends),
            "resolves_at": format_utc(resolves),
        }
    )
    item["resolution_source"]["candle_open"] = candle_open
    item["resolution_anchor"]["candle_open"] = candle_open
    write_questions(tmp_path, [item])
    miner = make_miner(1, tmp_path, "http://127.0.0.1:1", FakeChain(hotkeys={}))
    assert "chain_id" not in miner.questions[item["id"]]

    report = miner.tick(T0)
    assert report["actions"] == []
    assert report["committed"] == 0
    assert any(
        entry.get("code") == "invalid_question"
        and entry.get("error") == "question has no chain_id; refusing to sign (exchange source)"
        for entry in report["errors"]
    ), report["errors"]


def test_miner_keeps_a_declared_price_question_chain_id(tmp_path: Path) -> None:
    """A registry price question declares its record domain; --network cannot win."""
    item = {**price_question(), "chain_id": "mainnet"}
    write_questions(tmp_path, [item])
    miner = runtime.RuntimeMiner(
        data_dir=tmp_path,
        validator_url="http://127.0.0.1:1",
        keypair=Keypair.create_from_seed(bytes([42]) * 32),
        network="test",
    )
    assert miner.questions[item["id"]]["chain_id"] == "mainnet"


def test_validator_keeps_a_declared_price_question_chain_id(tmp_path: Path) -> None:
    """The validator reads the same frozen field; it does not re-derive it."""
    item = {**price_question(), "chain_id": "mainnet"}
    write_questions(tmp_path, [item])
    validator = make_price_runtime(
        tmp_path,
        FakeChain(hotkeys={}),
        Keypair.create_from_seed(bytes([85]) * 32),
        lambda source: candle(),
    )
    assert validator.services[item["id"]].question["chain_id"] == "mainnet"


def test_price_question_with_submissions_scores_and_joins_evidence(tmp_path: Path) -> None:
    """Full price path: candle settle -> score -> mechanism evidence join."""
    item = price_question()
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([84]) * 32)
    miner_key = Keypair.create_from_seed(bytes([32]) * 32)
    chain = FakeChain(hotkeys={miner_key.ss58_address: {"coldkey": "5ColdkeyP", "stake_rao": 10 * 10**9}})
    validator = make_price_runtime(tmp_path, chain, operator, lambda source: candle())
    service = validator.services[item["id"]]

    nonce = new_nonce()
    commit = build_commit(
        question=service.question,
        miner_hotkey=miner_key.ss58_address,
        probability_bp=7400,
        reason="price baseline",
        nonce=nonce,
        submission_id=new_submission_id(),
        created_at=parse_utc("2026-12-10T12:00:00Z"),
        keypair=miner_key,
    )
    service.submit_commit(commit)
    service.submit_reveal(
        build_reveal(
            commit_record=commit,
            probability_bp=7400,
            reason="price baseline",
            nonce=nonce,
            created_at=parse_utc("2026-12-11T12:00:00Z"),
            miner_hotkey=miner_key.ss58_address,
            keypair=miner_key,
        )
    )
    report = validator.tick(T0 + timedelta(days=1, hours=2))
    assert report["errors"] == [], report["errors"]
    assert report["finalized"] == 1
    scores = service.store.records(item["id"], {"score"})
    assert scores and scores[-1]["brier_bp"] == 676
    # the mechanism evidence join works on a price question with scores
    assert (tmp_path / "evidence" / f"{item['id']}.json").exists()
    joined = json.loads((tmp_path / "evidence" / f"{item['id']}.json").read_text())
    assert joined["resolution_status"] == "finalized"
    assert joined["n_scores"] == 1


def test_miner_waits_for_opens_at_before_committing(tmp_path: Path) -> None:
    """Wave-2 questions must not be committed before their opens_at."""
    wave2 = question(0)
    opens = T0 + timedelta(minutes=10)
    closes = opens + timedelta(minutes=10)
    wave2.update(
        {
            "opens_at": format_utc(opens),
            "closes_at": format_utc(closes),
            "reveal_ends_at": format_utc(closes + timedelta(minutes=5)),
            "resolves_at": format_utc(closes + timedelta(minutes=10)),
        }
    )
    wave2["resolution_anchor"]["at"] = wave2["resolves_at"]
    write_questions(tmp_path, [wave2])
    chain = FakeChain(hotkeys={})
    miner = make_miner(1, tmp_path, "http://127.0.0.1:1", chain)

    early = miner.tick(T0)
    assert early["actions"] == []
    assert early["committed"] == 0
    still_early = miner.tick(opens - timedelta(seconds=1))
    assert still_early["actions"] == []

    server_chain = FakeChain(hotkeys={})
    operator = Keypair.create_from_seed(bytes([85]) * 32)
    validator = make_runtime(tmp_path, server_chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        live_miner = make_miner(1, tmp_path, server.url, server_chain, validator.clock)
        on_time = live_miner.tick(opens + timedelta(seconds=1))
        assert [action["action"] for action in on_time["actions"]] == ["commit"]
    finally:
        server.shutdown()


def test_miner_reveals_only_after_the_close(tmp_path: Path) -> None:
    item = question(0)  # opens T0-5min, closes T0+60s, reveal ends T0+6min
    write_questions(tmp_path, [item])
    chain = FakeChain(hotkeys={})
    operator = Keypair.create_from_seed(bytes([86]) * 32)
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        miner = make_miner(1, tmp_path, server.url, chain, validator.clock)
        assert [a["action"] for a in miner.tick(T0 + timedelta(seconds=10))["actions"]] == ["commit"]
        # still inside the commit window: no reveal may be sent yet
        assert miner.tick(T0 + timedelta(seconds=30))["actions"] == []
        assert miner.tick(T0 + timedelta(seconds=59))["actions"] == []
        assert [a["action"] for a in miner.tick(T0 + timedelta(seconds=61))["actions"]] == ["reveal"]
    finally:
        server.shutdown()


def test_miner_ignores_a_price_question_whose_window_has_passed(tmp_path: Path) -> None:
    item = price_question()  # windows in 2026-12-10..12, candle opens 12-14
    write_questions(tmp_path, [item])
    chain = FakeChain(hotkeys={})
    miner = make_miner(1, tmp_path, "http://127.0.0.1:1", chain)
    report = miner.tick(T0 + timedelta(days=1))  # after reveal_ends_at
    assert report["actions"] == []
    assert report["committed"] == 0


def test_two_questions_in_the_same_block_keep_separate_snapshots(tmp_path: Path) -> None:
    """The wave resolves several questions in one block; snapshots must not collide."""
    first = question(0)  # netuid 42, SubnetworkN
    second = question(1)
    # a different subnet and therefore different snapshot content: with the old
    # block-only path the second capture would overwrite the first, so this test
    # fails on the pre-fix code even though both questions share one block
    second["resolution_source"]["netuid"] = 43
    second["void_conditions"] = [
        {"kind": "netuid_missing", "netuid": 43, "at": "anchor"},
        {"kind": "storage_item_missing", "item": "SubnetworkN", "netuid": 43, "at": "anchor"},
    ]
    write_questions(tmp_path, [first, second])
    operator = Keypair.create_from_seed(bytes([87]) * 32)

    class SameBlockChain(FakeChain):
        async def block_at_or_after(self, moment: str) -> dict[str, Any]:
            anchor_time = parse_utc(moment)
            self.block = 900_500  # every question resolves on the same block
            self.anchors[self.block] = anchor_time
            return {
                "chain_id": "test",
                "block_number": self.block,
                "block_hash": "0x" + "bd" * 32,
                "timestamp": format_utc(anchor_time),
            }

    chain = SameBlockChain(hotkeys={})
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        miner = make_miner(0, tmp_path, server.url, chain, validator.clock)
        miner.tick(T0 + timedelta(seconds=10))
        miner.tick(T0 + timedelta(seconds=70))
        report = validator.tick(T0 + timedelta(minutes=30))
    finally:
        server.shutdown()
    assert report["errors"] == [], report["errors"]
    assert report["finalized"] == 2

    paths = set()
    netuids = set()
    for item in (first, second):
        resolution = validator.services[item["id"]].finalized_resolution()
        reference = resolution["source_snapshot"]
        path = Path(reference["path"])
        assert path.exists()
        assert item["id"] in path.name  # per-question, not just the block number
        snapshot = Snapshot.load(path)
        snapshot.check(reference)  # the recorded sha256/state_hash still match
        netuids.add(snapshot.query("SubnetworkN")[0])
        paths.add(reference["path"])
    assert len(paths) == 2
    assert netuids == {42, 43}  # each snapshot holds its own subnet's read
    assert validator.store.verify()["ok"] is True
    # both questions scored the miner
    assert len(validator.services[first["id"]].store.records(first["id"], {"score"})) == 1
    assert len(validator.services[second["id"]].store.records(second["id"], {"score"})) == 1

    # the independent verifier accepts both resolutions from their own snapshots
    from taotell.mechanism.store import Store
    from taotell.mechanism.verify import verify_all

    report = verify_all(Store.open(tmp_path))
    assert report["ok"] is True
    assert len(report["reports"]) == 2


def test_miner_hot_reloads_new_question_without_restart_or_duplicate(tmp_path: Path) -> None:
    """A question published while the miner runs is committed/revealed without a restart."""
    first = question(0)
    write_questions(tmp_path, [first])
    operator = Keypair.create_from_seed(bytes([61]) * 32)
    chain = FakeChain(hotkeys={})
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        miner = make_miner(1, tmp_path, server.url, chain, validator.clock)
        initial = miner.tick(T0 + timedelta(seconds=10))
        assert [item["question_id"] for item in initial["actions"]] == [first["id"]]

        # The late question appears on disk while the miner process is alive;
        # it opens 30s after T0, closes at +90s and reveals through +120s.
        late = question(1)
        late.update(
            {
                "opens_at": format_utc(T0 + timedelta(seconds=30)),
                "closes_at": format_utc(T0 + timedelta(seconds=90)),
                "reveal_ends_at": format_utc(T0 + timedelta(seconds=120)),
                "resolves_at": format_utc(T0 + timedelta(seconds=150)),
            }
        )
        late["resolution_anchor"]["at"] = late["resolves_at"]
        late_path = tmp_path / "questions" / f"{late['id']}.json"
        late_path.write_bytes(json.dumps(late, indent=2).encode("utf-8"))
        first_path = tmp_path / "questions" / f"{first['id']}.json"
        late_before, first_before = late_path.read_bytes(), first_path.read_bytes()

        # Reload happens every tick: before opens_at nothing, after opens_at a commit.
        assert miner.tick(T0 + timedelta(seconds=20))["actions"] == []
        added = miner.tick(T0 + timedelta(seconds=31))
        assert [(item["action"], item["question_id"]) for item in added["actions"]] == [
            ("commit", late["id"])
        ]
        # A second tick in the same window must not submit the commit again.
        assert miner.tick(T0 + timedelta(seconds=40))["actions"] == []
        assert len(validator.store.records(late["id"], {"commit"})) == 1

        revealed = miner.tick(T0 + timedelta(seconds=91))
        assert (late["id"], "reveal") in [
            (item["question_id"], item["action"]) for item in revealed["actions"]
        ]
        # Another tick must not duplicate either side.
        assert miner.tick(T0 + timedelta(seconds=92))["actions"] == []
        assert len(validator.store.records(late["id"], {"reveal"})) == 1
        assert len(validator.store.records(first["id"], {"commit"})) == 1
        # Official question files are never rewritten by the miner.
        assert late_path.read_bytes() == late_before
        assert first_path.read_bytes() == first_before
        state = json.loads((tmp_path / "runtime" / "miners" / f"{miner.hotkey}.json").read_text())
        assert set(state["questions"]) >= {first["id"], late["id"]}
    finally:
        server.shutdown()


def test_validator_catches_up_on_missed_daily_rounds_without_fabricating_scores(
    tmp_path: Path,
) -> None:
    """Validator down past resolve: propose then finalize on time, zero forecasts stay zero."""
    from taotell.mechanism.store import Store
    from taotell.mechanism.verify import verify_all

    questions = [question(0), question(1)]
    write_questions(tmp_path, questions)
    operator = Keypair.create_from_seed(bytes([62]) * 32)
    chain = FakeChain(hotkeys={})
    validator = runtime.RuntimeValidator(
        data_dir=tmp_path,
        network="test",
        netuid=42,
        wallet=object(),
        operator=operator,
        dispute_window=timedelta(hours=2),
        chain=as_port(chain),
    )
    late_now = T0 + timedelta(days=1)  # both commit and reveal windows are long past

    # A miner started/ticks now must not invent a forecast for a closed window.
    miner = make_miner(1, tmp_path, "http://127.0.0.1:1", chain)
    missed = miner.tick(late_now)
    assert missed["actions"] == []
    assert missed["committed"] == 0

    store = runtime.RecordStore(tmp_path)
    first_tick = validator.tick(late_now)
    assert first_tick["proposed"] == 2
    assert first_tick["finalized"] == 0
    assert first_tick["questions"]["pending"] == 2
    for item in questions:
        assert store.records(item["id"], {"commit", "reveal", "score"}) == []
        pending = store.records(item["id"], {"resolution"})
        assert pending and pending[0]["status"] == "proposed"

    final_tick = validator.tick(late_now + timedelta(hours=2, seconds=1))
    assert final_tick["finalized"] == 2
    assert final_tick["questions"]["finalized"] == 2
    assert final_tick["questions"]["scored"] == 0
    for item in questions:
        assert store.records(item["id"], {"commit", "reveal", "score"}) == []
        resolutions = store.records(item["id"], {"resolution"})
        assert any(record["status"] == "finalized" for record in resolutions)
        evidence = json.loads((tmp_path / "evidence" / f"{item['id']}.json").read_text())
        assert evidence["resolution_status"] == "finalized"
        assert evidence["n_scores"] == 0
        assert evidence["scores"] == []
    report = verify_all(Store.open(tmp_path), now=format_utc(late_now + timedelta(hours=2, seconds=1)))
    assert report["ok"] is True, [r["errors"] for r in report["reports"] if not r["ok"]]
    assert report["n_failed"] == 0


def test_write_json_uses_unique_tmp_and_reports_tcc_permission_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "validator.json"
    target.write_text("old\n", encoding="utf-8")

    def deny(src: str, dst: Any) -> None:
        raise PermissionError(1, "Operation not permitted", src, None, str(dst))

    monkeypatch.setattr(runtime.os, "replace", deny)
    with pytest.raises(runtime.RuntimeStorageError, match="TCC"):
        runtime._write_json(target, {"a": 1})
    assert target.read_text(encoding="utf-8") == "old\n"
    assert list(tmp_path.iterdir()) == [target]  # unique tmp cleaned up


def test_miner_tick_reports_state_write_failure_without_committing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = question(0)
    write_questions(tmp_path, [item])
    chain = FakeChain(hotkeys={})
    operator = Keypair.create_from_seed(bytes([63]) * 32)
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        miner = make_miner(1, tmp_path, server.url, chain, validator.clock)

        def denied(path: Path, payload: dict[str, Any]) -> None:
            raise runtime.RuntimeStorageError(f"state write denied: {path.name}")

        monkeypatch.setattr(runtime, "_write_json", denied)
        report = miner.tick(T0 + timedelta(seconds=10))
        assert report["actions"] == []
        assert any("state write denied" in entry["error"] for entry in report["errors"])
        # Nothing was signed/sent because the nonce/submission id could not be persisted first.
        assert validator.store.records(item["id"], {"commit"}) == []
    finally:
        server.shutdown()


def test_validator_tick_survives_heartbeat_write_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    item = question(0)
    write_questions(tmp_path, [item])
    validator = make_runtime(tmp_path, FakeChain(hotkeys={}), Keypair.create_from_seed(bytes([64]) * 32))
    real = runtime._write_json

    def broken(path: Path, payload: dict[str, Any]) -> None:
        if path.name == "validator.json":
            raise runtime.RuntimeStorageError("heartbeat write denied")
        real(path, payload)

    monkeypatch.setattr(runtime, "_write_json", broken)
    report = validator.tick(T0 + timedelta(seconds=1))
    assert any("heartbeat write failed" in entry["error"] for entry in report["errors"])


def test_finalized_score_write_failure_recovers_next_tick_without_duplicates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Finalized record stays durable when scoring fails; next tick heals scores."""
    from taotell.mechanism.store import Store
    from taotell.mechanism.verify import verify_all
    from taotell.subnet.validator import ValidatorService

    item = question(0)
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([71]) * 32)
    chain = FakeChain(hotkeys={})
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        miner = make_miner(1, tmp_path, server.url, chain, validator.clock)
        assert [a["action"] for a in miner.tick(T0 + timedelta(seconds=10))["actions"]] == ["commit"]
        assert [a["action"] for a in miner.tick(T0 + timedelta(seconds=61))["actions"]] == ["reveal"]

        original = ValidatorService._write_scores
        calls = {"n": 0}

        def flaky(self: Any, resolution: dict[str, Any], moment: datetime) -> list[dict[str, Any]]:
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("simulated score write failure")
            return original(self, resolution, moment)

        monkeypatch.setattr(ValidatorService, "_write_scores", flaky)
        first = validator.tick(T0 + timedelta(minutes=30))
        service = validator.services_snapshot()[item["id"]]
        assert service.finalized_resolution() is not None
        assert service.store.records(item["id"], {"score"}) == []
        assert any("simulated score write failure" in e["error"] for e in first["errors"])

        sync_calls = {"n": 0}
        weight_calls = {"n": 0}
        original_sync = ValidatorService._sync_score_weights
        original_weights = ValidatorService.weights

        def spy_sync(self: Any, weights: Any, moment: datetime) -> Any:
            sync_calls["n"] += 1
            return original_sync(self, weights, moment)

        def spy_weights(self: Any, now: datetime | None = None) -> Any:
            weight_calls["n"] += 1
            return original_weights(self, now=now)

        monkeypatch.setattr(ValidatorService, "_sync_score_weights", spy_sync)
        monkeypatch.setattr(ValidatorService, "weights", spy_weights)

        second = validator.tick(T0 + timedelta(minutes=31))
        scores = service.store.records(item["id"], {"score"})
        assert len(scores) == 1
        assert not any("simulated score write failure" in e["error"] for e in second["errors"])
        # The recovery tick wrote the missing row and synced weights exactly once.
        assert sync_calls["n"] == 1
        report = verify_all(Store.open(tmp_path))
        assert report["ok"] is True, [r["errors"] for r in report["reports"] if not r["ok"]]

        # A healthy finalized question takes the lightweight path: no snapshot,
        # no weights(), no _sync_score_weights(), no extra score record.
        before_weights = weight_calls["n"]
        assert service.ensure_scores(service.finalized_resolution()) == []
        assert weight_calls["n"] == before_weights
        validator.tick(T0 + timedelta(minutes=32))
        assert sync_calls["n"] == 1
        assert len(service.store.records(item["id"], {"score"})) == 1
        # Only the validator's once-per-tick _push_weights() may call weights().
        assert weight_calls["n"] - before_weights <= 2
    finally:
        server.shutdown()


def test_concurrent_question_reload_http_intake_tick_no_404_no_lost_questions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Publishing questions, HTTP commits and validator ticks may race safely."""
    base = question(0)
    write_questions(tmp_path, [base])
    operator = Keypair.create_from_seed(bytes([72]) * 32)
    chain = FakeChain(hotkeys={})
    validator = runtime.RuntimeValidator(
        data_dir=tmp_path,
        network="test",
        netuid=42,
        wallet=object(),
        operator=operator,
        dispute_window=timedelta(0),
        chain=as_port(chain),
        clock=SimClock(T0 + timedelta(seconds=10)),
    )
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        miner_key = Keypair.create_from_seed(bytes([73]) * 32)
        chain.hotkeys[miner_key.ss58_address] = {"coldkey": "5ColdConcurrent", "stake_rao": 10 * 10**9}
        new_questions = []
        for index in range(1, 13):
            item = question(100 + index)
            item["id"] = f"rt-concurrent-{index}-20261214"
            new_questions.append(item)

        errors: list[tuple[str, str]] = []
        committed: list[str] = []
        committed_lock = threading.Lock()

        def publish() -> None:
            try:
                for item in new_questions:
                    path = tmp_path / "questions" / f"{item['id']}.json"
                    temporary = path.with_suffix(".tmp")
                    temporary.write_text(json.dumps(item), encoding="utf-8")
                    os.replace(temporary, path)
                    time.sleep(0.01)
            except Exception as error:  # noqa: BLE001
                errors.append(("publisher", repr(error)))

        def submit_group(group: list[dict[str, Any]]) -> None:
            try:
                for item in group:
                    path = tmp_path / "questions" / f"{item['id']}.json"
                    while not path.exists():
                        time.sleep(0.001)
                    record = build_commit(
                        question=runtime.runtime_question(item, "test"),
                        miner_hotkey=miner_key.ss58_address,
                        probability_bp=6000,
                        reason="concurrent hot reload test",
                        nonce=new_nonce(),
                        created_at=T0 + timedelta(seconds=10),
                        submission_id=new_submission_id(),
                        keypair=miner_key,
                    )
                    stored = runtime.http_request(server.url + "/commit", record, 10)
                    with committed_lock:
                        committed.append(stored["id"])
            except Exception as error:  # noqa: BLE001
                errors.append(("submitter", repr(error)))

        def tick_loop() -> None:
            try:
                for offset in range(6):
                    validator.tick(T0 + timedelta(seconds=10 + offset))
            except Exception as error:  # noqa: BLE001
                errors.append(("ticker", repr(error)))

        publication = threading.Thread(target=publish)
        submitters = [
            threading.Thread(target=submit_group, args=(new_questions[index::3],))
            for index in range(3)
        ]
        ticker = threading.Thread(target=tick_loop)
        publication.start()
        for thread in submitters:
            thread.start()
        ticker.start()
        for thread in [publication, *submitters, ticker]:
            thread.join(timeout=30)
            assert not thread.is_alive()

        assert errors == []
        assert len(committed) == len(new_questions)
        questions_snapshot = validator.questions_snapshot()
        services_snapshot = validator.services_snapshot()
        for item in new_questions:
            assert item["id"] in questions_snapshot
            assert item["id"] in services_snapshot
            records = services_snapshot[item["id"]].store.records(item["id"], {"commit"})
            assert len(records) == 1

        # An unknown id with no question file must NOT trigger a full rescan.
        reloads = {"n": 0}
        original_reload = runtime.RuntimeValidator.reload_questions

        def counting_reload(self: runtime.RuntimeValidator) -> None:
            reloads["n"] += 1
            original_reload(self)

        monkeypatch.setattr(runtime.RuntimeValidator, "reload_questions", counting_reload)
        unknown = {**base, "id": "rt-unknown-concurrent-20261214"}
        unknown_record = build_commit(
            question=runtime.runtime_question(unknown, "test"),
            miner_hotkey=miner_key.ss58_address,
            probability_bp=6000,
            reason="unknown id must not reload",
            nonce=new_nonce(),
            created_at=T0 + timedelta(seconds=10),
            submission_id=new_submission_id(),
            keypair=miner_key,
        )
        with pytest.raises(ProtocolError) as missing:
            runtime.http_request(server.url + "/commit", unknown_record, 10)
        assert missing.value.code == "not_found"
        assert reloads["n"] == 0
        # Once the file exists, the same request triggers a reload and is accepted.
        (tmp_path / "questions" / f"{unknown['id']}.json").write_text(
            json.dumps(unknown), encoding="utf-8"
        )
        stored = runtime.http_request(server.url + "/commit", unknown_record, 10)
        assert stored["question_id"] == unknown["id"]
        assert reloads["n"] >= 1
    finally:
        server.shutdown()


def test_runtime_http_enforces_server_clock_and_closed_questions(tmp_path: Path) -> None:
    item = question(0)
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([61]) * 32)
    chain = FakeChain(hotkeys={})
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    miner_key = Keypair.create_from_seed(bytes([60]) * 32)
    try:
        def make_commit(created_at: datetime, submission_id: str) -> dict[str, Any]:
            return build_commit(
                question=validator.services[item["id"]].question,
                miner_hotkey=miner_key.ss58_address,
                probability_bp=7000,
                reason="clock test",
                nonce=new_nonce(),
                submission_id=submission_id,
                created_at=created_at,
                keypair=miner_key,
            )

        # Self-reported expired timestamp on a server clock inside the window.
        stale = make_commit(T0 - timedelta(minutes=3), new_submission_id())
        validator.clock.set(T0 + timedelta(seconds=10))
        with pytest.raises(ProtocolError) as caught:
            runtime_http(server.url + "/commit", stale)
        assert caught.value.code == "clock_skew"

        # Self-reported future timestamp on a server clock inside the window.
        future = make_commit(T0 + timedelta(seconds=55), new_submission_id())
        validator.clock.set(T0 + timedelta(seconds=10))
        with pytest.raises(ProtocolError) as caught:
            runtime_http(server.url + "/commit", future)
        assert caught.value.code == "clock_skew"

        # Commit arrived after closes_at even though created_at claims it was earlier.
        closed = make_commit(T0 + timedelta(seconds=50), new_submission_id())
        validator.clock.set(T0 + timedelta(seconds=65))
        with pytest.raises(ProtocolError) as caught:
            runtime_http(server.url + "/commit", closed)
        assert caught.value.code == "question_closed"

        # A valid commit inside the window is accepted.
        valid = make_commit(T0 + timedelta(seconds=10), new_submission_id())
        validator.clock.set(T0 + timedelta(seconds=12))
        stored = runtime_http(server.url + "/commit", valid)
        assert stored["id"] == valid["id"]

        # Reveal after reveal_ends_at is rejected against the server clock.
        late_reveal = build_reveal(
            commit_record=valid,
            probability_bp=7000,
            reason="clock test",
            nonce="f" * 64,
            created_at=T0 + timedelta(minutes=5, seconds=50),
            miner_hotkey=miner_key.ss58_address,
            keypair=miner_key,
        )
        validator.clock.set(T0 + timedelta(minutes=6, seconds=5))
        with pytest.raises(ProtocolError) as caught:
            runtime_http(server.url + "/reveal", late_reveal)
        assert caught.value.code == "not_revealed"

        # Once finalized, even a record with valid timestamps is refused.
        chain.hotkeys[miner_key.ss58_address] = {
            "coldkey": "5ColdkeyClock",
            "stake_rao": 10 * 10**9,
        }
        validator.clock.set(T0 + timedelta(minutes=2))
        report = validator.tick(T0 + timedelta(minutes=30))
        assert report["finalized"] == 1
        after = make_commit(T0 + timedelta(seconds=12), new_submission_id())
        validator.clock.set(T0 + timedelta(seconds=12))
        with pytest.raises(ProtocolError) as caught:
            runtime_http(server.url + "/commit", after)
        assert caught.value.code == "question_closed"
    finally:
        server.shutdown()


def test_runtime_ensure_scores_applies_next_round_cooldown(tmp_path: Path) -> None:
    from taotell.subnet.protocol import build_reveal

    first = question(0)
    first["id"] = "rt-cooldown-1-20261214"
    first.update(
        {
            "opens_at": format_utc(T0 - timedelta(minutes=5)),
            "closes_at": format_utc(T0 + timedelta(seconds=60)),
            "reveal_ends_at": format_utc(T0 + timedelta(minutes=5)),
            "resolves_at": format_utc(T0 + timedelta(minutes=10)),
        }
    )
    second = question(1)
    second["id"] = "rt-cooldown-2-20261214"
    second.update(
        {
            "opens_at": format_utc(T0 - timedelta(minutes=5)),
            "closes_at": format_utc(T0 + timedelta(minutes=6)),
            "reveal_ends_at": format_utc(T0 + timedelta(minutes=11)),
            "resolves_at": format_utc(T0 + timedelta(minutes=20)),
        }
    )
    for item in (first, second):
        item["resolution_anchor"]["at"] = item["resolves_at"]
    write_questions(tmp_path, [first, second])
    operator = Keypair.create_from_seed(bytes([62]) * 32)
    chain = FakeChain(hotkeys={})
    lazy = Keypair.create_from_seed(bytes([63]) * 32)
    honest = Keypair.create_from_seed(bytes([64]) * 32)
    for index, keypair in enumerate((lazy, honest), start=1):
        chain.hotkeys[keypair.ss58_address] = {
            "coldkey": f"5ColdkeyCooldown{index}",
            "stake_rao": 10 * 10**9,
        }
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        def submit(
            keypair: Any,
            item: dict[str, Any],
            probability: int,
            reveal: bool,
            reveal_at: datetime = T0 + timedelta(minutes=3),
        ) -> None:
            service = validator.services[item["id"]]
            nonce = new_nonce()
            commit = build_commit(
                question=service.question,
                miner_hotkey=keypair.ss58_address,
                probability_bp=probability,
                reason="cooldown test",
                nonce=nonce,
                submission_id=new_submission_id(),
                created_at=T0 + timedelta(seconds=10),
                keypair=keypair,
            )
            validator.clock.set(T0 + timedelta(seconds=11))
            runtime_http(server.url + "/commit", commit)
            if not reveal:
                return
            recorded = build_reveal(
                commit_record=commit,
                probability_bp=probability,
                reason="cooldown test",
                nonce=nonce,
                created_at=reveal_at,
                miner_hotkey=keypair.ss58_address,
                keypair=keypair,
            )
            validator.clock.set(reveal_at + timedelta(seconds=1))
            runtime_http(server.url + "/reveal", recorded)

        # Round 1: lazy commits but never reveals; honest commits and reveals.
        submit(lazy, first, 7000, reveal=False)
        submit(honest, first, 7000, reveal=True, reveal_at=T0 + timedelta(minutes=3))
        # Round 2: both commit and reveal normally.
        submit(lazy, second, 7000, reveal=True, reveal_at=T0 + timedelta(minutes=7))
        submit(honest, second, 7000, reveal=True, reveal_at=T0 + timedelta(minutes=7))

        report = validator.tick(T0 + timedelta(minutes=30))
        assert report["errors"] == [], report["errors"]
        assert report["finalized"] == 2
        first_scores = validator.services[first["id"]].store.records(first["id"], {"score"})
        second_scores = validator.services[second["id"]].store.records(second["id"], {"score"})
        assert {row["miner_hotkey"] for row in first_scores} == {honest.ss58_address}
        # The lazy miner is cooled out of the next round on the live runtime path.
        assert {row["miner_hotkey"] for row in second_scores} == {honest.ss58_address}
        joined = json.loads(
            (tmp_path / "evidence" / f"{second['id']}.json").read_text(encoding="utf-8")
        )
        assert joined["n_scores"] == 1
        assert [row["miner_hotkey"] for row in joined["scores"]] == [honest.ss58_address]
        # The lazy miner's round-2 submission was ineligible: no score row exists.
        assert not any(
            row["miner_hotkey"] == lazy.ss58_address for row in second_scores
        )
    finally:
        server.shutdown()


def test_runtime_all_cooled_reveals_verify_with_zero_scores(tmp_path: Path) -> None:
    from taotell.mechanism.store import Store
    from taotell.mechanism.verify import verify_all
    from taotell.subnet.protocol import build_reveal

    first = question(0)
    first["id"] = "rt-allcool-1-20261214"
    first.update(
        {
            "opens_at": format_utc(T0 - timedelta(minutes=5)),
            "closes_at": format_utc(T0 + timedelta(seconds=60)),
            "reveal_ends_at": format_utc(T0 + timedelta(minutes=5)),
            "resolves_at": format_utc(T0 + timedelta(minutes=10)),
        }
    )
    second = question(1)
    second["id"] = "rt-allcool-2-20261214"
    second.update(
        {
            "opens_at": format_utc(T0 - timedelta(minutes=5)),
            "closes_at": format_utc(T0 + timedelta(minutes=6)),
            "reveal_ends_at": format_utc(T0 + timedelta(minutes=11)),
            "resolves_at": format_utc(T0 + timedelta(minutes=20)),
        }
    )
    for item in (first, second):
        item["resolution_anchor"]["at"] = item["resolves_at"]
    write_questions(tmp_path, [first, second])
    operator = Keypair.create_from_seed(bytes([62]) * 32)
    chain = FakeChain(hotkeys={})
    lazy = Keypair.create_from_seed(bytes([63]) * 32)
    chain.hotkeys[lazy.ss58_address] = {
        "coldkey": "5ColdkeyAllCooled",
        "stake_rao": 10 * 10**9,
    }
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        def submit(item: dict[str, Any], reveal: bool, reveal_at: datetime) -> None:
            service = validator.services[item["id"]]
            nonce = new_nonce()
            commit = build_commit(
                question=service.question,
                miner_hotkey=lazy.ss58_address,
                probability_bp=7000,
                reason="all-cooled test",
                nonce=nonce,
                submission_id=new_submission_id(),
                created_at=T0 + timedelta(seconds=10),
                keypair=lazy,
            )
            validator.clock.set(T0 + timedelta(seconds=11))
            runtime_http(server.url + "/commit", commit)
            if reveal:
                recorded = build_reveal(
                    commit_record=commit,
                    probability_bp=7000,
                    reason="all-cooled test",
                    nonce=nonce,
                    created_at=reveal_at,
                    miner_hotkey=lazy.ss58_address,
                    keypair=lazy,
                )
                validator.clock.set(reveal_at + timedelta(seconds=1))
                runtime_http(server.url + "/reveal", recorded)

        submit(first, False, T0 + timedelta(minutes=3))
        submit(second, True, T0 + timedelta(minutes=7))
        report = validator.tick(T0 + timedelta(minutes=30))
        assert report["errors"] == [], report["errors"]
        assert report["finalized"] == 2
        assert validator.services[second["id"]].store.records(second["id"], {"score"}) == []
        joined = json.loads(
            (tmp_path / "evidence" / f"{second['id']}.json").read_text(encoding="utf-8")
        )
        assert joined["n_scores"] == 0
        assert joined["scores"] == []
        assert [row["miner_hotkey"] for row in joined["excluded"]] == [lazy.ss58_address]
        assert joined["excluded"][0]["eligibility"]["reason"] == "missed_reveal"
        heartbeat = json.loads((tmp_path / "runtime" / "validator.json").read_text())
        assert heartbeat["evidence_errors"] == []
        verified = verify_all(Store.open(tmp_path), now=format_utc(T0 + timedelta(minutes=30)))
        assert verified["ok"] is True, [
            item["errors"] for item in verified["reports"] if not item["ok"]
        ]
        assert verified["n_failed"] == 0
    finally:
        server.shutdown()


def test_runtime_burn_routes_to_uid0_when_operator_is_not_uid0(tmp_path: Path) -> None:
    from taotell.subnet.protocol import build_reveal

    item = question(0)
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([65]) * 32)
    uid0_key = Keypair.create_from_seed(bytes([66]) * 32)
    miner = Keypair.create_from_seed(bytes([67]) * 32)
    chain = FakeChain(hotkeys={})
    # UID 0 is a different hotkey from the operator.
    chain.hotkeys[uid0_key.ss58_address] = {"coldkey": "5ColdkeyUid0", "stake_rao": 0}
    chain.hotkeys[miner.ss58_address] = {"coldkey": "5ColdkeyMiner", "stake_rao": 10 * 10**9}
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        service = validator.services[item["id"]]
        nonce = new_nonce()
        commit = build_commit(
            question=service.question,
            miner_hotkey=miner.ss58_address,
            probability_bp=5000,
            reason="burn test",
            nonce=nonce,
            submission_id=new_submission_id(),
            created_at=T0 + timedelta(seconds=10),
            keypair=miner,
        )
        validator.clock.set(T0 + timedelta(seconds=11))
        runtime_http(server.url + "/commit", commit)
        reveal = build_reveal(
            commit_record=commit,
            probability_bp=5000,
            reason="burn test",
            nonce=nonce,
            created_at=T0 + timedelta(seconds=70),
            miner_hotkey=miner.ss58_address,
            keypair=miner,
        )
        validator.clock.set(T0 + timedelta(seconds=71))
        runtime_http(server.url + "/reveal", reveal)

        report = validator.tick(T0 + timedelta(minutes=30))
        assert report["errors"] == [], report["errors"]
        assert report["finalized"] == 1
        pushed = report["weights"]
        assert pushed["pushed"] is True
        assert pushed["burn_bp"] == 10000
        assert pushed["burn_target"] == uid0_key.ss58_address
        assert pushed["u16"] == {uid0_key.ss58_address: 65535}
        assert operator.ss58_address not in pushed["u16"]
        stored = json.loads((tmp_path / "runtime" / "weights.json").read_text())
        assert stored["burn_bp"] == 10000
        assert stored["burn_target"] == uid0_key.ss58_address
        # ValidatorService does not assume the operator is UID 0; without an
        # explicit burn target it reports burn_bp rather than routing to operator.
        service_weights = service.weights(now=T0 + timedelta(minutes=30))
        assert service_weights.burn_bp == 10000
        assert service_weights.u16 == {}
    finally:
        server.shutdown()
