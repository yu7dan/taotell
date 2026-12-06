#!/bin/bash
# G2 live run: five chain questions on one testnet subnet, three bootstrap miners.
#
#   scripts/g2-run.sh [--data DIR] [--reset|--reset-evidence] [--prepare-only]
#
# --data may live under data/local/ (cleared with --reset) or docs/evidence/
# (cleared with --reset-evidence); anything else, including data/ and docs/, is
# refused. Without the matching reset flag a non-empty directory is never touched.
#
# Generates five chain questions with staggered anchors, runs one validator and
# three miner loops over an independent data directory, waits for five finalized
# and scored questions plus one on-chain weight push, then waits for the
# commit-reveal round and prints the chain weights row.
#
# Uses testnet only. Writes data/<run>/runtime, records, snapshots and logs under
# the given data directory (default data/local/g2) and /tmp/g2-*.log.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DATA="data/local/g2"
NETUID=674
REVEAL_WAIT=2700
PORT=8093
MAINNET_FORMULA=0
RESET_LOCAL=0
RESET_EVIDENCE=0
PREPARE_ONLY=0

while [ $# -gt 0 ]; do
  case "$1" in
    --data) DATA="$2"; shift 2 ;;
    --netuid) NETUID="$2"; shift 2 ;;
    --reveal-wait) REVEAL_WAIT="$2"; shift 2 ;;
    --mainnet-formula) MAINNET_FORMULA=1; shift ;;
    --reset) RESET_LOCAL=1; shift ;;
    --reset-evidence) RESET_EVIDENCE=1; shift ;;
    --prepare-only) PREPARE_ONLY=1; shift ;;
    *) echo "unknown flag $1" >&2; exit 2 ;;
  esac
done

# shellcheck source=scripts/paths.sh
. "$ROOT/scripts/paths.sh"
PY=".venv/bin/python"
DATA="$(guard_data_path "$ROOT" "$DATA" "g2-run" any)" || exit 2
KIND="$(guard_kind "$(path_realpath "$ROOT")" "$DATA")"
if [ "$KIND" = "evidence" ]; then RESET="$RESET_EVIDENCE"; else RESET="$RESET_LOCAL"; fi
prepare_data_dir "$DATA" "$KIND" "$RESET" "g2-run" || exit 2
# the pinned mainnet baseline gives the bootstrap miners their prior; keep a
# copy inside the run's data dir so the evidence is self-contained
if [ -f data/baselines/mainnet/9659014.json ]; then
  mkdir -p "$DATA/baselines/mainnet"
  cp data/baselines/mainnet/9659014.json "$DATA/baselines/mainnet/9659014.json"
fi

G2_MAINNET_FORMULA="$MAINNET_FORMULA" "$PY" - "$DATA" "$NETUID" >/tmp/g2-question-ids.txt <<'PY'
import json, os, sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
sys.path.insert(0, "src")
from taotell.subnet.canonical import format_utc

