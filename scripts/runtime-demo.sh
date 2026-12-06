#!/bin/bash
# Local runtime demo: one chain question, one validator, three bootstrap miners.
#
#   scripts/runtime-demo.sh [--data DIR] [--wait N] [--reset] [--prepare-only]
#
# --data must resolve under data/local/; --reset clears a non-empty directory and
# --prepare-only writes the question without starting the loops.
#
# Creates the question under data/local/runtime-demo/questions, starts
# `taotell validator run` and three `taotell miner run` loops as subprocesses,
# waits for the resolution to finalize, stops everything, and prints a JSON
# summary (records, scores, weights, heartbeat). Testnet TAO is only needed for
# weight pushes, and one question never reaches the five-question weight gate.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
DATA="${DATA:-data/local/runtime-demo}"
NETUID="${NETUID:-674}"
WAIT=260
RESET=0
PREPARE_ONLY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --data) DATA="$2"; shift 2 ;;
    --netuid) NETUID="$2"; shift 2 ;;
    --wait) WAIT="$2"; shift 2 ;;
    --reset) RESET=1; shift ;;
    --prepare-only) PREPARE_ONLY=1; shift ;;
    [0-9]*) WAIT="$1"; shift ;;  # legacy positional wait-seconds
    *) echo "unknown flag $1" >&2; exit 2 ;;
  esac
done

# shellcheck source=scripts/paths.sh
. "$ROOT/scripts/paths.sh"
PY=".venv/bin/python"
DATA="$(guard_data_path "$ROOT" "$DATA" "runtime-demo" local)" || exit 2
prepare_data_dir "$DATA" local "$RESET" "runtime-demo" || exit 2

QUESTION_ID=$("$PY" - "$DATA" <<'PY'
import json, sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
sys.path.insert(0, "src")
from taotell.subnet.canonical import format_utc

data = Path(sys.argv[1])
now = datetime.now(UTC).replace(microsecond=0)
question = {
    "id": f"rt-netuid674-uids-{now.strftime('%Y%m%dT%H%M%SZ')}",
    "schema": 2,
    "chain_id": "test",
    "title": "Will netuid 674 have at least 4 registered UIDs at resolution time?",
    "category": "subnet-growth",
    "opens_at": format_utc(now - timedelta(seconds=5)),
    "closes_at": format_utc(now + timedelta(seconds=75)),
    "reveal_ends_at": format_utc(now + timedelta(seconds=135)),
    "resolves_at": format_utc(now + timedelta(seconds=195)),
    "resolution_source": {
        "kind": "chain", "chain_id": "test", "pallet": "SubtensorModule",
        "item": "SubnetworkN", "netuid": 674,
    },
    "resolution_anchor": {
        "kind": "block_time", "chain_id": "test",
        "at": format_utc(now + timedelta(seconds=195)),
        "selection": "first_block_at_or_after",
    },
    "resolution_rule": {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 4},
    "void_conditions": [{"kind": "netuid_missing", "netuid": 674, "at": "anchor"}],
    "status": "open",
}
(data / "questions" / f"{question['id']}.json").write_text(json.dumps(question, indent=2) + "\n")
print(question["id"])
PY
)
echo "question: $QUESTION_ID"
if [ "$PREPARE_ONLY" = "1" ]; then
  echo "prepare-only: question ready in $DATA/questions"
  exit 0
fi

run() { PYTHONPATH=src "$PY" -c "$@"; }

run "
import sys
from taotell.subnet.runtime import main
sys.exit(main(['validator','run','--data','$DATA','--network','test','--netuid','$NETUID',
  '--wallet-name','taotell','--hotkey','validator','--port','8091','--poll','5',
  '--dispute-seconds','5']))" >/tmp/runtime-demo-validator.log 2>&1 &
VALIDATOR=$!
sleep 4

run "
import sys
from taotell.subnet.runtime import main
sys.exit(main(['miner','run','--data','$DATA','--validator-url','http://127.0.0.1:8091',
  '--wallet-name','taotell','--hotkey','miner','--seed','1','--poll','3']))" >/tmp/runtime-demo-miner1.log 2>&1 &
MINER1=$!
run "
import sys
from taotell.subnet.runtime import main
sys.exit(main(['miner','run','--data','$DATA','--validator-url','http://127.0.0.1:8091',
  '--wallet-name','miner2','--hotkey','default','--seed','2','--poll','3']))" >/tmp/runtime-demo-miner2.log 2>&1 &
MINER2=$!
run "
import sys
from taotell.subnet.runtime import main
sys.exit(main(['miner','run','--data','$DATA','--validator-url','http://127.0.0.1:8091',
  '--wallet-name','miner3','--hotkey','default','--seed','3','--poll','3']))" >/tmp/runtime-demo-miner3.log 2>&1 &
MINER3=$!

cleanup() {
  kill -TERM "$VALIDATOR" "$MINER1" "$MINER2" "$MINER3" 2>/dev/null
  wait 2>/dev/null
}
trap cleanup EXIT

for _ in $(seq 1 "$WAIT"); do
  sleep 1
  if "$PY" - "$DATA" <<'PY'
import json, sys
from pathlib import Path
heartbeat = Path(sys.argv[1]) / "runtime" / "validator.json"
if not heartbeat.exists():
    raise SystemExit(1)
payload = json.loads(heartbeat.read_text())
raise SystemExit(0 if payload.get("questions", {}).get("finalized", 0) >= 1 else 1)
PY
  then
    break
  fi
done

cleanup
trap - EXIT

"$PY" - "$DATA" <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0, "src")
from taotell.subnet.store import RecordStore

data = Path(sys.argv[1])
store = RecordStore(data)
heartbeat = json.loads((data / "runtime" / "validator.json").read_text())
question_id = heartbeat["finalized"][0]["question_id"] if heartbeat["finalized"] else None
records = store.records(question_id, {"commit", "reveal", "resolution", "score"}) if question_id else []
summary = {
    "question_id": question_id,
    "heartbeat": {
        "ok": heartbeat["ok"],
        "head": heartbeat["head"]["block_number"],
        "validator_hotkey": heartbeat["validator_hotkey"],
        "questions": heartbeat["questions"],
        "weights": heartbeat["weights"],
        "errors": heartbeat["errors"],
    },
    "submissions": {
        "commits": sum(1 for record in records if record["type"] == "commit"),
        "reveals": sum(1 for record in records if record["type"] == "reveal"),
        "miners": sorted({record["miner_hotkey"] for record in records if record["type"] == "commit"}),
    },
    "resolution": next(
        ({"id": record["id"], "status": record["status"], "outcome": record["outcome"],
          "anchor": record["anchor"], "snapshot": record["source_snapshot"]}
         for record in records if record["type"] == "resolution" and record["status"] == "finalized"),
        None,
    ),
    "scores": [
        {"miner": record["miner_hotkey"], "probability_bp": record["probability_bp"],
         "brier_bp": record["brier_bp"], "score_bp": record["score_bp"],
         "weight_bp": record["weight_bp"]}
        for record in records if record["type"] == "score"
    ],
    "store": store.verify(),
}
print(json.dumps(summary, indent=2, sort_keys=True))
PY
