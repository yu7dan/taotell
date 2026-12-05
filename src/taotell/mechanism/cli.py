"""Command line entry point for the mechanism workstream.

    PYTHONPATH=src python -m taotell.mechanism.cli <command> ...

Every command prints one JSON object to stdout and exits non-zero on failure,
so tests and scripts can parse the output without scraping prose.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from . import records
from .aggregate import consensus as consensus_view
from .canonical import format_utc, now_utc
from .chain import NETWORKS, capture_chain_fields
from .question import create
from .records import artifact_sha, load_question
from .resolution import resolve as resolve_question
from .scoring import DEFAULT_STAKE_CAP_TAO
from .snapshot import collect_and_save
from .store import Store
from .submission import commit as commit_submission
from .submission import finalize as finalize_reveals
from .submission import reveal as reveal_submission
from .verify import verify_all, verify_question


def _now(args: argparse.Namespace) -> str:
    return getattr(args, "now", None) or format_utc(now_utc())


def _add_common(parser: argparse.ArgumentParser) -> None:
    """Let --now/--data follow the subcommand as well as precede it."""
    parser.add_argument("--now", default=argparse.SUPPRESS, help="override UTC clock (RFC3339)")
    parser.add_argument("--data", default=argparse.SUPPRESS, help="data directory, default ./data")


def _print(payload: Any) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))


def _fail(message: str) -> int:
    _print({"ok": False, "error": message})
    return 2


def _current_block(network: str) -> int:
    fields = capture_chain_fields([], network=network)
    return int(fields["block"])


def cmd_question_add(store: Store, args: argparse.Namespace) -> int:
    raw = json.loads(Path(args.file).read_text(encoding="utf-8"))
    question = create(store, raw, now=_now(args))
    store.journal_append("question_created", question.id, {"status": question.status}, at=_now(args))
    _print({"ok": True, "question": question.to_dict(), "sha256": artifact_sha(store.question_path(question.id))})
    return 0


def cmd_question_list(store: Store, args: argparse.Namespace) -> int:
    items = []
    for raw in store.list_questions():
        items.append(
            {
                "id": raw["id"],
                "status": raw["status"],
                "category": raw["category"],
                "closes_at": raw["closes_at"],
                "resolves_at": raw["resolves_at"],
                "sha256": artifact_sha(store.question_path(raw["id"])),
            }
        )
    _print({"ok": True, "questions": items})
    return 0


def cmd_commit(store: Store, args: argparse.Namespace) -> int:
    question = load_question(store, args.question)
    now = _now(args)
    block = args.block if args.block is not None else _current_block(args.network)
    submission = commit_submission(
        store,
        question,
        args.hotkey,
        args.probability,
        args.reason,
        args.nonce,
        now=now,
        commit_block=block,
        stake=args.stake,
        replace=args.replace,
    )
    _print({"ok": True, "submission": submission})
    return 0


def cmd_reveal(store: Store, args: argparse.Namespace) -> int:
    question = load_question(store, args.question)
    submission = reveal_submission(
        store, question, args.hotkey, args.probability, args.reason, args.nonce, now=_now(args)
    )
    _print({"ok": True, "submission": submission})
    return 0


def cmd_finalize(store: Store, args: argparse.Namespace) -> int:
    question = load_question(store, args.question)
    changed = finalize_reveals(store, question, now=_now(args))
    _print({"ok": True, "invalidated": [s["miner_hotkey"] for s in changed]})
    return 0


def cmd_resolve(store: Store, args: argparse.Namespace) -> int:
    question = load_question(store, args.question)
    resolution = resolve_question(
        store, question, args.snapshot, now=_now(args), supersede=args.supersede
    )
    _print({"ok": True, "resolution": resolution})
    return 0


def cmd_score(store: Store, args: argparse.Namespace) -> int:
    payload = records.score_question(
        store, args.question, now=_now(args), stake_cap_tao=args.stake_cap, force=args.force
    )
    _print({"ok": True, "scores": payload})
    return 0


def cmd_record(store: Store, args: argparse.Namespace) -> int:
    payload = records.record_question(store, args.question, now=_now(args), force=args.force)
    _print({"ok": True, "record": payload})
    return 0


def cmd_verify(store: Store, args: argparse.Namespace) -> int:
    payload = verify_all(store, now=_now(args)) if args.all else verify_question(store, args.question, now=_now(args))
    _print(payload)
    return 0 if payload["ok"] else 1


def cmd_consensus(store: Store, args: argparse.Namespace) -> int:
    submissions = store.list_submissions(args.question)
    payload = consensus_view(args.question, submissions, stake_cap_tao=args.stake_cap)
    _print({"ok": True, "consensus": payload})
    return 0


def cmd_weights(store: Store, args: argparse.Namespace) -> int:
    payload = records.weights_report(
        store,
        now=_now(args),
        halflife_days=args.halflife_days,
        min_questions=args.min_questions,
        stake_cap_tao=args.stake_cap,
        stake_exponent=args.stake_exponent,
        apply_sybil_cap=not args.no_sybil_cap,
    )
    _print({"ok": True, **payload})
    return 0


def cmd_snapshot(store: Store, args: argparse.Namespace) -> int:
    date = args.date or now_utc().date().isoformat()
    payload, sha = collect_and_save(
        store,
        date=date,
        netuids=[int(value) for value in args.netuids.split(",") if value.strip()],
        pairs=[value.strip() for value in args.pairs.split(",") if value.strip()],
        network=args.network,
        endpoint=args.endpoint,
        candle_date=args.candle_date,
        suffix=args.suffix,
    )
    _print(
        {
            "ok": True,
            "path": str(store.snapshot_path(date, args.suffix)),
            "sha256": sha,
            "captured_at": payload["captured_at"],
            "block": payload["chain"]["block"],
            "subnets": payload["subnets"],
            "prices": {pair: {"date": p["date"], "close": p["close"]} for pair, p in payload["prices"].items()},
        }
    )
    return 0


def cmd_show(store: Store, args: argparse.Namespace) -> int:
    question = store.load_question(args.question)
    resolution = store.load_resolution(args.question)
    scores = store.load_scores(args.question)
    submissions = store.list_submissions(args.question)
    _print(
        {
            "ok": True,
            "question": question,
            "submissions": submissions,
            "resolution": resolution,
            "scores_sha256": artifact_sha(store.scores_path(args.question))
            if store.scores_path(args.question).exists()
            else None,
            "n_scores": len(scores["scores"]) if scores else 0,
            "record_sha256": artifact_sha(store.record_path(args.question))
            if store.record_path(args.question).exists()
            else None,
            "journal_events": [entry["event"] for entry in store.journal_for(args.question)],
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
    _print(
        {
            "ok": True,
            "path": path,
            "sha256": sha,
            "chain_id": payload["chain_id"],
            "block_number": payload["block_number"],
            "block_hash": payload["block_hash"],
            "captured_at": payload["captured_at"],
            "netuids": payload["netuids"],
            "prices": payload["prices"],
        }
    )
    return 0


def cmd_questions_v2(store: Store, args: argparse.Namespace) -> int:
    from .questions_v2 import check_against_baseline, load_question_files, settle
    from .store import read_json, unseal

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
        result["baseline"] = {
            "path": args.baseline,
            "sha256": sealed["sha256"],
            "block_number": state["block_number"],
            "block_hash": state["block_hash"],
            "captured_at": state["captured_at"],
        }
        checks = {question["id"]: check_against_baseline(question, state) for question in questions}
        result["baseline_checks"] = checks
        result["settlements"] = [settle(question, state) for question in questions]
        result["ok"] = all(
            settlement["void"] or settlement["outcome"] in (0, 1) for settlement in result["settlements"]
        ) and not any(checks.values())
    _print(result)
    return 0 if result["ok"] else 1


def cmd_loop(store: Store, args: argparse.Namespace) -> int:
    from .live_loop import run_live_loop

    result = run_live_loop(
        store,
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
    _add_common(p)
    p.set_defaults(func=cmd_question_add)

    p = sub.add_parser("question-list")
    _add_common(p)
    p.set_defaults(func=cmd_question_list)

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

    p = sub.add_parser("commit")
    p.add_argument("--question", required=True)
    p.add_argument("--hotkey", required=True)
    p.add_argument("--probability", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--nonce", required=True)
    p.add_argument("--stake", type=float, default=0.0)
    p.add_argument("--block", type=int, default=None)
    p.add_argument("--network", default="mainnet", choices=sorted(NETWORKS))
    p.add_argument("--replace", action="store_true")
    _add_common(p)
    p.set_defaults(func=cmd_commit)

    p = sub.add_parser("reveal")
    p.add_argument("--question", required=True)
    p.add_argument("--hotkey", required=True)
    p.add_argument("--probability", required=True)
    p.add_argument("--reason", required=True)
    p.add_argument("--nonce", required=True)
    _add_common(p)
    p.set_defaults(func=cmd_reveal)

    p = sub.add_parser("finalize")
    p.add_argument("--question", required=True)
    _add_common(p)
    p.set_defaults(func=cmd_finalize)

    p = sub.add_parser("resolve")
    p.add_argument("--question", required=True)
    p.add_argument("--snapshot", required=True)
    p.add_argument("--supersede", action="store_true")
    _add_common(p)
    p.set_defaults(func=cmd_resolve)

    p = sub.add_parser("score")
    p.add_argument("--question", required=True)
    p.add_argument("--stake-cap", type=float, default=DEFAULT_STAKE_CAP_TAO)
    p.add_argument("--force", action="store_true")
    _add_common(p)
    p.set_defaults(func=cmd_score)

    p = sub.add_parser("record")
    p.add_argument("--question", required=True)
    p.add_argument("--force", action="store_true")
    _add_common(p)
    p.set_defaults(func=cmd_record)

    p = sub.add_parser("verify")
    p.add_argument("--question", default=None)
    p.add_argument("--all", action="store_true")
    _add_common(p)
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("consensus")
    p.add_argument("--question", required=True)
    p.add_argument("--stake-cap", type=float, default=None, help="absolute cap in TAO; default is 3x median stake")
    _add_common(p)
    p.set_defaults(func=cmd_consensus)

    p = sub.add_parser("weights")
    p.add_argument("--halflife-days", type=float, default=30.0)
    p.add_argument("--min-questions", type=int, default=5)
    p.add_argument("--stake-cap", type=float, default=DEFAULT_STAKE_CAP_TAO)
    p.add_argument("--stake-exponent", type=float, default=0.5)
    p.add_argument("--no-sybil-cap", action="store_true")
    _add_common(p)
    p.set_defaults(func=cmd_weights)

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
    p.add_argument("--baseline", default=None, help="sealed baseline artifact to settle against")
    _add_common(p)
    p.set_defaults(func=cmd_questions_v2)

    p = sub.add_parser("show")
    p.add_argument("--question", required=True)
    _add_common(p)
    p.set_defaults(func=cmd_show)

    p = sub.add_parser("loop")
    p.add_argument("--netuid", type=int, default=64)
    p.add_argument("--field", default="registered_miners")
    p.add_argument("--op", default=">=")
    p.add_argument("--threshold", type=float, required=True)
    p.add_argument("--network", default="mainnet", choices=sorted(NETWORKS))
    p.add_argument("--close-after", type=int, default=90, help="seconds until closes_at")
    p.add_argument("--resolve-after", type=int, default=130, help="seconds until resolves_at")
    p.add_argument("--stake", type=float, default=0.0)
    p.add_argument("--hotkeys", type=int, default=3)
    p.add_argument("--poll-seconds", type=float, default=2.0)
    _add_common(p)
    p.set_defaults(func=cmd_loop)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    store = Store.open(getattr(args, "data", "data"))
    try:
        if args.command == "verify" and not args.all and not args.question:
            parser.error("verify needs --question or --all")
        return args.func(store, args)
    except Exception as exc:  # CLI reports, it does not hide
        return _fail(f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    raise SystemExit(main())
