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
from typing import Any, Self

import pytest
from bittensor.keyfiles import Keypair

from taotell.subnet import runtime
from taotell.subnet.canonical import format_utc, parse_utc
from taotell.subnet.protocol import (
    ProtocolError,
    build_commit,
    new_nonce,
    new_submission_id,
)

T0 = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)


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


def test_price_question_is_deferred_not_crashing(tmp_path: Path) -> None:
    price_question = question(0)
    price_question["resolution_source"] = {
        "kind": "exchange",
        "exchange": "gateio",
        "pair": "TAO_USDT",
        "interval": "1d",
        "candle_open": format_utc(T0),
        "field": "close",
        "must_be_closed": True,
    }
    price_question["chain_id"] = "test"
    price_question["resolution_anchor"] = {
        "kind": "candle_close",
        "exchange": "gateio",
        "pair": "TAO_USDT",
        "candle_open": format_utc(T0),
        "must_be_closed": True,
    }
    write_questions(tmp_path, [price_question])
    operator = Keypair.create_from_seed(bytes([80]) * 32)
    validator = make_runtime(tmp_path, FakeChain(hotkeys={}), operator)
    report = validator.tick(T0 + timedelta(minutes=30))
    assert report["errors"] == []
    heartbeat = json.loads((tmp_path / "runtime" / "validator.json").read_text())
    assert heartbeat["price_resolution_pending"] == [price_question["id"]]


def test_gateio_source_parses_candles(monkeypatch: pytest.MonkeyPatch) -> None:
    target = format_utc(T0)
    rows = [
        [str(int(parse_utc(target).timestamp())), "1", "3.25", "3.4", "3.1", "3.2"],
        [str(int(parse_utc(target).timestamp()) + 86400), "1", "3.5", "3.6", "3.4", "3.45"],
    ]

    class FakeResponse:
        def __enter__(self) -> Self:
            return self

        def __exit__(self, *_exc: object) -> None:
            return None

        def read(self) -> bytes:
            return json.dumps(rows).encode("utf-8")

    monkeypatch.setattr(runtime, "urlopen", lambda *a, **k: FakeResponse())
    source = runtime.GateioDailyCandle()
    assert source.daily_close("gateio", "TAO_USDT", target) == 325_000_000
    with pytest.raises(NotImplementedError):
        source.daily_close("binance", "TAO_USDT", target)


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
