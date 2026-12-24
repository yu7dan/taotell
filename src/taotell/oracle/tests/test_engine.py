"""Engine end to end, offline: sections in, weights out, and recompute agrees."""

from __future__ import annotations

import pytest

from taotell.oracle import chainio, engine, factory, sheet
from taotell.oracle.cli import recompute
from taotell.oracle.contribution import Params
from taotell.oracle.rounds import Schedule, parse_iso
from taotell.oracle.store import Bundle, Config, canonical, config_document

GENESIS = parse_iso("2026-12-22T00:00:00Z")
PERIOD = 6 * 3600
MINERS = {
    "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY": "good",
    "5FHneW46xGXgs5mUiveU4sbTyGBzmstUspZC92UhjJM694ty": "coin",
    "5FLSigC9HGRKVhB9FiEo4Y3koPsNmBmLJbpXg2mp1hXcS59Y": "clone",
}
VALIDATOR = "5DAAnrj7VHTznn2AWBemMuyBwZWs6FNFjdyVXUeYum3PTXFy"


def price(netuid: int, step: int) -> int:
    """A deterministic price path with a trend a forecaster can learn."""
    wave = (0, 3, 5, 3, 0, -3, -5, -3)[(step + netuid) % 8]
    return 40_000 + netuid * 1000 + wave * 120 + step * (7 if netuid % 2 else -5)


