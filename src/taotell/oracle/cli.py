"""``taotell oracle``: run, inspect and re-check the chain-native oracle.

    taotell oracle init       write the season config (schedule, networks, parameters)
    taotell oracle validator  run the validator loop
    taotell oracle miner      run a miner (reference or adversarial strategy)
    taotell oracle status     where every round stands, and the latest weights
    taotell oracle recompute  rebuild every output from the stored inputs and compare
    taotell oracle compare    check a second validator's bundle file by file
    taotell oracle health     is every event the schedule says is due on disk?
    taotell oracle export     write the public read model and a copy of the bundle
    taotell oracle history    extend the recorded mainnet dataset the backtest replays
    taotell oracle backtest   replay recorded mainnet history through the live code
    taotell oracle experiment measure stickiness and payout concentration
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path

from taotell.oracle import engine
from taotell.oracle.contribution import DEFAULT_PARAMS
from taotell.oracle.factory import DEFAULT_FACTORY
from taotell.oracle.rounds import Schedule, iso, parse_iso
from taotell.oracle.store import Bundle, Config, canonical, config_document


def _bundle(args: argparse.Namespace) -> Bundle:
    return Bundle(Path(args.data) / "oracle")


def _wallet(args: argparse.Namespace):
    import bittensor as bt

    return bt.Wallet(name=args.wallet_name, hotkey=args.hotkey)


def cmd_init(args: argparse.Namespace) -> int:
    bundle = _bundle(args)
    if bundle.exists("config.json") and not args.force:
        print(f"config already exists at {bundle.root}; pass --force to replace it")
        return 1
    genesis = parse_iso(args.genesis)
    period = args.period_hours * 3600
    if genesis % 3600:
        print("genesis must be on a whole hour")
        return 1
    schedule = Schedule(genesis=genesis, period=period, commit_window=args.commit_minutes * 60)
    document = config_document(
        netuid=args.netuid,
        scoring_network=args.scoring_network,
        data_network=args.data_network,
        schedule=schedule,
        factory=DEFAULT_FACTORY,
        scoring=DEFAULT_PARAMS,
    )
    bundle.write("config.json", document)
    print(f"season config written to {bundle.root / 'config.json'}")
    print(f"round 0 opens {iso(schedule.opens_at(0))}, closes {iso(schedule.closes_at(0))}")
    return 0


def cmd_validator(args: argparse.Namespace) -> int:
    from taotell.oracle.validator import OracleValidator, run_forever

    bundle = _bundle(args)
    config = Config.load(bundle)
    wallet = None if args.no_weights else _wallet(args)
    validator = OracleValidator(bundle=bundle, config=config, wallet=wallet)
    if args.prefetch:
        fetched = asyncio.run(validator.prefetch())
        print(f"history sections ready: {fetched}")
        return 0
    asyncio.run(run_forever(validator, interval=args.interval, once=args.once))
    return 0


def cmd_miner(args: argparse.Namespace) -> int:
    from taotell.oracle.miner import OracleMiner, run_forever

    bundle = _bundle(args)
    sync = None
    if args.bundle_url:
        from functools import partial

        from taotell.oracle.miner import sync_bundle

        sync = partial(sync_bundle, args.bundle_url, Path(args.data))
        print(f"bundle synced from {args.bundle_url}: {sync()} files written", flush=True)
    config = Config.load(bundle)
    miner = OracleMiner(bundle=bundle, config=config, wallet=_wallet(args), mode=args.mode)
    asyncio.run(run_forever(miner, interval=args.interval, once=args.once, sync=sync))
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    bundle = _bundle(args)
    config = Config.load(bundle)
    schedule = config.schedule
    now = int(time.time())
    rows = []
    for index in bundle.round_indices():
        round_doc = bundle.read(bundle.round_path(index, "round")) or {}
        sealed = bundle.read(bundle.round_path(index, "sealed"))
        sheets = bundle.read(bundle.round_path(index, "sheets"))
        resolved = [
            f"{h // 3600}h" for h in schedule.horizons if bundle.exists(bundle.resolution_path(index, h))
        ]
        rows.append(
            {
                "round": index,
                "opens_at": iso(schedule.opens_at(index)),
                "phase": schedule.phase(index, now),
                "questions": len(round_doc.get("questions", [])),
                "sealed": None if sealed is None else len(sealed["sealed"]),
                "admitted": None if sheets is None else len(sheets["sheets"]),
                "rejected": None if sheets is None else len(sheets["rejected"]),
                "resolved": resolved,
            }
        )
    epoch = bundle.latest_epoch()
    summary = {
        "bundle": str(bundle.root),
        "netuid": config.netuid,
        "now": iso(now),
        "open_round": schedule.round_open_at(now),
        "rounds": rows[-args.last :],
        "epoch": None
        if epoch is None
        else {
            "batch": iso(epoch["batch_time"]),
            "questions": epoch["questions"],
            "batches": epoch["batches"],
            "skill_bp": epoch["skill_bp"],
            "burn_bp": epoch["burn_bp"],
            "weights_bp": epoch["weights_bp"],
            "miners": {h: r["reason"] for h, r in epoch["miners"].items()},
            "inputs_digest": epoch["inputs_digest"],
        },
        "weights": bundle.read("validator/weights.json"),
    }
    print(json.dumps(summary, indent=1, sort_keys=True))
    return 0


def recompute(bundle: Bundle, config: Config) -> dict:
    """Rebuild every derived file from the stored inputs and compare bytes.

    Inputs are the sections, the sealed commitments and the drand signatures;
    everything else — questions, opened sheets, outcomes, scores, weights —
    must follow from them. Offline: no chain and no drand request.
    """
    schedule = config.schedule
    checked: dict[str, int] = {"round": 0, "sheets": 0, "resolution": 0, "epoch": 0}
    # A replay bundle (`taotell oracle backtest --bundle`) holds sheets written
    # by local strategies: nothing was sealed, so there is no ciphertext to open
    # again. Its sheets are inputs; everything after them is still rebuilt.
    recorded_sheets = 0
    mismatches: list[str] = []
    scratch = Bundle(bundle.root)  # same files; documents are rebuilt in memory

    def compare(path: str, rebuilt: dict, kind: str) -> None:
        stored = bundle.read(path)
        checked[kind] += 1
        if stored is None or canonical(stored) != canonical(rebuilt):
            mismatches.append(path)

    for index in bundle.round_indices():
        round_path = bundle.round_path(index, "round")
        round_doc = bundle.read(round_path)
        if round_doc is None:
            continue
        section = bundle.read(bundle.section_path(schedule.opens_at(index)))
        if section is None:
            mismatches.append(f"{round_path} (open section missing)")
            continue
        compare(round_path, engine.build_round_document(scratch, config, index, section), "round")
        sealed_doc = bundle.read(bundle.round_path(index, "sealed"))
        sheets_doc = bundle.read(bundle.round_path(index, "sheets"))
        if sealed_doc is not None and sheets_doc is not None and sealed_doc["close_anchor"].get("chain") == "replay":
            recorded_sheets += 1
        elif sealed_doc is not None and sheets_doc is not None:
            compare(
                bundle.round_path(index, "sheets"),
                engine.sheets_document(round_doc, sealed_doc, sheets_doc["drand_signature"]),
                "sheets",
            )
        for horizon in schedule.horizons:
            path = bundle.resolution_path(index, horizon)
            if not bundle.exists(path):
                continue
            moment = schedule.resolves_at(index, horizon)
            resolve_section = bundle.read(bundle.section_path(moment))
            if resolve_section is None:
                mismatches.append(f"{path} (resolve section missing)")
                continue
            compare(
                path,
                engine.resolution_document(
                    round_doc, horizon, schedule.batch_id(index, horizon), resolve_section
                ),
                "resolution",
            )
    for moment in bundle.epoch_times():
        compare(bundle.epoch_path(moment), engine.epoch_document(bundle, config, moment), "epoch")
    latest = bundle.latest_epoch()
    return {
        "ok": not mismatches,
        "checked": checked,
        "sheets_taken_as_recorded": recorded_sheets,
        "mismatches": mismatches,
        "latest_epoch": None
        if latest is None
        else {
            "batch": iso(latest["batch_time"]),
            "inputs_digest": latest["inputs_digest"],
            "weights_u16": engine.weights_u16(latest),
        },
    }


def cmd_recompute(args: argparse.Namespace) -> int:
    bundle = _bundle(args)
    report = recompute(bundle, Config.load(bundle))
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0 if report["ok"] else 1


def cmd_health(args: argparse.Namespace) -> int:
    from taotell.oracle.health import check

    bundle = _bundle(args)
    report = check(bundle, Config.load(bundle), now=parse_iso(args.now) if args.now else None)
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0 if report["ok"] else 1


def cmd_compare(args: argparse.Namespace) -> int:
    from taotell.oracle.compare import compare_bundles

    report = compare_bundles(_bundle(args), Bundle(Path(args.other) / "oracle"))
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0 if report["ok"] else 1


def cmd_export(args: argparse.Namespace) -> int:
    from taotell.oracle import export

    bundle = _bundle(args)
    roles: dict = {}
    if args.roles and Path(args.roles).exists():
        roles = json.loads(Path(args.roles).read_text())
    now = parse_iso(args.now) if args.now else None
    report = export.write(
        bundle,
        Config.load(bundle),
        Path(args.out),
        roles,
        now=now,
        copy_bundle=not args.no_bundle,
        sections=not args.no_sections,
    )
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    from taotell.oracle import history

    path = Path(args.dataset)
    recorded = history.load(path)
    sections = recorded["sections"]

    def progress(section: dict) -> None:
        stamp = time.strftime("%Y-%m-%d %H:%M", time.gmtime(int(section["timestamp_ms"]) / 1000))
        print(f"section at block {section['block']} ({stamp} UTC): {len(section['subnets'])} subnets", flush=True)

    merged = asyncio.run(history.extend(sections, args.sections, forward=args.forward, progress=progress))
    document = history.document_for(merged)
    history.save(path, document)
    print(json.dumps({"dataset": str(path), **history.summary(document)}, indent=1, sort_keys=True))
    return 0


def cmd_backtest(args: argparse.Namespace) -> int:
    from taotell.oracle import backtest

    return backtest.main(args.rest)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="taotell oracle", description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    def common(leaf: argparse.ArgumentParser) -> None:
        leaf.add_argument("--data", default="data", help="data directory (the bundle is <data>/oracle)")

    def keys(leaf: argparse.ArgumentParser) -> None:
        leaf.add_argument("--wallet-name", default="taotell")
        leaf.add_argument("--hotkey", default="validator")

    init = sub.add_parser("init", help="write the season config")
    common(init)
    init.add_argument("--netuid", type=int, default=674)
    init.add_argument("--scoring-network", default="test")
    init.add_argument("--data-network", default="finney")
    init.add_argument("--genesis", required=True, help="open time of round 0, e.g. 2026-12-20T06:00:00Z")
    init.add_argument("--period-hours", type=int, default=6)
    init.add_argument("--commit-minutes", type=int, default=60)
    init.add_argument("--force", action="store_true")
    init.set_defaults(func=cmd_init)

    validator = sub.add_parser("validator", help="run the validator loop")
    common(validator)
    keys(validator)
    validator.add_argument("--no-weights", action="store_true", help="compute and store, never set weights")
    validator.add_argument("--interval", type=float, default=20.0)
    validator.add_argument("--once", action="store_true")
    validator.add_argument("--prefetch", action="store_true", help="fetch the volatility history before round 0 and exit")
    validator.set_defaults(func=cmd_validator)

    miner = sub.add_parser("miner", help="run a miner")
    common(miner)
    keys(miner)
    miner.add_argument(
        "--mode",
        default="trend",
        help="trend | ema | flow | momentum | generalist | coin | reference | noise | clone:<s> | jitter:<s> | replay:<hotkey> | late:<s> | plugin:<strategy.py>",
    )
    miner.add_argument("--interval", type=float, default=30.0)
    miner.add_argument("--once", action="store_true")
    miner.add_argument(
        "--bundle-url",
        default=None,
        help="address of a validator's published bundle.tar.gz; kept in sync under --data so a miner "
        "on another machine sees each round's questions (the operator's own fleet shares the data directory)",
    )
    miner.set_defaults(func=cmd_miner)

    status = sub.add_parser("status", help="rounds, latest epoch and weights")
    common(status)
    status.add_argument("--last", type=int, default=8)
    status.set_defaults(func=cmd_status)

    again = sub.add_parser("recompute", help="rebuild every output from stored inputs and compare")
    common(again)
    again.set_defaults(func=cmd_recompute)

    healthy = sub.add_parser("health", help="is every event the schedule says is due on disk?")
    common(healthy)
    healthy.add_argument("--now", default=None, help="check as of this RFC3339 time (default: now)")
    healthy.set_defaults(func=cmd_health)

    against = sub.add_parser("compare", help="check a second validator's bundle file by file")
    common(against)
    against.add_argument("--other", required=True, help="data directory of the other validator (bundle at <other>/oracle)")
    against.set_defaults(func=cmd_compare)

    out = sub.add_parser("export", help="write the public read model and a copy of the bundle")
    common(out)
    out.add_argument("--out", required=True)
    out.add_argument("--roles", default=None, help="JSON {hotkey: role} or {hotkey: {label, role}} for the operator's own fleet")
    out.add_argument("--now", default=None, help="fixed RFC3339 time (replays)")
    out.add_argument("--no-bundle", action="store_true", help="do not copy the bundle next to the read model")
    out.add_argument("--no-sections", action="store_true", help="copy the bundle without its sections (enough to recompute epochs)")
    out.set_defaults(func=cmd_export)

    more = sub.add_parser("history", help="extend the recorded mainnet dataset the backtest replays")
    more.add_argument("--dataset", default="data/oracle/backtest/finney-sections.json.gz")
    more.add_argument("--sections", type=int, required=True, help="how many 6-hour sections to fetch")
    more.add_argument("--forward", action="store_true", help="fetch newer sections instead of older ones")
    more.set_defaults(func=cmd_history)

    back = sub.add_parser("backtest", help="replay recorded mainnet history", add_help=False)
    back.set_defaults(func=cmd_backtest)
    return parser


def main(argv: list[str] | None = None) -> int:
    raw = list(argv or [])
    if raw[:1] == ["backtest"]:
        from taotell.oracle import backtest

        return backtest.main(raw[1:])
    if raw[:1] == ["experiment"]:
        from taotell.oracle import experiments

        return experiments.main(raw[1:])
    parser = build_parser()
    args = parser.parse_args(raw)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    return int(args.func(args) or 0)
