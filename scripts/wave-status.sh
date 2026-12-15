#!/bin/bash
# Wave health check: heartbeat age, per-question lifecycle counts, errors, weights
# state and each miner's last action.
#
#   scripts/wave-status.sh [--data data] [--max-age 180] [--chain] [--network test] [--json]
#
# Exit codes: 0 healthy, 1 heartbeat missing/stale or errors non-empty, 2 usage.
# --chain also reads testnet state (timelocked weight commits + Weights[674]) and
# needs the venv/bittensor and network; without it the check is offline.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DATA="${TAOTELL_DATA_DIR:-data}"
MAX_AGE=180
CHAIN=0
JSON=0
NETWORK="test"
while [ $# -gt 0 ]; do
  case "$1" in
    --data) DATA="$2"; shift 2 ;;
    --max-age) MAX_AGE="$2"; shift 2 ;;
    --chain) CHAIN=1; shift ;;
    --network) NETWORK="$2"; shift 2 ;;
    --json) JSON=1; shift ;;
    *) echo "unknown flag $1" >&2; exit 2 ;;
  esac
done

PY="${PY:-.venv/bin/python}"
[ -x "$PY" ] || PY=python3

"$PY" - "$DATA" "$MAX_AGE" "$CHAIN" "$JSON" "$NETWORK" <<'PYEOF'
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

data = Path(sys.argv[1])
max_age = float(sys.argv[2])
check_chain = sys.argv[3] == "1"
as_json = sys.argv[4] == "1"
network = sys.argv[5]
runtime = data / "runtime"


def parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value if value.endswith("Z") else value
    return datetime.fromisoformat(text.replace("Z", "+00:00")).astimezone(UTC)


def read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def latest(records: list[dict]) -> dict | None:
    return records[-1] if records else None