def section_at(moment: int) -> dict:
    step = (moment - GENESIS) // 3600 + 28 * 6
    subnets = {}
    for netuid in (1, 2, 3, 4):
        ppm = price(netuid, step // 6)
        tao = 10**15 + netuid * 10**13 + step * 10**10 * (1 if netuid % 2 else -1)
        subnets[str(netuid)] = {
            "tao": tao,
            "alpha": tao * 1_000_000 // ppm,
            "moving_price_bits": ((ppm - 200 + (step % 5) * 40) << 32) // 1_000_000,
            "tao_in_emission": 2_000_000 + netuid * 100_000 + ((step // 6) % 4) * 30_000,
            "registered_at": 100,
        }
    return {
        "chain": "finney",
        "block": 5_000_000 + (moment - GENESIS) // 12,
        "hash": f"0x{moment:064x}",
        "timestamp_ms": moment * 1000,
        "subnets": subnets,
    }


@pytest.fixture
def season(tmp_path, monkeypatch):
    bundle = Bundle(tmp_path / "oracle")
    schedule = Schedule(genesis=GENESIS)
    scoring = Params(min_batches=4, min_answered=20, full_payout_skill_bp=500)
    bundle.write(
        "config.json",
        config_document(
            netuid=674,
            scoring_network="test",
            data_network="finney",
            schedule=schedule,
            factory=factory.DEFAULT_FACTORY,
            scoring=scoring,
        ),
    )
    config = Config.load(bundle)
    # "encryption" in this test is the identity: the ciphertext is the sheet.
    monkeypatch.setattr(chainio, "open_sealed", lambda ciphertext, _round, _sig: ciphertext)
    registry = {VALIDATOR: {"uid": 0, "registered_at": 1000}}
    for uid, hotkey in enumerate(MINERS, start=1):
        registry[hotkey] = {"uid": uid, "registered_at": 2000 + uid}

    rounds = 8
    for offset in range(config.factory.lookback_rounds, 0, -1):
        moment = GENESIS - offset * PERIOD
        bundle.write(bundle.section_path(moment), section_at(moment))
    events = []
    for index in range(rounds):
        events.append((schedule.opens_at(index), 0, "open", index, 0))
        events.append((schedule.closes_at(index), 1, "reveal", index, 0))
        for horizon in schedule.horizons:
            events.append((schedule.resolves_at(index, horizon), 3, "resolve", index, horizon))
    last_epoch = None
    for moment, _p, kind, index, horizon in sorted(events):
        if moment > schedule.opens_at(rounds - 1) + 2 * 3600:
            break
        if kind == "open":
            section = section_at(moment)
            bundle.write(bundle.section_path(moment), section)
            bundle.write(
                bundle.round_path(index, "round"),
                engine.build_round_document(bundle, config, index, section),
            )
        elif kind == "reveal":
            round_doc = bundle.read(bundle.round_path(index, "round"))
            questions = [factory.Question.from_json(q) for q in round_doc["questions"]]
            future = {
                h: section_at(schedule.resolves_at(index, h)) for h in schedule.horizons
            }
            sealed = {}
            for hotkey, kind_of in MINERS.items():
                values = []
                for question in questions:
                    truth = factory.resolve(question, future[question.horizon])
                    if kind_of == "coin":
                        values.append(100)
                    else:  # a forecaster who is right 80% of the way
                        target = 8500 if truth == 1 else 1500
                        values.append(sheet.value_from_bp(target))
                payload = sheet.encode(index, chainio.public_key_of(hotkey), values)
                sealed[hotkey] = chainio.Sealed(hotkey, 7000 + index, schedule.reveal_round(index), payload)
            anchor = {"chain": "test", "block": 9000 + index * 1800, "hash": f"0x{index:064x}", "timestamp_ms": schedule.closes_at(index) * 1000}
            bundle.write(
                bundle.round_path(index, "sealed"),
                engine.sealed_document(index, anchor, registry, sealed, schedule.reveal_round(index)),
            )
            bundle.write(
                bundle.round_path(index, "sheets"),
                engine.sheets_document(round_doc, bundle.read(bundle.round_path(index, "sealed")), "00"),
            )
        else:
            round_doc = bundle.read(bundle.round_path(index, "round"))
            section = section_at(moment)
            bundle.write(bundle.section_path(moment), section)
            bundle.write(
                bundle.resolution_path(index, horizon),
                engine.resolution_document(round_doc, horizon, schedule.batch_id(index, horizon), section),
            )
            last_epoch = engine.epoch_document(bundle, config, moment)
            bundle.write(bundle.epoch_path(moment), last_epoch)
    return bundle, config, last_epoch


def test_rounds_have_questions_and_references(season):
    bundle, config, _ = season
    first = bundle.read(bundle.round_path(0, "round"))
    later = bundle.read(bundle.round_path(7, "round"))
    assert len(first["questions"]) > 0
    assert first["base_rates"] == {}
    assert later["base_rates"]  # rounds resolved before it opened feed its reference
    assert len(first["history_blocks"]) == config.factory.lookback_rounds + 1


def test_epoch_pays_skill_once_and_burns_the_rest(season):
    _, _, epoch = season
    good, coin, clone = MINERS
    assert epoch["batches"] >= 4
    assert epoch["miners"][good]["reason"] == "eligible"
    assert epoch["miners"][coin]["eligible"] is False
    assert epoch["miners"][clone]["reason"] == f"duplicate of {good}"  # same sheet, junior
    assert set(epoch["weights_bp"]) == {good}
    assert epoch["weights_bp"][good] + epoch["burn_bp"] == 10000
    assert epoch["burn_hotkey"] == VALIDATOR
    u16 = engine.weights_u16(epoch)
    assert u16[good] > 0 and (epoch["burn_bp"] == 0 or VALIDATOR in u16)


def test_oracle_forecast_moves_toward_the_paid_miner(season):
    bundle, _, epoch = season
    round_doc = bundle.read(bundle.round_path(7, "round"))
    sheets_doc = bundle.read(bundle.round_path(7, "sheets"))
    forecasts = engine.oracle_forecasts(round_doc, sheets_doc, epoch)
    moved = [
        q for q in round_doc["questions"] if forecasts[q["id"]] != q["reference_bp"]
    ]
    assert len(forecasts) == len(round_doc["questions"]) and moved
    assert engine.oracle_forecasts(round_doc, None, epoch) == {
        q["id"]: min(9900, max(100, q["reference_bp"])) for q in round_doc["questions"]
    }


def test_recompute_reproduces_every_output_and_catches_tampering(season):
    bundle, config, _ = season
    report = recompute(bundle, config)
    assert report["ok"], report["mismatches"]
    assert report["checked"]["round"] == 8 and report["checked"]["epoch"] > 0

    path = bundle.epoch_path(bundle.epoch_times()[-1])
    forged = bundle.read(path)
    good = next(iter(MINERS))
    forged["weights_bp"][good] -= 1
    bundle.write(path, forged)
    assert recompute(bundle, config)["mismatches"] == [path]


def test_bundle_bytes_are_canonical(season):
    bundle, _, _ = season
    path = bundle.root / bundle.round_path(0, "round")
    assert path.read_bytes() == canonical(bundle.read(bundle.round_path(0, "round")))


def test_export_builds_the_read_model_and_copies_the_bundle(season, tmp_path):
    from taotell.oracle import export

    bundle, config, epoch = season
    good, coin, clone = MINERS
    now = config.schedule.opens_at(7) + 2 * 3600
    document = export.build(bundle, config, now=now, roles={good: "reference miner"})
    summary = document["summary"]
    assert summary["status"]["rounds"] == 8 and summary["status"]["resolved"] > 0
    assert summary["epoch"]["weights_bp"] == epoch["weights_bp"]
    by_hotkey = {row["hotkey"]: row for row in summary["miners"]}
    assert by_hotkey[good]["role"] == "reference miner"
    assert by_hotkey[good]["skill"] > 0 > by_hotkey[coin]["skill"]
    assert by_hotkey[clone]["gate"] == f"duplicate of {good}"
    assert by_hotkey[VALIDATOR]["uid"] == 0 and by_hotkey[VALIDATOR]["sealed"] == 0
    families = {row["family"]: row for row in summary["families"]}
    assert families and any(
        row["oracle_brier"] is not None and row["oracle_brier"] < row["reference_brier"]
        for row in families.values()
    )
    assert all(row["scored_questions"] < row["questions"] for row in families.values())
    assert sum(bucket["n"] for bucket in summary["calibration"]) == summary["status"]["resolved"]
    view = document["rounds"][0]
    assert view["oracle_active"] is False
    rung = view["ladders"][0]["rungs"][0]
    assert rung["title"].startswith("Will ") and rung["resolved"] is True
    # prospective: round 0 was revealed before any epoch existed, so it shows the reference
    assert all(r["oracle_bp"] == min(9900, max(100, r["reference_bp"])) for ladder in view["ladders"] for r in ladder["rungs"])
    late = document["rounds"][7]
    assert late["oracle_active"] is True
    assert any(r["oracle_bp"] != r["reference_bp"] for ladder in late["ladders"] for r in ladder["rungs"])

    report = export.write(bundle, config, tmp_path / "public")
    assert (tmp_path / "public" / "summary.json").exists()
    assert (tmp_path / "public" / "bundle" / "config.json").read_bytes() == (bundle.root / "config.json").read_bytes()
    assert report["rounds"] == 8
    import json as jsonlib

    lines = (tmp_path / "public" / "history.jsonl").read_text().splitlines()
    assert len(lines) == summary["status"]["resolved"] == report["history_rows"]
    first = jsonlib.loads(lines[0])
    assert first["outcome"] in (0, 1) and first["reference_bp"] >= 0 and first["resolves_at"].endswith("Z")
    assert {"id", "round", "netuid", "metric", "horizon", "rung", "threshold", "reference_bp", "oracle_bp"} <= set(first)


def test_export_excludes_warmup_rounds_from_oracle_brier(season):
    """Rounds revealed while all miner coefficients are zero do not dilute oracle_brier."""
    from taotell.oracle import export

    bundle, config, _ = season
    # Remove epochs at or after the first active coefficient so every resolved round is warm-up.
    for moment in bundle.epoch_times():
        doc = bundle.read(bundle.epoch_path(moment))
        if doc and any(int(r.get("coefficient") or 0) > 0 for r in doc["miners"].values()):
            (bundle.root / bundle.epoch_path(moment)).unlink()
    now = config.schedule.opens_at(7) + 2 * 3600
    document = export.build(bundle, config, now=now)
    summary = document["summary"]
    assert summary["status"]["resolved"] > 0
    assert all(row["scored_questions"] == 0 for row in summary["families"])
    assert all(row["oracle_brier"] is None and row["reference_brier"] is None for row in summary["families"])
    assert all(row["scored_resolved"] == 0 and row["oracle_brier"] is None for row in document["subnets"])


def test_before_the_first_epoch_the_whole_vector_burns() -> None:
    assert engine.chain_vector(None, "5Burn") == {"5Burn": 65535}
    assert engine.chain_vector(None, None) == {}
    epoch = {"weights_bp": {"a": 6000, "b": 2000}, "burn_hotkey": "5Burn", "burn_bp": 2000}
    vector = engine.chain_vector(epoch, "5Other")
    assert vector == engine.weights_u16(epoch)
    assert set(vector) == {"a", "b", "5Burn"} and max(vector.values()) == vector["a"]
