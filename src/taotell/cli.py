"""The ``taotell`` command line: one entry point for readers, miners and operators.

This module is a dispatcher, not an implementation. Question, commit/reveal,
resolution, scoring and weight logic lives in the mechanism workstream and is
reached through ``taotell.mechanism.cli`` with a lazy import, so there is exactly
one implementation of each rule. The commands implemented here are the ones that
belong to this surface:

* ``doctor``       — what Python, bittensor, data directory and network this install sees
* ``build-site``   — export ``build/*.json`` for the Next.js site (the publish path)
* ``serve``        — the read-only API and optional static site
* ``miner submit`` — verify a browser-signed receipt and append it (mechanism)
* ``miner status`` — a read-only query over the record store

Miner and validator run loops live in ``taotell.subnet.runtime`` (core); when it
is absent the CLI says so in one line instead of raising a traceback.

Exit codes: ``0`` success, ``1`` check failed, ``2`` usage or missing component.
Every command prints one JSON object (except ``--help``/``--version``).
"""

from __future__ import annotations

import argparse
import inspect
import json
import platform
import sys
from pathlib import Path
from typing import Any

from . import __version__

# (command, action) -> mechanism CLI command name. Everything else is forwarded
# verbatim, including --help, so the mechanism parser stays the single source of
# truth for its own flags.
MECHANISM_ROUTES: dict[tuple[str, str], str] = {
    ("question", "add"): "question-add",
    ("question", "list"): "question-list",
    ("question", "show"): "show",
    ("miner", "commit"): "commit",
    ("miner", "submit"): "submit",
    ("miner", "reveal"): "reveal",
    ("resolve", ""): "resolve",
    ("finalize", ""): "finalize",
    ("score", ""): "score",
    ("verify", ""): "verify",
    ("consensus", ""): "consensus",
    ("weights", ""): "weights",
}

RUN_ROUTES: set[tuple[str, str]] = {("miner", "run"), ("validator", "run")}

NETWORKS = {
    "test": "wss://test.finney.opentensor.ai:443",
    "finney": "wss://entrypoint-finney.opentensor.ai:443",
    "local": "ws://127.0.0.1:9944",
}


def _print(payload: Any) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False))


def _fail(message: str, code: int = 2) -> int:
    _print({"ok": False, "error": message})
    return code


# --- mechanism delegation ---------------------------------------------------


def _mechanism_cli() -> Any:
    """Import the mechanism CLI lazily; the module may not be on this branch."""
    from taotell.mechanism import cli

    return cli


def cmd_mechanism(args: argparse.Namespace) -> int:
    route = MECHANISM_ROUTES[(args.command, getattr(args, "action", "") or "")]
    spelled = " ".join(part for part in ("taotell", args.command, getattr(args, "action", "")) if part)
    try:
        cli = _mechanism_cli()
    except ImportError as error:
        missing = getattr(error, "name", None) or "taotell.mechanism"
        return _fail(
            f"`{spelled}` needs the mechanism workstream (module {missing}), which is not in "
            f"this branch/install. Nothing was run."
        )
    forwarded = list(getattr(args, "rest", []) or [])
    argv = ["--data", str(args.data), route, *forwarded]
    try:
        return int(cli.main(argv) or 0)
    except SystemExit as exit_:  # delegated --help / argument errors
        return int(exit_.code or 0)


# --- product commands -------------------------------------------------------


def cmd_doctor(args: argparse.Namespace) -> int:
    from .api.dataset import Dataset

    data = Path(args.data)
    dataset = Dataset.load(data)
    info: dict[str, Any] = {
        "ok": True,
        "taotell": __version__,
        "python": platform.python_version(),
        "python_executable": sys.executable,
        "platform": platform.platform(),
        "network": {
            "requested": args.network,
            "endpoint": NETWORKS.get(args.network, "unknown"),
            "probe": "not probed (doctor is offline-safe; use `taotell doctor --probe` in a later release)",
        },
        "bittensor": None,
        "data": {
            "path": str(data),
            "exists": data.is_dir(),
            "questions": len(dataset.questions),
            "records": sum(len(rows) for rows in dataset.records.values()),
            "settled": len(dataset.settled()),
            "skipped_files": len(dataset.problems),
        },
    }
    try:
        import bittensor

        info["bittensor"] = getattr(bittensor, "__version__", "unknown")
    except Exception as error:  # noqa: BLE001 - report, never crash
        info["bittensor"] = None
        info["bittensor_error"] = f"{type(error).__name__}: {error}"

    if args.web:
        web = Path(args.web)
        info["web"] = {
            "path": str(web),
            "exists": web.is_dir(),
            "index": (web / "index.html").is_file(),
        }
    _print(info)
    return 0