now = datetime.now(UTC)
problems: list[str] = []
heartbeat = read_json(runtime / "validator.json")
report: dict = {"checked_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "data": str(data)}

if heartbeat is None:
    problems.append(f"no validator heartbeat at {runtime / 'validator.json'}")
    report["heartbeat"] = None
else:
    updated = parse_iso(heartbeat.get("last_poll_at") or heartbeat.get("updated_at"))
    age = (now - updated).total_seconds() if updated else None
    report["heartbeat"] = {
        "age_seconds": None if age is None else round(age, 1),
        "ok": bool(heartbeat.get("ok")),
        "head": (heartbeat.get("head") or {}).get("block_number"),
        "validator_hotkey": heartbeat.get("validator_hotkey"),
        "updated_at": heartbeat.get("last_poll_at"),
    }
    if age is None or age > max_age:
        problems.append(f"heartbeat is stale (age {age}s > {max_age}s)")
    if not heartbeat.get("ok"):
        problems.append("heartbeat reports ok=false")
    for error in heartbeat.get("errors") or []:
        problems.append(f"runtime error: {error.get('question_id')}: {error.get('error')}")
    for error in heartbeat.get("evidence_errors") or []:
        problems.append(f"evidence join error: {error.get('question_id')}: {error.get('error')}")

# per-question lifecycle, from the questions on disk and the signed records
statuses = ["scheduled", "open", "locked", "resolving", "finalized", "scored", "void", "price_waiting"]
counts = {status: 0 for status in statuses}
per_question: list[dict] = []
price_waiting = {
    entry.get("question_id"): entry.get("reason")
    for entry in (heartbeat or {}).get("price_waiting") or []
}
records_root = data / "records"
for path in sorted((data / "questions").glob("*.json")):
    question = read_json(path) or {}
    qid = question.get("id", path.stem)
    opens = parse_iso(question.get("opens_at"))
    closes = parse_iso(question.get("closes_at"))
    reveal_ends = parse_iso(question.get("reveal_ends_at"))
    resolves = parse_iso(question.get("resolves_at"))
    resolutions = []
    scores = 0
    qdir = records_root / qid
    if qdir.exists():
        for record_path in qdir.glob("*.json"):
            record = read_json(record_path) or {}
            if record.get("type") == "resolution":
                resolutions.append(record)
        scores = len({r.get("miner_hotkey") for r in
                      [read_json(p) or {} for p in qdir.glob("*.json")]
                      if r.get("type") == "score"})
    finalized_records = [r for r in resolutions if r.get("status") == "finalized"]
    resolution = latest(
        sorted(
            finalized_records or resolutions,
            key=lambda r: (r.get("finalized_at") or r.get("proposed_at") or "", r.get("id") or ""),
        )
    )
    finalized = (resolution or {}).get("status") == "finalized"
    if resolution and resolution.get("void") and finalized:
        state = "void"
    elif finalized and scores:
        state = "scored"
    elif finalized:
        state = "finalized"
    elif qid in price_waiting:
        state = "price_waiting"
    elif opens and now < opens:
        state = "scheduled"
    elif closes and now < closes:
        state = "open"
    elif reveal_ends and now < reveal_ends:
        state = "locked"
    else:
        state = "resolving"
    counts[state] += 1
    per_question.append(
        {
            "question_id": qid,
            "state": state,
            "resolution": (resolution or {}).get("status"),
            "void": (resolution or {}).get("void"),
            "outcome": (resolution or {}).get("outcome"),
            "scores": scores,
            "price_wait_reason": price_waiting.get(qid),
        }
    )
report["questions"] = {"counts": counts, "items": per_question}

# weights: last local push plus, optionally, the chain's pending/revealed state
weights = read_json(runtime / "weights.json")
weights_report: dict = {"local": None, "chain": None}
if weights:
    weights_report["local"] = {
        "pushed_at": weights.get("pushed_at"),
        "block_number": weights.get("block_number"),
        "extrinsic": (weights.get("result") or {}).get("extrinsic_id"),
        "success": (weights.get("result") or {}).get("success"),
        "reveal_round": (weights.get("result") or {}).get("data", {}).get("reveal_round"),
        "u16": weights.get("u16"),
    }
if check_chain:
    try:
        import asyncio

        import bittensor as bt

        async def read_chain():
            async with bt.Subtensor(network=network) as client:
                return (
                    await client.weights.weights(netuid=674),
                    await client.weights.timelocked_weight_commits(netuid=674),
                    await client.block(),
                )

        rows, commits, block = asyncio.run(read_chain())
        weights_report["chain"] = {
            "block": block,
            "pending_commit": bool(commits),
            "revealed_row": {str(uid): {str(dest): round(weight, 6) for dest, weight in row.items()}
                             for uid, row in (rows or {}).items()},
        }
    except Exception as error:  # noqa: BLE001 - report as a failure, not a silent note
        weights_report["chain"] = {"error": f"{type(error).__name__}: {error}"}
        problems.append(f"chain check failed: {type(error).__name__}: {error}")
report["weights"] = weights_report

# miners: last action per identity
miners: list[dict] = []
for path in sorted((runtime / "miners").glob("*.json")):
    state = read_json(path) or {}
    entries = state.get("questions") or {}
    committed = [(qid, e.get("committed_at")) for qid, e in entries.items() if e.get("commit_id")]
    revealed = [(qid, e.get("revealed_at")) for qid, e in entries.items() if e.get("reveal_id")]
    miners.append(
        {
            "hotkey": state.get("hotkey", path.stem),
            "updated_at": state.get("updated_at"),
            "committed": len(committed),
            "revealed": len(revealed),
            "last_commit": max(committed, key=lambda item: item[1] or "") if committed else None,
            "last_reveal": max(revealed, key=lambda item: item[1] or "") if revealed else None,
        }
    )
report["miners"] = miners
report["problems"] = problems
report["ok"] = not problems

if as_json:
    print(json.dumps(report, indent=2, sort_keys=True))
else:
    hb = report["heartbeat"] or {}
    print(f"heartbeat: age={hb.get('age_seconds')}s ok={hb.get('ok')} head={hb.get('head')} "
          f"hotkey={hb.get('validator_hotkey')}")
    print("questions: " + ", ".join(f"{key}={value}" for key, value in counts.items()))
    for item in per_question:
        extra = f" wait={item['price_wait_reason']}" if item["price_wait_reason"] else ""
        print(f"  {item['state']:<13} {item['question_id']} scores={item['scores']}"
              f" outcome={item['outcome']}{extra}")
    local = weights_report["local"]
    print("weights: " + ("none" if not local else
          f"block={local['block_number']} tx={local['extrinsic']} success={local['success']} "
          f"reveal_round={local['reveal_round']}"))
    if weights_report["chain"]:
        print("chain weights: " + json.dumps(weights_report["chain"], sort_keys=True))
    for miner in miners:
        print(f"miner {miner['hotkey'][:12]}… committed={miner['committed']} revealed={miner['revealed']} "
              f"last_commit={miner['last_commit']}")
    if problems:
        print("PROBLEMS:")
        for problem in problems:
            print(f"  - {problem}")

raise SystemExit(0 if report["ok"] else 1)
PYEOF
