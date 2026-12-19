"""Command line entry point for the mechanism workstream.

    PYTHONPATH=src python -m taotell.mechanism.cli <command> ...

Every command prints one JSON object to stdout and exits non-zero on failure.
Operator keys are supplied as sr25519 URIs (``--keypair-uri //Alice``); there
are no unsigned records on any write path.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from taotell.subnet.protocol import new_nonce

from . import records
from .aggregate import consensus as consensus_view
from .canonical import format_utc, now_utc
from .chain import NETWORKS
from .questions_v2 import load_question_files, validate_question
from .resolution import finalize as finalize_resolution
from .resolution import resolve as resolve_question
from .snapshot import collect_and_save
from .store import Store, read_json, unseal
from .submission import commit as commit_submission
from .submission import reveal as reveal_submission
from .submit import ReceiptError, submit_file
from .verify import verify_all, verify_question


def _now(args: argparse.Namespace) -> str:
    return getattr(args, "now", None) or format_utc(now_utc())


def _keypair(uri: str) -> Any:
    from bittensor.keyfiles import Keypair

    return Keypair.create_from_uri(uri)


def _miner_keypair(args: argparse.Namespace) -> Any:
    """The miner signing key: an sr25519 URI, or a wallet/hotkey pair on disk.

    The wallet form keeps the mnemonic out of the shell history and never prints
    it; the CLI only reads the keypair object.
    """
    uri = getattr(args, "keypair_uri", None)
    wallet = getattr(args, "wallet_name", None)
    hotkey = getattr(args, "hotkey", None)
    if uri and (wallet or hotkey):
        raise ValueError("pass either --keypair-uri or --wallet-name/--hotkey, not both")
    if uri:
        return _keypair(uri)
    if wallet and hotkey:
        from bittensor import Wallet

        return Wallet(name=wallet, hotkey=hotkey).hotkey
    raise ValueError("pass --keypair-uri, or --wallet-name and --hotkey")


def _question_document(store: Store, question_id: str) -> dict[str, Any]:
    path = store.question_path(question_id)
    if not path.exists():
        raise ValueError(f"unknown question {question_id}")
    raw = read_json(path)
    return unseal(raw) if "sha256" in raw else raw


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--now", default=argparse.SUPPRESS, help="override UTC clock (RFC3339)")
    parser.add_argument("--data", default=argparse.SUPPRESS, help="data directory, default ./data")


def _print(payload: Any) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))


def _fail(message: str) -> int:
    _print({"ok": False, "error": message})
    return 2


def cmd_question_add(store: Store, args: argparse.Namespace) -> int:
    raw = validate_question(json.loads(Path(args.file).read_text(encoding="utf-8")))
    sha = store.save_question(raw, overwrite=args.force)
    store.journal_append(
        "question_created", raw["id"], {"status": raw["status"], "sha256": sha}, at=_now(args)
    )
    _print({"ok": True, "question": raw, "sha256": sha})
    return 0


def cmd_question_list(store: Store, args: argparse.Namespace) -> int:
    items = []
    for path in sorted((store.root / "questions").glob("*.json")):
        raw = read_json(path)
        document = unseal(raw) if "sha256" in raw else raw
        items.append(
            {
                "id": document.get("id"),
                "schema": document.get("schema", 1),
                "status": document.get("status"),
                "category": document.get("category"),
                "closes_at": document.get("closes_at") or document.get("closes_at") or document.get("resolves_at"),
                "resolves_at": document.get("resolves_at"),
            }
        )
    _print({"ok": True, "questions": items})
    return 0


def cmd_commit(store: Store, args: argparse.Namespace) -> int:
    question = _question_document(store, args.question)
    nonce = args.nonce or new_nonce()
    record = commit_submission(
        store,
        question,
        _miner_keypair(args),
        args.probability_bp if args.probability_bp is not None else args.probability,
        args.reason,
        nonce,
        now=_now(args),
        anchor=args.anchor,
        tx_hash=args.tx_hash,
        submission_id=args.submission_id,
    )
    _print(
        {
            "ok": True,
            "commit": record,
            "submission_id": record["submission_id"],
            "commit_hash": record["commit"],
            "nonce": nonce,
        }
    )
    return 0


def cmd_reveal(store: Store, args: argparse.Namespace) -> int:
    question = _question_document(store, args.question)
    record = reveal_submission(
        store,
        question,
        _miner_keypair(args),
        args.submission_id,
        args.probability_bp if args.probability_bp is not None else args.probability,
        args.reason,
        args.nonce,
        now=_now(args),
    )
    _print({"ok": True, "reveal": record})
    return 0


def cmd_submit(store: Store, args: argparse.Namespace) -> int:
    """Append a browser-signed receipt after verifying it against the store.

    A refused receipt is a failed check (exit 1), not a usage error (exit 2):
    the command ran and the file did not pass. ``code`` is stable for scripts.
    """
    try:
        summary = submit_file(store, args.file, now=getattr(args, "now", None))
    except ReceiptError as error:
        _print({"ok": False, "error": f"{type(error).__name__}: {error}", "code": error.code})
        return 1
    _print({"ok": True, "submitted": summary})
    return 0


def cmd_resolve(store: Store, args: argparse.Namespace) -> int:
    question = _question_document(store, args.question)
    resolution = resolve_question(
        store,
        question,
        args.snapshot,
        _keypair(args.operator_uri),
        now=_now(args),
        supersede=args.supersede,
        dispute_window=__import__("datetime").timedelta(hours=args.dispute_window_hours),
    )
    _print({"ok": True, "resolution": resolution})
    return 0


def cmd_finalize(store: Store, args: argparse.Namespace) -> int:
    resolution = finalize_resolution(store, args.question, _keypair(args.operator_uri), now=_now(args))
    _print({"ok": True, "resolution": resolution})
    return 0


def cmd_score(store: Store, args: argparse.Namespace) -> int:
    stakes = json.loads(Path(args.stakes).read_text(encoding="utf-8")) if args.stakes else {}
    payload = records.score_question(
        store, args.question, _keypair(args.operator_uri), now=_now(args), stakes_rao=stakes
    )
    _print({"ok": True, "scores": payload})
    return 0


def cmd_record(store: Store, args: argparse.Namespace) -> int:
    payload = records.record_question(store, args.question, now=_now(args))
    _print({"ok": True, "record": payload})
    return 0


def cmd_verify(store: Store, args: argparse.Namespace) -> int:
    payload = verify_all(store, now=_now(args)) if args.all else verify_question(store, args.question, now=_now(args))
    _print(payload)
    return 0 if payload["ok"] else 1


def cmd_consensus(store: Store, args: argparse.Namespace) -> int:
    question = _question_document(store, args.question)
    from .eligibility import annotate
    from .submission import revealed_submissions

    rows = [
        {
            "miner_hotkey": item["reveal"]["miner_hotkey"],
            "probability_bp": item["reveal"]["probability_bp"],
            "stake_rao": 0,
        }
        for item in revealed_submissions(store, question)
    ]
    _print(
        {
            "ok": True,
            "consensus": consensus_view(
                args.question, annotate(store, question, rows), stake_cap_tao=args.stake_cap
            ),
        }
    )
    return 0


def cmd_weights(store: Store, args: argparse.Namespace) -> int:
    coldkeys = json.loads(Path(args.coldkeys).read_text(encoding="utf-8")) if args.coldkeys else {}
    payload = records.weights_report(
        store,
        now=_now(args),
        coldkeys=coldkeys,
        burn_hotkey=getattr(args, "burn_hotkey", None),
    )
    _print({"ok": True, **payload})
    return 0


def cmd_snapshot(store: Store, args: argparse.Namespace) -> int:
    date = args.date or now_utc().date().isoformat()
    _payload, sha = collect_and_save(
        store,
        date=date,
        netuids=[int(value) for value in args.netuids.split(",") if value.strip()],
        pairs=[value.strip() for value in args.pairs.split(",") if value.strip()],
        network=args.network,
        endpoint=args.endpoint,
        candle_date=args.candle_date,
        suffix=args.suffix,
    )
    _print({"ok": True, "path": str(store.snapshot_path(date, args.suffix)), "sha256": sha})
    return 0


def cmd_show(store: Store, args: argparse.Namespace) -> int:
    from .resolution import latest_resolution

    question = _question_document(store, args.question)
    resolution = latest_resolution(store, args.question)
    scores = store.load_scores(args.question)
    records_list = store.records.records(args.question)
    _print(
        {
            "ok": True,
            "question": question,
            "records": [
                {"type": record["type"], "id": record["id"]} for record in records_list
            ],
            "resolution": resolution,
            "n_scores": len(scores["scores"]) if scores else 0,
        }
    )
    return 0


def cmd_baseline(store: Store, args: argparse.Namespace) -> int:
    from .baseline import build_baseline, save_baseline

    payload = build_baseline(
        netuids=[int(value) for value in args.netuids.split(",") if value.strip()],
        pairs=[value.strip() for value in args.pairs.split(",") if value.strip()],
        chain_id=args.network,
        endpoint=args.endpoint,
        block_number=args.block,
        candle_date=args.candle_date,
    )
    path, sha = save_baseline(store, payload)
    _print({"ok": True, "path": path, "sha256": sha, "block_number": payload["block_number"]})
    return 0


def cmd_questions_v2(store: Store, args: argparse.Namespace) -> int:
    from .questions_v2 import check_against_baseline, settle

    questions = load_question_files(args.dir)
    result: dict[str, Any] = {
        "ok": True,
        "count": len(questions),
        "questions": [
            {
                "id": question["id"],
                "unit": question["resolution_rule"].get("unit"),
                "op": question["resolution_rule"]["op"],
                "threshold": question["resolution_rule"]["threshold"],
            }
            for question in questions
        ],
    }
    if args.baseline:
        sealed = read_json(args.baseline)
        state = unseal(sealed)
        # A baseline is pinned on one chain. Questions from another series may
        # read another chain (the daily round reads testnet 674), so they are
        # named as skipped instead of being "settled" against a block that
        # never held their netuid.
        baseline_chain = sealed.get("chain_id") or state.get("chain_id")
        checks: dict[str, list[str]] = {}
        settlements: list[dict[str, Any]] = []
        skipped: dict[str, str] = {}
        for question in questions:
            source = question.get("resolution_source") or {}
            question_chain = question.get("chain_id") or source.get("chain_id")
            if baseline_chain and question_chain and question_chain != baseline_chain:
                skipped[question["id"]] = (
                    f"question chain {question_chain} has no baseline at {args.baseline}"
                )
                continue
            checks[question["id"]] = check_against_baseline(question, state)
            settlements.append(settle(question, state))
        result["baseline_checks"] = checks
        result["settlements"] = settlements
        result["baseline_skipped"] = skipped
        result["ok"] = not any(checks.values())
    _print(result)
    return 0 if result["ok"] else 1


def cmd_attacks(store: Store, args: argparse.Namespace) -> int:
    from .attacks import build_results

    results = build_results(Path(args.out))
    _print(results)
    return 0


def cmd_loop(store: Store, args: argparse.Namespace) -> int:
    from .live_loop import run_live_loop

    # Demo/live-smoke artifacts never enter the official registry directory.
    demo_store = store if store.root.name == "demo" else Store.open(store.root / "demo")
    result = run_live_loop(
        demo_store,
        netuid=args.netuid,
        field=args.field,
        op=args.op,
        threshold=args.threshold,
        network=args.network,
        close_after=args.close_after,
        resolve_after=args.resolve_after,
        stake=args.stake,
        hotkeys=args.hotkeys,
        poll_seconds=args.poll_seconds,
    )
    _print(result)
    return 0 if result.get("ok") else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="taotell-mechanism")
    parser.add_argument("--data", default="data", help="data directory, default ./data")
    parser.add_argument("--now", default=None, help="override UTC clock (RFC3339), for tests and replays")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("question-add")
    p.add_argument("--file", required=True)
    p.add_argument("--force", action="store_true")
    _add_common(p)
    p.set_defaults(func=cmd_question_add)

    p = sub.add_parser("question-list")
    _add_common(p)
    p.set_defaults(func=cmd_question_list)

    p = sub.add_parser("commit")
    p.add_argument("--question", required=True)
    p.add_argument("--keypair-uri", default=None, help="sr25519 URI; omit when using --wallet-name/--hotkey")
    p.add_argument("--wallet-name", default=None, help="load the signing key from this bittensor wallet")
    p.add_argument("--hotkey", default=None, help="hotkey name inside --wallet-name")
    p.add_argument("--probability-bp", type=int, default=None)
    p.add_argument("--probability", default=None, help="decimal 0..1 (converted to bp)")
    p.add_argument("--reason", required=True)
    p.add_argument("--nonce", default=None, help="64 hex; generated and printed when omitted")
    p.add_argument("--submission-id", default=None)
    p.add_argument("--anchor", default="validator_log", choices=("validator_log", "chain"))
    p.add_argument("--tx-hash", default=None)
    _add_common(p)
    p.set_defaults(func=cmd_commit)

    p = sub.add_parser("submit")
    p.add_argument("--file", required=True, help="signed receipt JSON written by the miner console")
    p.add_argument(
        "--store",
        default=None,
        help="record store directory to append to (default: --data, ./data)",
    )
    _add_common(p)
    p.set_defaults(func=cmd_submit)

    p = sub.add_parser("reveal")
    p.add_argument("--question", required=True)
    p.add_argument("--keypair-uri", default=None, help="sr25519 URI; omit when using --wallet-name/--hotkey")
    p.add_argument("--wallet-name", default=None, help="load the signing key from this bittensor wallet")
    p.add_argument("--hotkey", default=None, help="hotkey name inside --wallet-name")
    p.add_argument("--submission-id", required=True)
    p.add_argument("--probability-bp", type=int, default=None)
    p.add_argument("--probability", default=None)
    p.add_argument("--reason", required=True)
    p.add_argument("--nonce", required=True)
    _add_common(p)
    p.set_defaults(func=cmd_reveal)

    p = sub.add_parser("resolve")
    p.add_argument("--question", required=True)
    p.add_argument("--snapshot", required=True)
    p.add_argument("--operator-uri", required=True)
    p.add_argument("--supersede", action="store_true")
    p.add_argument("--dispute-window-hours", type=float, default=24.0)
    _add_common(p)
    p.set_defaults(func=cmd_resolve)

    p = sub.add_parser("finalize")
    p.add_argument("--question", required=True)
    p.add_argument("--operator-uri", required=True)
    _add_common(p)
    p.set_defaults(func=cmd_finalize)

    p = sub.add_parser("score")
    p.add_argument("--question", required=True)
    p.add_argument("--operator-uri", required=True)
    p.add_argument("--stakes", default=None, help="JSON file {hotkey: stake_rao}")
    _add_common(p)
    p.set_defaults(func=cmd_score)

    p = sub.add_parser("record")
    p.add_argument("--question", required=True)
    _add_common(p)
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("verify")
    p.add_argument("--question", default=None)
    p.add_argument("--all", action="store_true")
    _add_common(p)
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("consensus")
    p.add_argument("--question", required=True)
    p.add_argument("--stake-cap", type=float, default=None)
    _add_common(p)
    p.set_defaults(func=cmd_consensus)

    p = sub.add_parser("weights")
    p.add_argument("--coldkeys", default=None, help="JSON file {hotkey: coldkey}")
    p.add_argument(
        "--burn-hotkey",
        default=None,
        help="verified UID 0 hotkey to receive unallocated burn_bp",
    )
    _add_common(p)
    p.set_defaults(func=cmd_weights)

    p = sub.add_parser("snapshot")
    p.add_argument("--date", default=None)
    p.add_argument("--network", default="mainnet", choices=sorted(NETWORKS))
    p.add_argument("--endpoint", default=None)
    p.add_argument("--netuids", required=True)
    p.add_argument("--pairs", default="")
    p.add_argument("--candle-date", default=None)
    p.add_argument("--suffix", default="")
    _add_common(p)
    p.set_defaults(func=cmd_snapshot)

    p = sub.add_parser("baseline")
    p.add_argument("--network", default="mainnet", choices=sorted(NETWORKS))
    p.add_argument("--endpoint", default=None)
    p.add_argument("--netuids", required=True)
    p.add_argument("--pairs", default="")
    p.add_argument("--block", type=int, default=None)
    p.add_argument("--candle-date", default=None)
    _add_common(p)
    p.set_defaults(func=cmd_baseline)

    p = sub.add_parser("questions-v2")
    p.add_argument("--dir", default="data/questions")
    p.add_argument("--baseline", default=None)
    _add_common(p)
    p.set_defaults(func=cmd_questions_v2)

    p = sub.add_parser("show")
    p.add_argument("--question", required=True)
    _add_common(p)
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("attacks")
    p.add_argument("--out", default="data/attacks")
    _add_common(p)
    p.set_defaults(func=cmd_attacks)

    p = sub.add_parser("loop")
    p.add_argument("--netuid", type=int, default=64)
    p.add_argument("--field", default="registered_miners")
    p.add_argument("--op", default=">=")
    p.add_argument("--threshold", type=float, required=True)
    p.add_argument("--network", default="mainnet", choices=sorted(NETWORKS))
    p.add_argument("--close-after", type=int, default=90)
    p.add_argument("--resolve-after", type=int, default=130)
    p.add_argument("--stake", type=float, default=0.0)
    p.add_argument("--hotkeys", type=int, default=3)
    p.add_argument("--poll-seconds", type=float, default=2.0)
    _add_common(p)
    p.set_defaults(func=cmd_loop)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    # ``submit`` takes the store from --store so a receipt can be checked into a
    # scratch directory without the default ``./data`` being opened at all.
    root = getattr(args, "store", None) if args.command == "submit" else None
    store = Store.open(root or getattr(args, "data", "data"))
    try:
        if args.command == "verify" and not args.all and not args.question:
            parser.error("verify needs --question or --all")
        if args.command in ("commit", "reveal") and args.probability_bp is None and args.probability is None:
            parser.error("give --probability-bp or --probability")
        return args.func(store, args)
    except Exception as exc:  # noqa: BLE001 - CLI reports every failure as JSON
        return _fail(f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
