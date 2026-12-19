"""G4 attack harness: reproducible, simulated evidence for seven attack classes.

Every run is isolated in a temporary data root. The harness never writes the
official ``data/questions`` or ``data/records``; it writes one raw JSON per
check plus ``results.json`` under the caller's output directory.

Checks are honest about their limits:

* ``collusion`` passes for the minimal exact-vector clone discount: miners with
  identical score vectors across their finalized questions share a cluster cap
  equal to the strongest member's raw weight. Statistical near-clone clustering
  is not claimed;
* ``sybil`` passes because linear stake is Sybil-neutral and a coldkey split
  with identical forecasts is discounted by the same cluster cap;
* all other checks are pass/fail from signed records or shared scoring math.

The fixed clock and deterministic bootstrap keypairs make the scenario
reproducible; signatures themselves may be randomized by sr25519.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from bittensor.keyfiles import Keypair

from taotell.subnet.canonical import digest, format_utc, parse_utc
from taotell.subnet.scoring import ScoreRow, aggregate_weights

from .canonical import sha256_file
from .records import record_question, score_question
from .resolution import finalize, resolve
from .store import Store
from .submission import commit, reveal
from .verify import verify_question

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
    now = parse_utc("2026-12-31T00:00:00Z")
    question_ids = [f"sn64-collusion-{index}-20261205" for index in range(5)]
    stake = 10 * 10**9
    rows = []
    scores = {"honest": 9600, "clone-1": 9100, "clone-2": 9100, "clone-3": 9100}
    for hotkey, score in scores.items():
        for question_id in question_ids:
            rows.append(
                ScoreRow(
                    question_id=question_id,
                    miner_hotkey=hotkey,
                    coldkey=f"cold-{hotkey}",
                    score_bp=score,
                    finalized_at=parse_utc("2026-12-30T00:00:00Z"),
                    stake_rao=stake,
                )
            )
    result = aggregate_weights(rows, now)
    clones = ["clone-1", "clone-2", "clone-3"]
    clone_total = sum(result.weights_bp.get(hotkey, 0) for hotkey in clones)
    # Undiscounted share the three identical clones would hold under linear stake.
    honest_raw = (9600 - 7500) * 10
    clone_raw = (9100 - 7500) * 10
    undiscounted_clone = (3 * clone_raw * 10000) // (honest_raw + 3 * clone_raw)
    clustered = any(set(cluster) >= set(clones) for cluster in result.clusters)
    ok = (
        clustered
        and clone_total < undiscounted_clone
        and result.weights_bp.get("honest", 0) > clone_total // 3
    )
    return _raw(
        "collusion",
        _checked(ok),
        f"Exact-vector clone cluster of 3 is capped: clones hold {clone_total} bp "
        f"versus {undiscounted_clone} bp without discount.",
        inputs={"n_questions": 5, "clone_scores_bp": 9100, "honest_score_bp": 9600},
        records=[],
        result={
            "weights_bp": result.weights_bp,
            "clusters": result.clusters,
            "clone_weight_bp": clone_total,
            "clone_weight_without_discount_bp": undiscounted_clone,
            "boundary": "exact identical score vectors; near-clone correlation is not implemented",
        },
    )


def _sybil(root: Path, repo_root: Path) -> dict[str, Any]:
    now = parse_utc("2026-12-31T00:00:00Z")
    question_ids = [f"sn64-sybil-{index}-20261205" for index in range(5)]
    final = parse_utc("2026-12-30T00:00:00Z")

    def rows_for(sybil_keys: list[tuple[str, str, int]]) -> list[ScoreRow]:
        rows = [
            ScoreRow(
                question_id=question_id,
                miner_hotkey="honest-miner",
                coldkey="honest-coldkey",
                score_bp=9200,
                finalized_at=final,
                stake_rao=10 * 10**9,
            )
            for question_id in question_ids
        ]
        for hotkey, coldkey, stake_rao in sybil_keys:
            for question_id in question_ids:
                rows.append(
                    ScoreRow(
                        question_id=question_id,
                        miner_hotkey=hotkey,
                        coldkey=coldkey,
                        score_bp=9000,
                        finalized_at=final,
                        stake_rao=stake_rao,
                    )
                )
        return rows

    solid_keys = [("whale-0", "whale-coldkey-0", 100 * 10**9)]
    split_keys = [
        (f"split-{index}", f"split-coldkey-{index}", 10 * 10**9)
        for index in range(10)
    ]
    solid = aggregate_weights(rows_for(solid_keys), now)
    split = aggregate_weights(rows_for(split_keys), now)
    solid_weight = sum(
        weight for hotkey, weight in solid.weights_bp.items() if hotkey != "honest-miner"
    )
    split_weight = sum(
        weight for hotkey, weight in split.weights_bp.items() if hotkey != "honest-miner"
    )
    ok = solid_weight > 0 and split_weight <= solid_weight
    outcome = {
        "solid_weight_bp": solid_weight,
        "split_weight_bp": split_weight,
        "split_coldkeys": len(split_keys),
        "total_sybil_stake_tao": 100,
        "linear_stake": True,
        "collusion_clusters": split.clusters,
        "weights_bp": split.weights_bp,
    }
    return _raw(
        "sybil",
        _checked(ok),
        f"100 TAO split across 10 coldkeys yields {split_weight} bp, not more than "
        f"the single-coldkey {solid_weight} bp (linear stake + clone discount).",
        inputs={
            "n_hotkeys": len(split_keys),
            "n_questions": 5,
            "solid_stake_rao": 100 * 10**9,
            "split_stake_rao_each": 10 * 10**9,
        },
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
    from taotell.subnet.scoring import NO_INFORMATION_SCORE_BP

    store = Store.open(root / "noise")
    snapshot = _snapshot(repo_root)
    calibrated, noisy = _miner(1), _miner(2)
    questions: list[dict[str, Any]] = []
    for index, outcome in enumerate((1, 0, 1, 0, 1)):
        question = _question(
            f"sn64-noise-{index}-20261205",
            op=">=",
            threshold=250 if outcome else 300,
        )
        questions.append(question)
        store.save_question(question)
        for keypair, probability in ((calibrated, 7000 if outcome else 3000), (noisy, 5000)):
            record = commit(store, question, keypair, probability, "noise test", "a" * 64, now=OPEN)
            reveal(store, question, keypair, record["submission_id"], probability, "noise test", "a" * 64, now=REVEAL_AT)
    calibrated_total = 0
    noisy_total = 0
    rows: list[ScoreRow] = []
    stake = 10 * 10**9
    for question in questions:
        _settle(store, question, snapshot)
        scores = score_question(
            store,
            question["id"],
            _operator(),
            now=FINAL_AT,
            stakes_rao={
                calibrated.ss58_address: stake,
                noisy.ss58_address: stake,
            },
        )
        record_question(store, question["id"], now=FINAL_AT)
        for row in scores["scores"]:
            if row["miner_hotkey"] == calibrated.ss58_address:
                calibrated_total += row["brier_bp"]
            else:
                noisy_total += row["brier_bp"]
            rows.append(
                ScoreRow(
                    question_id=question["id"],
                    miner_hotkey=row["miner_hotkey"],
                    coldkey="cold-" + row["miner_hotkey"],
                    score_bp=row["score_bp"],
                    finalized_at=parse_utc(RESOLVE_AT),
                    stake_rao=stake,
                )
            )
    weights = aggregate_weights(rows, parse_utc(FINAL_AT))
    calibrated_weight = weights.weights_bp.get(calibrated.ss58_address, 0)
    noisy_weight = weights.weights_bp.get(noisy.ss58_address, 0)
    calibrated_score = weights.decayed_score_bp.get(calibrated.ss58_address)
    noisy_score = weights.decayed_score_bp.get(noisy.ss58_address)
    ok = (
        noisy_total > calibrated_total
        and noisy_weight == 0
        and noisy.ss58_address in weights.not_ranked
        and calibrated_weight > 0
        and noisy_score is not None
        and noisy_score <= NO_INFORMATION_SCORE_BP
    )
    records = [record for question in questions for record in _all_records(store, question["id"])]
    return _raw(
        "noise",
        _checked(ok),
        "A 50/50 noise forecaster (score 7500 bp) earns zero weight and is not ranked; "
        "the calibrated forecaster earns weight.",
        inputs={"n_questions": 5, "calibrated_bp": [7000] * 5, "noise_bp": [5000] * 5},
        records=records,
        result={
            "calibrated_brier_bp_total": calibrated_total,
            "noise_brier_bp_total": noisy_total,
            "calibrated_weight_bp": calibrated_weight,
            "noise_weight_bp": noisy_weight,
            "calibrated_decayed_score_bp": calibrated_score,
            "noisy_decayed_score_bp": noisy_score,
            "no_information_score_bp": NO_INFORMATION_SCORE_BP,
            "not_ranked": weights.not_ranked,
        },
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