def cmd_build_site(args: argparse.Namespace) -> int:
    """Write the JSON the Next.js site is built from (``build/*.json``).

    The Python side owns the numbers, not the page: ``site/`` renders these files
    at build time. ``--format html`` still lives in ``scripts/build_site.py``;
    this command is the primary publish step.
    """
    from .api import export

    sample = Path(args.sample) if args.sample else None
    if sample is None:
        candidate = Path(args.data).resolve().parent / "docs" / "evidence" / "g1" / "data"
        sample = candidate if candidate.is_dir() else None
    summary = export.write_export(
        Path(args.data), Path(args.out), now=args.now, label=args.label, sample_data=sample
    )
    _print({"ok": True, **summary})
    return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from .api.server import serve

    server = serve(args.data, host=args.host, port=args.port, web_dir=args.web)
    host, port = server.server_address[:2]
    print(
        f"taotell serve listening on http://{host}:{port} "
        f"(data={args.data}, web={args.web or '-'})",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()
    return 0


def cmd_miner_status(args: argparse.Namespace) -> int:
    from .api import views
    from .api.dataset import Dataset

    dataset = Dataset.load(Path(args.data))
    view = views.miner_view(dataset, args.hotkey)
    if view is None:
        return _fail(f"no records for miner {args.hotkey} in {args.data}", code=1)
    _print({"ok": True, "miner": view})
    return 0


def cmd_run(args: argparse.Namespace) -> int:
    """Bridge to ``taotell.subnet.runtime`` (core); clean failure while it is absent."""
    kind = args.command
    try:
        from taotell.subnet import runtime
    except ImportError as error:
        missing = getattr(error, "name", None) or "taotell.subnet.runtime"
        return _fail(
            f"`taotell {kind} run` needs taotell.subnet.runtime (core workstream), which is "
            f"not in this branch/install (module {missing}). Nothing was run."
        )
    entry = getattr(runtime, "main", None) or getattr(runtime, "run", None)
    if entry is None:
        return _fail("taotell.subnet.runtime has no main() or run() entry point")
    forwarded = list(getattr(args, "rest", []) or [])
    takes_argv = any(
        parameter.default is parameter.empty
        for parameter in inspect.signature(entry).parameters.values()
        if parameter.kind in (parameter.POSITIONAL_ONLY, parameter.POSITIONAL_OR_KEYWORD)
    )
    if takes_argv:
        result = entry(forwarded)
    else:
        previous = sys.argv
        sys.argv = ["taotell", kind, "run", *forwarded]
        try:
            result = entry()
        finally:
            sys.argv = previous
    return result if isinstance(result, int) else 0


# --- parser -----------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="taotell",
        description="TaoTell: a prediction subnet on Bittensor. Read-only web/API, CLI for miners.",
    )
    parser.add_argument("--version", action="version", version=f"taotell {__version__}")
    from .api.paths import resolve_default_data_dir

    parser.add_argument(
        "--data",
        default=resolve_default_data_dir("data"),
        help=(
            "record store directory (default: $TAOTELL_DATA_DIR, the migrated "
            "live-root pointer, or ./data)"
        ),
    )
    sub = parser.add_subparsers(dest="command", metavar="<command>")

    doctor = sub.add_parser("doctor", help="report python, bittensor, data directory and network")
    doctor.add_argument("--network", default="test", choices=sorted(NETWORKS))
    doctor.add_argument("--web", default=None, help="optional built site directory to inspect")
    doctor.add_argument("--data", default=argparse.SUPPRESS)
    doctor.set_defaults(func=cmd_doctor)

    build_site = sub.add_parser(
        "build-site", help="export build/*.json for the Next.js site (the publish path)"
    )
    build_site.add_argument("--out", default="build", help="output directory (default: build)")
    build_site.add_argument(
        "--format", choices=("json",), default="json", help="only the JSON export is supported here"
    )
    build_site.add_argument("--now", default=None, help="UTC timestamp to stamp the export with")
    build_site.add_argument("--label", default=None, help="visible banner label for fixture builds")
    build_site.add_argument(
        "--sample",
        default=None,
        help="evidence record store for the worked settlement example (default: docs/evidence/g1/data)",
    )
    build_site.add_argument("--data", default=argparse.SUPPRESS)
    build_site.set_defaults(func=cmd_build_site)

    serve = sub.add_parser("serve", help="serve the read-only JSON API and optional static site")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8080)
    serve.add_argument("--web", default=None, help="static site directory to serve next to the API")
    serve.add_argument("--data", default=argparse.SUPPRESS)
    serve.set_defaults(func=cmd_serve)

    question = sub.add_parser("question", help="add, list or show questions (mechanism)")
    question_sub = question.add_subparsers(dest="action", metavar="<action>")
    for action, help_text in (
        ("add", "add a frozen question file (mechanism)"),
        ("list", "list questions (mechanism)"),
        ("show", "show one question with its records (mechanism)"),
    ):
        leaf = question_sub.add_parser(action, help=help_text, add_help=False)
        leaf.set_defaults(func=cmd_mechanism)

    miner = sub.add_parser("miner", help="commit/reveal forecasts, or check a miner status")
    miner_sub = miner.add_subparsers(dest="action", metavar="<action>")
    for action, help_text in (
        ("commit", "commit a probability hash before close (mechanism)"),
        ("submit", "append a browser-signed receipt file (mechanism)"),
        ("reveal", "reveal a committed probability after close (mechanism)"),
    ):
        leaf = miner_sub.add_parser(action, help=help_text, add_help=False)
        leaf.set_defaults(func=cmd_mechanism)
    status = miner_sub.add_parser("status", help="forecasts and scores for one hotkey (read-only)")
    status.add_argument("--hotkey", required=True)
    status.add_argument("--data", default=argparse.SUPPRESS)
    status.set_defaults(func=cmd_miner_status)

    validator = sub.add_parser("validator", help="run the validator loop (core runtime)")
    validator_sub = validator.add_subparsers(dest="action", metavar="<action>")
    validator_run = validator_sub.add_parser("run", help="run the validator loop", add_help=False)
    validator_run.set_defaults(func=cmd_run)

    miner_run = miner_sub.add_parser("run", help="run the miner loop (core runtime)", add_help=False)
    miner_run.set_defaults(func=cmd_run)

    for name, help_text in (
        ("resolve", "resolve a question against a pinned snapshot (mechanism)"),
        ("finalize", "finalize a resolution after the dispute window (mechanism)"),
        ("score", "score a finalized question (mechanism)"),
        ("verify", "verify records (mechanism)"),
        ("consensus", "publish consensus for one question (mechanism)"),
        ("weights", "compute the weight report (mechanism)"),
    ):
        leaf = sub.add_parser(name, help=help_text, add_help=False)
        leaf.set_defaults(func=cmd_mechanism)

    sub.add_parser("oracle", help="the chain-native oracle: validator, miner, status, recompute, backtest", add_help=False)
    sub.add_parser("prove-mechanism", help="run the scoring code against 19 adversarial miner populations", add_help=False)

    return parser


