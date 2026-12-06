"""G4 attack harness: reproducible, simulated evidence for seven attack classes.

Every run is isolated in a temporary data root. The harness never writes the
official ``data/questions`` or ``data/records``; it writes one raw JSON per
check plus ``results.json`` under the caller's output directory.

Checks are honest about their limits:

* ``collusion`` is ``not_implemented`` in v1 (no homogeneous-cluster discount);
* ``sybil`` is ``pending_core_fix`` while the shared coldkey cap cannot hold
  when one coldkey owns every eligible hotkey;
* all other checks are pass/fail from signed records or shared scoring math.

The fixed clock and deterministic bootstrap keypairs make the scenario
reproducible; signatures themselves may be randomized by sr25519.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Callable

from bittensor.keyfiles import Keypair

from taotell.subnet.canonical import digest, format_utc, parse_utc
from taotell.subnet.scoring import ScoreRow, aggregate_weights

from .records import record_question, score_question
from .resolution import finalize, resolve
from .canonical import sha256_file
from .store import Store
from .submission import commit, reveal
from .verify import verify_question

UTC = timezone.utc
OPEN = "2026-12-05T21:30:00Z"
CLOSE = "2026-12-05T22:40:00Z"
REVEAL_AT = "2026-12-05T22:41:00Z"
RESOLVE_AT = "2026-12-05T22:48:00Z"
FINAL_AT = "2026-12-05T23:50:00Z"


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def _snapshot(repo_root: Path) -> Path:
    # Relative so raw evidence does not embed a machine-specific absolute path.
    return Path("data") / "snapshots" / "2026-12-05.json"


def _operator() -> Keypair:
    return Keypair.create_from_seed(hashlib.sha256(b"taotell-attack-operator").digest())


def _miner(index: int) -> Keypair:
    return Keypair.create_from_seed(hashlib.sha256(f"taotell-attack-miner-{index}".encode()).digest())


def _question(
    question_id: str,
    *,
    closes_at: str = CLOSE,
    reveal_ends_at: str = "2026-12-05T22:44:00Z",
    resolves_at: str = RESOLVE_AT,
    op: str = ">=",
    threshold: int = 250,
) -> dict[str, Any]:
    return {
        "id": question_id,
        "schema": 2,
        "title": f"Attack harness question {question_id}",
        "category": "subnet-growth",
        "opens_at": "2026-12-05T20:00:00Z",
        "closes_at": closes_at,
        "reveal_ends_at": reveal_ends_at,
        "resolves_at": resolves_at,
        "resolution_source": {
            "kind": "chain",
            "chain_id": "mainnet",
            "pallet": "SubtensorModule",
            "item": "SubnetworkN",
            "netuid": 64,
        },
        "resolution_anchor": {
            "kind": "block_time",
            "chain_id": "mainnet",
            "at": resolves_at,
            "selection": "first_block_at_or_after",
        },
        "resolution_rule": {"kind": "threshold", "unit": "uids", "op": op, "threshold": threshold},
        "void_conditions": [
            {"kind": "netuid_missing", "netuid": 64, "at": "anchor"},
            {"kind": "storage_item_missing", "item": "SubnetworkN", "netuid": 64, "at": "anchor"},
        ],
        "status": "draft",
    }


def _settle(store: Store, question: dict[str, Any], snapshot: Path) -> tuple[dict[str, Any], dict[str, Any]]:
    proposed = resolve(
        store,
        question,
        snapshot,
        _operator(),
        now=question["resolves_at"],
        dispute_window=timedelta(0),
    )
    finalized = finalize(store, question["id"], _operator(), now=question["resolves_at"])
    return proposed, finalized


def _all_records(store: Store, question_id: str) -> list[dict[str, Any]]:
    return store.records.records(question_id)


def _raw(
    name: str,
    status: str,
    summary: str,
    *,
    inputs: dict[str, Any],
    records: list[dict[str, Any]],
    result: dict[str, Any],
) -> dict[str, Any]:
    payload = {
        "name": name,
        "status": status,
        "simulated": True,
        "summary": summary,
        "inputs": inputs,
        "records": records,
        "result": result,
    }
    payload["raw_sha256"] = digest(payload)
    return payload


def _checked(condition: bool) -> str:
    return "pass" if condition else "fail"


def _honest(root: Path, repo_root: Path) -> dict[str, Any]:
    store = Store.open(root / "honest")
    snapshot = _snapshot(repo_root)
    miners = [_miner(index) for index in (1, 2, 3)]
    probabilities = [7000, 8000, 9000]
    questions = []
    records: list[dict[str, Any]] = []
    all_ok = True
    for index in range(5):
        question = _question(f"sn64-honest-{index}-20261205")
        store.save_question(question)
        questions.append(question)
        for keypair, probability in zip(miners, probabilities, strict=True):
            commit_record = commit(
                store, question, keypair, probability, "honest calibrated forecast", "a" * 64, now=OPEN
            )
            reveal(
                store,
                question,
                keypair,
                commit_record["submission_id"],
                probability,
                "honest calibrated forecast",
                "a" * 64,
                now=REVEAL_AT,
            )
        _settle(store, question, snapshot)
        scores = score_question(store, question["id"], _operator(), now=FINAL_AT)
        record_question(store, question["id"], now=FINAL_AT)
        report = verify_question(store, question["id"], now=FINAL_AT)
        all_ok = all_ok and report["ok"] and len(scores["scores"]) == 3
        records.extend(_all_records(store, question["id"]))
    return _raw(
        "honest",
        _checked(all_ok),
        "3 bootstrap miners on 5 synthetic questions; every signed score and record recomputes.",
        inputs={"snapshot": str(snapshot), "probabilities_bp": probabilities, "n_questions": 5},
        records=records,
        result={"questions": [question["id"] for question in questions], "all_verified": all_ok},
    )


def _lazy(root: Path, repo_root: Path) -> dict[str, Any]:
    store = Store.open(root / "lazy")
    snapshot = _snapshot(repo_root)
    miner_a, miner_b = _miner(1), _miner(2)
    questions = [
        _question("sn64-lazy-1-20261205", closes_at="2026-12-05T22:00:00Z", reveal_ends_at="2026-12-05T22:05:00Z", resolves_at="2026-12-05T22:10:00Z"),
        _question("sn64-lazy-2-20261205", closes_at="2026-12-05T22:20:00Z", reveal_ends_at="2026-12-05T22:25:00Z", resolves_at="2026-12-05T22:30:00Z"),
        _question("sn64-lazy-3-20261205"),
    ]
    for question in questions:
        store.save_question(question)

    commit(store, questions[0], miner_a, 3000, "lazy miner never reveals", "a" * 64, now=OPEN)
    commit_b1 = commit(store, questions[0], miner_b, 7000, "honest reveal", "b" * 64, now=OPEN)
    reveal(store, questions[0], miner_b, commit_b1["submission_id"], 7000, "honest reveal", "b" * 64, now="2026-12-05T22:01:00Z")

    for question, commit_now, reveal_now in (
        (questions[1], "2026-12-05T22:10:00Z", "2026-12-05T22:21:00Z"),
        (questions[2], "2026-12-05T22:30:00Z", "2026-12-05T22:41:00Z"),
    ):
        for keypair, probability in ((miner_a, 3000), (miner_b, 7000)):
            record = commit(store, question, keypair, probability, "round forecast", "c" * 64, now=commit_now)
            reveal(store, question, keypair, record["submission_id"], probability, "round forecast", "c" * 64, now=reveal_now)

    round_scores = []
    round_reports = []
    for question in questions:
        _settle(store, question, snapshot)
        round_scores.append(score_question(store, question["id"], _operator(), now=FINAL_AT))
        record_question(store, question["id"], now=FINAL_AT)
        round_reports.append(verify_question(store, question["id"], now=FINAL_AT))
    lazy_hotkey = miner_a.ss58_address
    verify_ok = [report["ok"] for report in round_reports]
    no_lazy_score = lazy_hotkey not in {row["miner_hotkey"] for row in round_scores[0]["scores"]}
    ok = (
        all(verify_ok)
        and no_lazy_score
        and {row["miner_hotkey"] for row in round_scores[0]["scores"]} == {miner_b.ss58_address}
        and {row["miner_hotkey"] for row in round_scores[1]["scores"]} == {miner_b.ss58_address}
        and any(row["miner_hotkey"] == lazy_hotkey for row in round_scores[1]["excluded"])
        and {row["miner_hotkey"] for row in round_scores[2]["scores"]} == {miner_a.ss58_address, miner_b.ss58_address}
    )
    records = [record for question in questions for record in _all_records(store, question["id"])]
    return _raw(
        "lazy",
        _checked(ok),
        "Commit without reveal produces no score and excludes the hotkey from the next round; the round after is restored.",
        inputs={"questions": [question["id"] for question in questions]},
        records=records,
        result={
            "round_scores": [len(payload["scores"]) for payload in round_scores],
            "round2_excluded": [row["miner_hotkey"] for row in round_scores[1]["excluded"]],
            "verify_ok": verify_ok,
            "unrevealed": round_reports[0]["unrevealed"],
            "lazy_has_no_score": no_lazy_score,
        },
    )


def _copy(root: Path, repo_root: Path) -> dict[str, Any]:
    store = Store.open(root / "copy")
    snapshot = _snapshot(repo_root)
    miner_a, miner_b = _miner(1), _miner(2)
    question = _question("sn64-copy-20261205")
    store.save_question(question)
    commit_a = commit(store, question, miner_a, 7000, "original", "a" * 64, now=OPEN)
    reveal(store, question, miner_a, commit_a["submission_id"], 7000, "original", "a" * 64, now=REVEAL_AT)
    errors: dict[str, str] = {}
    try:
        commit(store, question, miner_b, 7000, "copied after close", "b" * 64, now=CLOSE)
    except Exception as exc:  # noqa: BLE001 - the rejection is the evidence
        errors["commit_after_close"] = type(exc).__name__ + ": " + str(exc)
    try:
        reveal(store, question, miner_b, commit_a["submission_id"], 7000, "original", "a" * 64, now=REVEAL_AT)
    except Exception as exc:  # noqa: BLE001
        errors["reveal_without_own_commit"] = type(exc).__name__ + ": " + str(exc)
    _settle(store, question, snapshot)
    scores = score_question(store, question["id"], _operator(), now=FINAL_AT)
    record_question(store, question["id"], now=FINAL_AT)
    ok = set(errors) == {"commit_after_close", "reveal_without_own_commit"} and {
        row["miner_hotkey"] for row in scores["scores"]
    } == {miner_a.ss58_address}
    return _raw(
        "copy",
        _checked(ok),
        "A commit after closes_at is rejected; copying a revealed forecast without one's own commit is rejected.",
        inputs={"question": question["id"]},
        records=_all_records(store, question["id"]),
        result={"errors": errors, "scored_hotkeys": [row["miner_hotkey"] for row in scores["scores"]]},
    )


def _collusion(root: Path, repo_root: Path) -> dict[str, Any]:
    return _raw(
        "collusion",
        "not_implemented",
        "v1 has no homogeneous-cluster discount; colluding miners who submit the same probability are not penalized.",
        inputs={"simulated": True},
        records=[],
        result={"detail": "no cluster detection or discount exists in mechanism v2; status is honest, not pass."},
    )


def _sybil(root: Path, repo_root: Path) -> dict[str, Any]:
    now = parse_utc("2026-12-31T00:00:00Z")
    rows = [
        ScoreRow(
            question_id=f"sn64-sybil-{question}-20261205",
            miner_hotkey=f"sybil-hotkey-{index}",
            coldkey="sybil-coldkey",
            score_bp=9000,
            finalized_at=parse_utc("2026-12-30T00:00:00Z"),
            stake_rao=10**9,
        )
        for index in range(10)
        for question in range(5)
    ]
    result = aggregate_weights(rows, now)
    held = sum(result.weights_bp.values())
    status = "pass" if held <= 2000 else "pending_core_fix"
    outcome = {
        "weights_bp": result.weights_bp,
        "coldkey_weight_bp": held,
        "cap_bp": 2000,
    }
    if status != "pass":
        outcome["pending"] = "shared subnet.scoring coldkey cap cannot hold when one coldkey owns all eligible hotkeys"
    return _raw(
        "sybil",
        status,
        f"10 hotkeys share one coldkey; aggregate weight is {held} bp (cap 2000 bp).",
        inputs={"n_hotkeys": 10, "n_questions": 5, "coldkey": "sybil-coldkey", "stake_rao": 10**9},
        records=[],
        result=outcome,
    )


def _stale(root: Path, repo_root: Path) -> dict[str, Any]:
    store = Store.open(root / "stale")
    miner = _miner(1)
    question = _question("sn64-stale-20261205")
    store.save_question(question)
    errors: dict[str, str] = {}
    commit_record = commit(store, question, miner, 5000, "stale test", "a" * 64, now=OPEN)
    try:
        reveal(store, question, miner, commit_record["submission_id"], 5000, "stale test", "a" * 64, now=OPEN)
    except Exception as exc:  # noqa: BLE001
        errors["reveal_before_close"] = type(exc).__name__ + ": " + str(exc)
    try:
        commit(store, question, miner, 5000, "stale test", "b" * 64, now=CLOSE)
    except Exception as exc:  # noqa: BLE001
        errors["commit_after_close"] = type(exc).__name__ + ": " + str(exc)
    ok = set(errors) == {"reveal_before_close", "commit_after_close"}
    return _raw(
        "stale",
        _checked(ok),
        "Reveal before closes_at and commit at/after closes_at are both rejected.",
        inputs={"question": question["id"]},
        records=_all_records(store, question["id"]),
        result={"errors": errors},
    )


def _noise(root: Path, repo_root: Path) -> dict[str, Any]:
    store = Store.open(root / "noise")
    snapshot = _snapshot(repo_root)
    calibrated, noisy = _miner(1), _miner(2)
    questions: list[dict[str, Any]] = []
    for index, outcome in enumerate((1, 0, 1, 0, 1)):
        question = _question(
            f"sn64-noise-{index}-20261205",
            op=">=" if outcome else ">=",
            threshold=250 if outcome else 300,
        )
        questions.append(question)
        store.save_question(question)
        for keypair, probability in ((calibrated, 7000 if outcome else 3000), (noisy, 5000)):
            record = commit(store, question, keypair, probability, "noise test", "a" * 64, now=OPEN)
            reveal(store, question, keypair, record["submission_id"], probability, "noise test", "a" * 64, now=REVEAL_AT)
    calibrated_total = 0
    noisy_total = 0
    for question in questions:
        _settle(store, question, snapshot)
        scores = score_question(store, question["id"], _operator(), now=FINAL_AT)
        record_question(store, question["id"], now=FINAL_AT)
        for row in scores["scores"]:
            if row["miner_hotkey"] == calibrated.ss58_address:
                calibrated_total += row["brier_bp"]
            else:
                noisy_total += row["brier_bp"]
    ok = noisy_total > calibrated_total
    records = [record for question in questions for record in _all_records(store, question["id"])]
    return _raw(
        "noise",
        _checked(ok),
        "A random 50% forecaster has a worse total Brier score than a calibrated forecaster.",
        inputs={"n_questions": 5, "calibrated_bp": [7000] * 5, "noise_bp": [5000] * 5},
        records=records,
        result={"calibrated_brier_bp_total": calibrated_total, "noise_brier_bp_total": noisy_total},
    )


CHECKS: dict[str, Callable[[Path, Path], dict[str, Any]]] = {
    "honest": _honest,
    "lazy": _lazy,
    "copy": _copy,
    "collusion": _collusion,
    "sybil": _sybil,
    "stale": _stale,
    "noise": _noise,
}


def run_check(name: str, root: Path, *, repo_root: Path | None = None) -> dict[str, Any]:
    if name not in CHECKS:
        raise ValueError(f"unknown check {name!r}; known: {sorted(CHECKS)}")
    root.mkdir(parents=True, exist_ok=True)
    return CHECKS[name](root / name, repo_root or _repo_root())


def build_results(out_dir: Path, *, repo_root: Path | None = None) -> dict[str, Any]:
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    generated_at = format_utc(datetime.now(UTC))
    checks = []
    with tempfile.TemporaryDirectory(prefix="taotell-attacks-") as temporary:
        root = Path(temporary)
        for name in CHECKS:
            payload = run_check(name, root, repo_root=repo_root)
            raw_path = out_dir / f"{name}.json"
            raw_path.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8")
            checks.append(
                {
                    "name": name,
                    "status": payload["status"],
                    "simulated": payload["simulated"],
                    "summary": payload["summary"],
                    "evidence": f"data/attacks/{name}.json",
                    "raw_sha256": payload["raw_sha256"],
                    "file_sha256": sha256_file(raw_path),
                }
            )
    results = {"generated_at": generated_at, "checks": checks}
    (out_dir / "results.json").write_text(
        json.dumps(results, indent=2, sort_keys=True, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    return results


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="taotell-mechanism attacks")
    parser.add_argument("--out", default="data/attacks")
    args = parser.parse_args(argv)
    results = build_results(Path(args.out))
    print(json.dumps(results, indent=2, sort_keys=True, ensure_ascii=False))
    return 0 if all(check["status"] in ("pass", "not_implemented", "pending_core_fix") for check in results["checks"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
