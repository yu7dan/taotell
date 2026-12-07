#!/bin/bash
# Live price settlement rehearsal: one Gate.io candle question, 1 validator, 1 miner.
#
#   scripts/price-live.sh [--data DIR] [--wait N] [--chain-id ID]
#                         [--reset|--reset-evidence] [--prepare-only]
#
# --data may live under data/local/ (cleared with --reset) or docs/evidence/
# (cleared with --reset-evidence); anything else, including data/ and docs/, is
# refused. Without the matching reset flag a non-empty directory is never touched.
#
# Creates an exchange question on TAO_USDT whose candle opened 2026-12-04
# (already closed), runs the loops with a 5s dispute window, and waits for the
# resolution + score + evidence join. The candle itself is fetched by
# taotell.mechanism.gate at resolution time (no fixture).
#
# --chain-id sets the question's record domain (contract v2 §1). The default
# is `test`, the delivery network, because the question is built at runtime and
# contract v2 requires an exchange question to declare its domain. With
# --chain-id mainnet the validator still runs on testnet 674, but the price
# anchor block is read from mainnet, which is the registry's real path.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DATA="data/local/price-live"
WAIT=420
PORT=8094
CHAIN_ID="test"
RESET_LOCAL=0
RESET_EVIDENCE=0
PREPARE_ONLY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --data) DATA="$2"; shift 2 ;;
    --wait) WAIT="$2"; shift 2 ;;
    --chain-id) CHAIN_ID="$2"; shift 2 ;;
    --reset) RESET_LOCAL=1; shift ;;
    --reset-evidence) RESET_EVIDENCE=1; shift ;;
    --prepare-only) PREPARE_ONLY=1; shift ;;
    *) echo "unknown flag $1" >&2; exit 2 ;;
  esac
done

# shellcheck source=scripts/paths.sh
. "$ROOT/scripts/paths.sh"
PY=".venv/bin/python"
DATA="$(guard_data_path "$ROOT" "$DATA" "price-live" any)" || exit 2
KIND="$(guard_kind "$(path_realpath "$ROOT")" "$DATA")"
if [ "$KIND" = "evidence" ]; then RESET="$RESET_EVIDENCE"; else RESET="$RESET_LOCAL"; fi
prepare_data_dir "$DATA" "$KIND" "$RESET" "price-live" || exit 2

QUESTION_ID=$("$PY" - "$DATA" "$CHAIN_ID" <<'PYQ'
import json, sys
from datetime import UTC, datetime, timedelta
from pathlib import Path
sys.path.insert(0, "src")
from taotell.subnet.canonical import format_utc

data = Path(sys.argv[1])
chain_id = sys.argv[2]
now = datetime.now(UTC).replace(microsecond=0)
# A mechanism-valid price question: the candle must open at or after
# reveal_ends_at, so a candle that is already closed implies the reveal window
# is over. This rehearsal therefore settles live without new submissions (the
# scoring-with-submission path is covered by the synthetic closed-candle test).
resolves = datetime(2026, 12, 6, 0, 0, tzinfo=UTC)
question_id = f"tao-usdt-close-14-{resolves.strftime('%Y%m%d')}"
candle_open = "2026-12-04T00:00:00Z"
question = {
    "id": question_id,
    "schema": 2,
    "title": "Will TAO/USDT close at or above 140.00 on the Gate.io 2026-12-04 daily candle?",
    "category": "price",
    "status": "open",
    "opens_at": "2026-11-20T00:00:00Z",
    "closes_at": "2026-11-28T00:00:00Z",
    "reveal_ends_at": "2026-11-30T00:00:00Z",
    "resolves_at": format_utc(resolves),
    "resolution_source": {
        "kind": "exchange", "exchange": "gateio", "pair": "TAO_USDT", "interval": "1d",
        "candle_open": candle_open, "field": "close", "must_be_closed": True,
    },
    "resolution_anchor": {
        "kind": "candle", "candle_open": candle_open, "must_be_closed": True,
    },
    "resolution_rule": {"kind": "threshold", "unit": "price_e8", "op": ">=", "threshold": 14000000000},
    "void_conditions": [
        {"kind": "exchange_candle_missing", "exchange": "gateio", "pair": "TAO_USDT", "candle_open": candle_open},
        {"kind": "exchange_candle_not_closed", "exchange": "gateio", "pair": "TAO_USDT", "candle_open": candle_open},
    ],
}
if chain_id:
    question["chain_id"] = chain_id
(data / "questions" / f"{question_id}.json").write_text(json.dumps(question, indent=2) + "\n")
print(question_id)
PYQ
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
sys.exit(main(['validator','run','--data','$DATA','--network','test','--netuid','674',
  '--wallet-name','taotell','--hotkey','validator','--port','$PORT','--poll','3',
  '--dispute-seconds','5']))" >/tmp/price-live-validator.log 2>&1 &
VALIDATOR=$!
sleep 4
cleanup() {
  kill -TERM "$VALIDATOR" 2>/dev/null
  wait 2>/dev/null
}
trap cleanup EXIT

for _ in $(seq 1 "$WAIT"); do
  sleep 2
  if "$PY" - "$DATA" <<'PYCHECK'
import json, sys
from pathlib import Path
data = Path(sys.argv[1])
heartbeat = data / "runtime" / "validator.json"
if not heartbeat.exists():
    raise SystemExit(1)
payload = json.loads(heartbeat.read_text())
evidence = list((data / "evidence").glob("*.json")) if (data / "evidence").exists() else []
raise SystemExit(0 if payload["questions"]["finalized"] >= 1 and evidence else 1)
PYCHECK
  then
    break
  fi
done

cleanup
trap - EXIT

"$PY" - "$DATA" <<'PYSUM'
import json, sys
from pathlib import Path
sys.path.insert(0, "src")
from taotell.subnet.snapshot import Snapshot
from taotell.subnet.store import RecordStore

data = Path(sys.argv[1])
store = RecordStore(data)
heartbeat = json.loads((data / "runtime" / "validator.json").read_text())
question_id = sorted(p.stem for p in (data / "questions").glob("*.json"))[0]
resolutions = [r for r in store.records(question_id, {"resolution"}) if r["status"] == "finalized"]
scores = [s for s in store.records(question_id, {"score"})]
snapshot = Snapshot.load(resolutions[-1]["source_snapshot"]["path"]) if resolutions else None
print(json.dumps({
    "question_id": question_id,
    "heartbeat": heartbeat["questions"],
    "errors": heartbeat["errors"],
    "price_waiting": heartbeat.get("price_waiting"),
    "resolution": {
        "id": resolutions[-1]["id"],
        "status": resolutions[-1]["status"],
        "observed": resolutions[-1]["observed"],
        "outcome": resolutions[-1]["outcome"],
        "void": resolutions[-1]["void"],
        "anchor": resolutions[-1]["anchor"],
        "snapshot": resolutions[-1]["source_snapshot"],
    } if resolutions else None,
    "candle_queries": {k: snapshot.query(k) for k in ("CandleOpen", "CandleClose", "CandleWindowClosed")} if snapshot else None,
    "scores": [
        {"miner": s["miner_hotkey"], "probability_bp": s["probability_bp"],
         "brier_bp": s["brier_bp"], "score_bp": s["score_bp"], "weight_bp": s["weight_bp"]}
        for s in scores
    ],
    "store": store.verify(),
}, indent=2, sort_keys=True))
PYSUM
