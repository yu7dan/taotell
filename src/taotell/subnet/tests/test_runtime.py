"""Runtime tests: multi-question intake, 3 miners x 5 questions, idempotency.

Everything is local: the chain is a fake port, the clock is a fixed step, and
the HTTP intake is a real socket on 127.0.0.1.
"""

from __future__ import annotations

import json
import sys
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

T0 = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


class CandleError(RuntimeError):
    """Stands in for taotell.mechanism.gate.PriceUnavailable in offline tests."""


@dataclass
class FakeChain:
    """Chain port with pinned fake state; records weight pushes."""

    hotkeys: dict[str, dict[str, Any]]
    block: int = 900_000
    value: int = 10
    pushes: list[dict[str, Any]] = field(default_factory=list)
    anchors: dict[int, datetime] = field(default_factory=dict)

    async def head(self) -> dict[str, Any]:
        return {
            "chain_id": "test",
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
            "chain_id": "test",
            "block_number": self.block,
            "block_hash": "0x" + "bb" * 32,
            "timestamp": format_utc(anchor_time),
        }

    async def capture(self, netuid: int, block: int) -> dict[str, Any]:
        anchor_time = self.anchors.get(block, T0 + timedelta(minutes=5))
        return {
            "schema": 2,
            "chain_id": "test",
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
            "queries": {"SubnetworkN": [netuid, self.value]},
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
        "chain_id": "test",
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
        "void_conditions": [],
        "status": "open",
    }


def write_questions(data_dir: Path, questions: list[dict[str, Any]]) -> None:
    directory = data_dir / "questions"
    directory.mkdir(parents=True, exist_ok=True)
    for item in questions:
        (directory / f"{item['id']}.json").write_text(json.dumps(item), encoding="utf-8")


def make_miner(index: int, data_dir: Path, url: str, chain: FakeChain) -> runtime.RuntimeMiner:
    keypair = Keypair.create_from_seed(bytes([40 + index]) * 32)
    chain.hotkeys[keypair.ss58_address] = {
        "coldkey": f"5Coldkey{index}",
        "stake_rao": 10 * 10**9,
    }
    return runtime.RuntimeMiner(
        data_dir=data_dir,
        validator_url=url,
        keypair=keypair,
        seed=index,
        poll_seconds=0,
    )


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
        chain=chain,
    )


def test_three_miners_five_questions_end_to_end(tmp_path: Path) -> None:
    questions = [question(index) for index in range(5)]
    write_questions(tmp_path, questions)
    operator = Keypair.create_from_seed(bytes([77]) * 32)
    chain = FakeChain(hotkeys={})
    validator = make_runtime(tmp_path, chain, operator)
    server = runtime.RuntimeHTTPServer(validator, port=0).start()
    try:
        miners = [make_miner(index, tmp_path, server.url, chain) for index in range(3)]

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
        first = questions[0]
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
        miners = [make_miner(index, tmp_path, server.url, chain) for index in range(3)]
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
    resolves_at: datetime = T0 + timedelta(hours=1),
    candle_open: str = "2026-12-13T00:00:00Z",
) -> dict[str, Any]:
    """A mechanism-valid price question (suffix must match resolves_at's date)."""
    resolves = resolves_at
    question_id = f"taousdt-close-{threshold_e8}-{resolves.strftime('%Y%m%d')}"
    return {
        "id": question_id,
        "schema": 2,
        "title": "Will TAO/USDT close at or above 3.00 on the 2026-12-13 candle?",
        "category": "price",
        "status": "open",
        "opens_at": format_utc(T0 - timedelta(hours=6)),
        "closes_at": format_utc(T0 - timedelta(hours=2)),
        "reveal_ends_at": format_utc(T0 - timedelta(hours=1)),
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
            "exchange": "gateio",
            "pair": "TAO_USDT",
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
        "candle_open": "2026-12-13T00:00:00Z",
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
        chain=chain,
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
        created_at=T0 - timedelta(hours=3),
        keypair=miner_key,
    )
    service.submit_commit(commit)
    service.submit_reveal(
        build_reveal(
            commit_record=commit,
            probability_bp=7400,
            reason="price baseline",
            nonce=nonce,
            created_at=T0 - timedelta(hours=1, minutes=30),
            miner_hotkey=miner_key.ss58_address,
            keypair=miner_key,
        )
    )

    report = validator.tick(T0 + timedelta(hours=2))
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
        raise CandleError("TAO_USDT candle for 2026-12-13 is still open")

    validator = make_price_runtime(
        tmp_path, FakeChain(hotkeys={}), operator, open_candle
    )
    report = validator.tick(T0 + timedelta(hours=2))
    assert report["errors"] == []
    assert report["finalized"] == 0
    heartbeat = json.loads((tmp_path / "runtime" / "validator.json").read_text())
    assert heartbeat["price_waiting"] == [
        {"question_id": item["id"], "reason": "candle_not_closed"}
    ]
    assert validator.tick(T0 + timedelta(hours=2, minutes=1))["finalized"] == 0


def test_price_missing_candle_voids_when_a_void_condition_exists(tmp_path: Path) -> None:
    item = price_question()
    write_questions(tmp_path, [item])
    operator = Keypair.create_from_seed(bytes([83]) * 32)

    def missing_candle(source: dict[str, Any]) -> dict[str, Any]:
        raise CandleError("TAO_USDT has no daily candle for 2026-12-13")

    validator = make_price_runtime(tmp_path, FakeChain(hotkeys={}), operator, missing_candle)
    report = validator.tick(T0 + timedelta(hours=2))
    assert report["errors"] == []
    assert report["finalized"] == 1
    resolution = validator.services[item["id"]].finalized_resolution()
    assert resolution["void"] is True
    assert resolution["outcome"] is None
    assert resolution["void_reason"] == "exchange_candle_missing"
    assert validator.services[item["id"]].store.records(item["id"], {"score"}) == []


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