data = Path(sys.argv[1])
netuid = int(sys.argv[2])
now = datetime.now(UTC).replace(microsecond=0)
for index, threshold in enumerate([3, 4, 5, 6, 7]):
    resolves = now + timedelta(seconds=200 + index * 12)
    question_id = f"g2-netuid{netuid}-uids-{threshold}-{resolves.strftime('%Y%m%d')}"
    question = {
        "id": question_id,
        "schema": 2,
        "title": f"Will netuid {netuid} have at least {threshold} registered UIDs at {format_utc(resolves)}?",
        "category": "subnet-growth",
        "status": "open",
        "opens_at": format_utc(now - timedelta(seconds=10)),
        "closes_at": format_utc(now + timedelta(seconds=80)),
        "reveal_ends_at": format_utc(now + timedelta(seconds=140)),
        "resolves_at": format_utc(resolves),
        "resolution_source": {
            "kind": "chain", "chain_id": "test", "pallet": "SubtensorModule",
            "item": "SubnetworkN", "netuid": netuid,
        },
        "resolution_anchor": {
            "kind": "block_time", "chain_id": "test", "at": format_utc(resolves),
            "selection": "first_block_at_or_after",
        },
        "resolution_rule": {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": threshold},
        "void_conditions": [
            {"kind": "netuid_missing", "netuid": netuid, "at": "anchor"},
            {"kind": "storage_item_missing", "item": "SubnetworkN", "netuid": netuid, "at": "anchor"},
        ],
    }
    (data / "questions" / f"{question_id}.json").write_text(json.dumps(question, indent=2) + "\n")
    print(question_id)

if os.environ.get("G2_MAINNET_FORMULA") == "1":
    resolves = now + timedelta(seconds=210)
    mainnet_id = f"g2-mainnet18-emission-{resolves.strftime('%Y%m%d')}"
    mainnet = {
        "id": mainnet_id,
        "schema": 2,
        "title": "Will netuid 18 emission sum stay at or above 1500 TAO on mainnet?",
        "category": "concentration",
        "status": "open",
        "opens_at": format_utc(now - timedelta(seconds=10)),
        "closes_at": format_utc(now + timedelta(seconds=80)),
        "reveal_ends_at": format_utc(now + timedelta(seconds=140)),
        "resolves_at": format_utc(resolves),
        "resolution_source": {
            "kind": "chain", "chain_id": "mainnet", "pallet": "SubtensorModule",
            "item": "Emission", "netuid": 18,
        },
        "resolution_anchor": {
            "kind": "block_time", "chain_id": "mainnet", "at": format_utc(resolves),
            "selection": "first_block_at_or_after",
        },
        "resolution_rule": {
            "kind": "formula", "name": "emission_sum_rao", "args": {},
            "unit": "rao", "op": ">=", "threshold": 1500000000000,
        },
        "void_conditions": [
            {"kind": "netuid_missing", "netuid": 18, "at": "anchor"},
            {"kind": "storage_item_missing", "item": "Emission", "netuid": 18, "at": "anchor"},
        ],
    }
    (data / "questions" / f"{mainnet_id}.json").write_text(json.dumps(mainnet, indent=2) + "\n")
    print(mainnet_id)
PY
QUESTION_IDS=()
while IFS= read -r line; do
  [ -n "$line" ] && QUESTION_IDS+=("$line")
done < /tmp/g2-question-ids.txt
echo "questions: ${QUESTION_IDS[*]:-none}"
if [ "$PREPARE_ONLY" = "1" ]; then
  echo "prepare-only: questions ready in $DATA/questions"
  exit 0
fi

run() { PYTHONPATH=src "$PY" -c "$@"; }

run "
import sys
from taotell.subnet.runtime import main
sys.exit(main(['validator','run','--data','$DATA','--network','test','--netuid','$NETUID',
  '--wallet-name','taotell','--hotkey','validator','--port','$PORT','--poll','5',
  '--dispute-seconds','60']))" >/tmp/g2-validator.log 2>&1 &
VALIDATOR=$!
sleep 4

run "
import sys
from taotell.subnet.runtime import main
sys.exit(main(['miner','run','--data','$DATA','--validator-url','http://127.0.0.1:$PORT',
  '--wallet-name','taotell','--hotkey','miner','--seed','1','--poll','3']))" >/tmp/g2-miner1.log 2>&1 &
MINER1=$!
run "
import sys
from taotell.subnet.runtime import main
sys.exit(main(['miner','run','--data','$DATA','--validator-url','http://127.0.0.1:$PORT',
  '--wallet-name','miner2','--hotkey','default','--seed','2','--poll','3']))" >/tmp/g2-miner2.log 2>&1 &
MINER2=$!
run "
import sys
from taotell.subnet.runtime import main
sys.exit(main(['miner','run','--data','$DATA','--validator-url','http://127.0.0.1:$PORT',
  '--wallet-name','miner3','--hotkey','default','--seed','3','--poll','3']))" >/tmp/g2-miner3.log 2>&1 &
MINER3=$!

cleanup() {
  kill -TERM "$VALIDATOR" "$MINER1" "$MINER2" "$MINER3" 2>/dev/null
  wait 2>/dev/null
}
trap cleanup EXIT

EXPECTED=$((5 + MAINNET_FORMULA))
echo "waiting for $EXPECTED finalized questions and a settled weight push"
for _ in $(seq 1 900); do
  sleep 2
  if "$PY" - "$DATA" "$EXPECTED" <<'PYCHECK'
import json, sys
from pathlib import Path
data, expected = Path(sys.argv[1]), int(sys.argv[2])
heartbeat = data / "runtime" / "validator.json"
if not heartbeat.exists():
    raise SystemExit(1)
payload = json.loads(heartbeat.read_text())
weights = data / "runtime" / "weights.json"
settled = weights.exists() and bool(json.loads(weights.read_text()).get("result"))
reason = (payload.get("weights") or {}).get("reason")
waiting = reason in {"pending_reveal", "already revealed on chain"}
raise SystemExit(0 if payload["questions"]["finalized"] >= expected and (settled or waiting) else 1)
PYCHECK
  then
    break
  fi
done

cleanup
trap - EXIT

echo "waiting up to ${REVEAL_WAIT}s for the weights commit to reveal"
"$PY" - "$DATA" "$NETUID" "$REVEAL_WAIT" <<'PY'
import json, subprocess, sys, time
from pathlib import Path
sys.path.insert(0, "src")
from taotell.subnet.canonical import format_utc, parse_utc
from taotell.subnet.chain import SubnetChain

data = Path(sys.argv[1])
netuid = int(sys.argv[2])
wait = float(sys.argv[3])
weights_file = data / "runtime" / "weights.json"
record = json.loads(weights_file.read_text()) if weights_file.exists() else {}

deadline = time.time() + wait
row = {}
while time.time() < deadline:
    async def read():
        async with SubnetChain("test") as chain:
            weights = await chain.client.weights.weights(netuid=netuid)
            commits = await chain.client.weights.timelocked_weight_commits(netuid=netuid)
            head = await chain.head()
            return weights, commits, head
    import asyncio
    weights, commits, head = asyncio.run(read())
    if weights:
        row = {"weights": weights, "head": head, "pending_commits": bool(commits)}
        if not commits:
            break
    time.sleep(20)
print(json.dumps({"pushed": record, "chain_weights": row}, indent=2, sort_keys=True))
PY