def split_delegated(raw: list[str]) -> tuple[list[str], list[str]] | None:
    """Split ``argv`` into the product prefix and a verbatim delegated tail.

    ``taotell miner commit --question q1 --reason ...`` must hand ``--question``
    and everything after it to the mechanism parser unchanged, in order. Letting
    argparse see the tail either reorders it or rejects it (REMAINDER does not
    absorb a leading option), so the tail is cut off before parsing.
    """
    index = 0
    while index < len(raw):
        token = raw[index]
        if token == "--data" and index + 1 < len(raw):
            index += 2
            continue
        if token.startswith("--data="):
            index += 1
            continue
        break
    if index >= len(raw):
        return None
    command = raw[index]
    action = raw[index + 1] if index + 1 < len(raw) else ""
    if (command, action) in MECHANISM_ROUTES or (command, action) in RUN_ROUTES:
        return raw[: index + 2], raw[index + 2 :]
    if (command, "") in MECHANISM_ROUTES:
        return raw[: index + 1], raw[index + 1 :]
    return None


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    raw = list(sys.argv[1:] if argv is None else argv)
    # The chain-native oracle has its own command tree and its own parser.
    if raw[:1] == ["oracle"]:
        from taotell.oracle.cli import main as oracle_main

        return oracle_main(raw[1:])
    if raw[:1] == ["prove-mechanism"]:
        from taotell.oracle.lab import main as lab_main

        return lab_main(raw[1:])
    split = split_delegated(raw)
    if split is not None:
        prefix, tail = split
        args = parser.parse_args(prefix)
        args.rest = tail
    else:
        args = parser.parse_args(raw)
    if not hasattr(args, "func"):
        parser.print_help()
        return 0
    try:
        return int(args.func(args) or 0)
    except SystemExit:
        raise
    except KeyboardInterrupt:
        return 130
    except BrokenPipeError:
        return 0
    except Exception as error:  # noqa: BLE001 - a CLI reports in one line, not a traceback
        return _fail(f"{type(error).__name__}: {error}")


if __name__ == "__main__":
    raise SystemExit(main())
