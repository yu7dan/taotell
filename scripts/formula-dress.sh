#!/bin/bash
# Formula dress rehearsal: five synthetic mainnet question kinds through the
# real supervisor, scored with the testnet 674 identity.
#
#   scripts/formula-dress.sh [--data DIR] [--port N] [--wait N] [--reset] [--prepare-only]
#
# --data must resolve under data/local/; a non-empty directory is reused only with
# --reset, and --prepare-only writes the questions without starting the supervisor.
#
# Covers ValidatorPermit true-count, Emission sum, Emission top1 share,
# Incentive top1 share and a SubnetworkN threshold, all chain_id=mainnet and
# resolving within a couple of seconds of each other (same block in practice).
# Artifacts stay in the rehearsal data dir; nothing is written to data/ or
# docs/evidence.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

DATA="data/local/formula-dress"
PORT=8096
WAIT=900
RESET=0
PREPARE_ONLY=0
while [ $# -gt 0 ]; do
  case "$1" in
    --data) DATA="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --wait) WAIT="$2"; shift 2 ;;
    --reset) RESET=1; shift ;;
    --prepare-only) PREPARE_ONLY=1; shift ;;
    *) echo "unknown flag $1" >&2; exit 2 ;;
  esac
done

# shellcheck source=scripts/paths.sh
. "$ROOT/scripts/paths.sh"
PY=".venv/bin/python"
TAOTELL=".venv/bin/taotell"
DATA="$(guard_data_path "$ROOT" "$DATA" "formula-dress" local)" || exit 2
prepare_data_dir "$DATA" local "$RESET" "formula-dress" || exit 2

"$PY" - "$DATA" <<'PYQ'
import json
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

sys.path.insert(0, "src")
from taotell.subnet.canonical import format_utc

data = Path(sys.argv[1])
now = datetime.now(UTC).replace(microsecond=0)
closes = now + timedelta(seconds=60)
reveal_ends = now + timedelta(seconds=120)

SPECS = [
    ("fd-mainnet64-permit-20", "validators", "ValidatorPermit", "validator_permit_true_count",
     "uids", 20, 0, "Will netuid 64 have at least 20 validator permits?"),
    ("fd-mainnet18-emission-sum", "emission", "Emission", "emission_sum_rao",
     "rao", 1_476_000_000_000, 1, "Will netuid 18 emission sum be at least 1476 TAO?"),
    ("fd-mainnet42-emission-top1", "concentration", "Emission", "emission_top1_share_bp",
     "bp", 2_500, 0, "Will netuid 42 top-1 emission share reach 25.00%?"),
    ("fd-mainnet18-incentive-top1", "concentration", "Incentive", "incentive_top1_share_bp",
     "bp", 5_500, 1, "Will netuid 18 top-1 incentive share reach 55.00%?"),
    ("fd-mainnet42-uids", "subnet-growth", "SubnetworkN", None,
     "uids", 450, 0, "Will netuid 42 have at least 450 registered UIDs?"),
]
for slug, category, item, formula, unit, threshold, offset, title in SPECS:
    resolves = now + timedelta(seconds=180 + offset)
    netuid = int(slug.split("mainnet")[1].split("-")[0])
    question_id = f"{slug}-{resolves.strftime('%Y%m%d')}"
    void_conditions = [
        {"kind": "netuid_missing", "netuid": netuid, "at": "anchor"},
        {"kind": "storage_item_missing", "item": item, "netuid": netuid, "at": "anchor"},
    ]
    if formula in ("emission_top1_share_bp", "incentive_top1_share_bp"):
        void_conditions.append(
            {"kind": "undefined_share", "item": item, "netuid": netuid, "at": "anchor"}
        )
    if formula is None:
        rule = {"kind": "threshold", "unit": unit, "op": ">=", "threshold": threshold}
    else:
        rule = {
            "kind": "formula", "name": formula, "args": {},
            "unit": unit, "op": ">=", "threshold": threshold,
        }
    question = {
        "id": question_id,
        "schema": 2,
        "title": title,
        "category": category,
        "status": "open",
        "opens_at": format_utc(now - timedelta(seconds=10)),
        "closes_at": format_utc(closes),
        "reveal_ends_at": format_utc(reveal_ends),
        "resolves_at": format_utc(resolves),
        "resolution_source": {
            "kind": "chain", "chain_id": "mainnet", "pallet": "SubtensorModule",
            "item": item, "netuid": netuid,
        },
        "resolution_anchor": {
            "kind": "block_time", "chain_id": "mainnet", "at": format_utc(resolves),
            "selection": "first_block_at_or_after",
        },
        "resolution_rule": rule,
        "void_conditions": void_conditions,
    }
    (data / "questions" / f"{question_id}.json").write_text(json.dumps(question, indent=2) + "\n")
    print(question_id)
PYQ

echo "questions written to $DATA/questions"
if [ "$PREPARE_ONLY" = "1" ]; then
  echo "prepare-only: questions ready in $DATA/questions"
  exit 0
fi

if ! bash scripts/wave-run.sh start --data "$DATA" --port "$PORT" --dispute-seconds 60 --poll 5 \
  --no-caffeinate; then
  echo "formula-dress: supervisor failed to start; stopping and aborting" >&2
  bash scripts/wave-run.sh stop --data "$DATA" >/dev/null 2>&1 || true
  exit 1
fi

deadline=$((SECONDS + WAIT))
while [ $SECONDS -lt $deadline ]; do
  sleep 10
  state=$("$PY" - "$DATA" <<'PYCOUNT'
import json
import sys
from pathlib import Path

heartbeat = Path(sys.argv[1]) / "runtime" / "validator.json"
if not heartbeat.exists():
    print("0 0")
    raise SystemExit(0)
payload = json.loads(heartbeat.read_text())
questions = payload.get("questions", {})
print(questions.get("finalized", 0), questions.get("scored", 0))
PYCOUNT
)
  set -- $state
  if [ "${1:-0}" -ge 5 ] && [ "${2:-0}" -ge 15 ]; then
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
weights = data / "runtime" / "weights.json"
print(json.dumps({
    "data": str(data),
    "verify": {"n_questions": report.get("n_questions"), "ok": report.get("ok")},
    "heartbeat": heartbeat.get("questions"),
    "errors": heartbeat.get("errors"),
    "evidence_errors": heartbeat.get("evidence_errors"),
    "weights": json.loads(weights.read_text()) if weights.exists() else None,
}, indent=2, sort_keys=True))
raise SystemExit(0 if report.get("ok") else 1)
PYREPORT
