#!/bin/bash
# Dress rehearsal for the live wave: ten short chain questions on testnet 674,
# driven by the real supervisor (scripts/wave-run.sh).
#
#   scripts/wave-dress.sh [--data data/local/wave-dress] [--port 8093] [--wait 900]
#
# Creates ten schema-2 chain questions with staggered anchors (about six minutes
# end to end), starts one validator + three miners through wave-run.sh, waits for
# all ten to finalize and score, stops the group, and runs the independent
# verifier. Artifacts stay under the rehearsal data dir, never in docs/evidence.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DATA="data/local/wave-dress"
PORT=8093
NETUID=674
WAIT=900
while [ $# -gt 0 ]; do
  case "$1" in
    --data) DATA="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --netuid) NETUID="$2"; shift 2 ;;
    --wait) WAIT="$2"; shift 2 ;;
    *) echo "unknown flag $1" >&2; exit 2 ;;
  esac
done

PY=".venv/bin/python"
TAOTELL=".venv/bin/taotell"
rm -rf "$DATA"
mkdir -p "$DATA/questions"

"$PY" - "$DATA" "$NETUID" <<'PYQ'
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, "src")
from taotell.subnet.canonical import format_utc

data = Path(sys.argv[1])
netuid = int(sys.argv[2])
now = datetime.now(UTC).replace(microsecond=0)
ids = []
for index, threshold in enumerate(range(2, 12)):
    closes = now + timedelta(seconds=150)
    reveal_ends = closes + timedelta(seconds=60)
    resolves = reveal_ends + timedelta(seconds=60 + index * 6)
    question_id = f"dress-netuid{netuid}-uids-{threshold}-{resolves.strftime('%Y%m%d')}"
    question = {
        "id": question_id,
        "schema": 2,
        "title": f"Dress: will netuid {netuid} have at least {threshold} registered UIDs at {format_utc(resolves)}?",
        "category": "subnet-growth",
        "status": "open",
        "opens_at": format_utc(now - timedelta(seconds=10)),
        "closes_at": format_utc(closes),
        "reveal_ends_at": format_utc(reveal_ends),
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
    ids.append(question_id)
print("\n".join(ids))
PYQ

echo "questions written to $DATA/questions"
bash scripts/wave-run.sh start --data "$DATA" --port "$PORT" --netuid "$NETUID" \
  --dispute-seconds 10 --poll 5 --no-caffeinate

deadline=$((SECONDS + WAIT))
while [ $SECONDS -lt $deadline ]; do
  sleep 10
  scored=$("$PY" - "$DATA" <<'PYCOUNT'
import json
import sys
from pathlib import Path

data = Path(sys.argv[1])
heartbeat = data / "runtime" / "validator.json"
if not heartbeat.exists():
    print(0)
    raise SystemExit(0)
payload = json.loads(heartbeat.read_text())
print(payload.get("questions", {}).get("scored", 0))
PYCOUNT
)
  if [ "${scored:-0}" -ge 30 ]; then
    break
  fi
done

bash scripts/wave-run.sh stop --data "$DATA"
echo "--- status ---"
bash scripts/wave-status.sh --data "$DATA" --max-age 600 || true
echo "--- verifier ---"
"$TAOTELL" verify --all --data "$DATA" >"$DATA/verify.json" 2>"$DATA/verify.err" || true
"$PY" - "$DATA" <<'PYREPORT'
import json
import sys
from pathlib import Path

data = Path(sys.argv[1])
report = json.loads((data / "verify.json").read_text())
heartbeat = json.loads((data / "runtime" / "validator.json").read_text())
print(json.dumps({
    "data": str(data),
    "verify": {"n_questions": report.get("n_questions"), "ok": report.get("ok")},
    "heartbeat": heartbeat.get("questions"),
    "errors": heartbeat.get("errors"),
    "evidence_errors": heartbeat.get("evidence_errors"),
}, indent=2, sort_keys=True))
raise SystemExit(0 if report.get("ok") else 1)
PYREPORT
