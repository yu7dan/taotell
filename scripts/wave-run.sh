#!/bin/bash
# Live wave process supervisor: one validator + three bootstrap miners.
#
#   scripts/wave-run.sh start  [--data data] [--port 8091] [--dispute-seconds 7200]
#   scripts/wave-run.sh stop   [--data data]
#   scripts/wave-run.sh status [--data data]
#
# start is idempotent: a component whose PID is already alive is left alone, so
# a repeated start, a cron entry, or a launchd RunAtLoad cannot stack processes.
# Processes are detached with nohup (and caffeinate -s on macOS so the host does
# not sleep through a close), logs and PIDs live under <data>/runtime/{logs,pids}.
#
# The defaults match the live waves: testnet 674, dispute window 7200s. Miners
# use the three bootstrap identities from docs/runbook.md.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ACTION="${1:-status}"
[ $# -gt 0 ] && shift

DATA="data"
PORT=8091
NETWORK="test"
NETUID=674
DISPUTE_SECONDS=7200
POLL=30
CAFFEINATE=1

while [ $# -gt 0 ]; do
  case "$1" in
    --data) DATA="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --network) NETWORK="$2"; shift 2 ;;
    --netuid) NETUID="$2"; shift 2 ;;
    --dispute-seconds) DISPUTE_SECONDS="$2"; shift 2 ;;
    --poll) POLL="$2"; shift 2 ;;
    --no-caffeinate) CAFFEINATE=0; shift ;;
    *) echo "unknown flag $1" >&2; exit 2 ;;
  esac
done

RUNTIME="$DATA/runtime"
LOGS="$RUNTIME/logs"
PIDS="$RUNTIME/pids"
PY="${PY:-.venv/bin/taotell}"
if [ ! -x "$PY" ]; then
  PY="uv run taotell"
fi

# wallet:hotkey:seed triples for the three bootstrap miners
MINERS=(
  "taotell:miner:1"
  "miner2:default:2"
  "miner3:default:3"
)

now_iso() { date -u +%Y-%m-%dT%H:%M:%SZ; }

component_command() {
  local name="$1" wallet="$2" hotkey="$3" seed="$4"
  if [ "$name" = "validator" ]; then
    echo "$PY validator run --data $DATA --network $NETWORK --netuid $NETUID \
--wallet-name taotell --hotkey validator --port $PORT \
--dispute-seconds $DISPUTE_SECONDS --poll $POLL"
  else
    echo "$PY miner run --data $DATA --validator-url http://127.0.0.1:$PORT \
--wallet-name $wallet --hotkey $hotkey --seed $seed --poll $POLL"
  fi
}

is_running() {
  local pid_file="$1"
  [ -f "$pid_file" ] || return 1
  local pid
  pid="$(cat "$pid_file" 2>/dev/null)"
  [ -n "$pid" ] || return 1
  kill -0 "$pid" 2>/dev/null
}

start_component() {
  # separate assignments: bash 3.2 expands all RHS of one `local` before binding
  local name="$1"
  local pid_file="$PIDS/$name.pid"
  local log_file="$LOGS/$name.log"
  local wallet="${2:-}" hotkey="${3:-}" seed="${4:-1}"
  if is_running "$pid_file"; then
    echo "$name already running (pid $(cat "$pid_file"))"
    return 0
  fi
  local command
  command="$(component_command "$name" "$wallet" "$hotkey" "$seed")"
  local prefix=""
  if [ "$CAFFEINATE" = "1" ] && command -v caffeinate >/dev/null 2>&1; then
    prefix="caffeinate -s"
  fi
  # shellcheck disable=SC2086
  nohup $prefix sh -c "exec $command" >>"$log_file" 2>&1 &
  local pid=$!
  echo "$pid" >"$pid_file"
  echo "$name started (pid $pid, log $log_file)"
}

stop_component() {
  local name="$1"
  local pid_file="$PIDS/$name.pid"
  if ! is_running "$pid_file"; then
    rm -f "$pid_file"
    echo "$name not running"
    return 0
  fi
  local pid
  pid="$(cat "$pid_file")"
  kill -TERM "$pid" 2>/dev/null
  for _ in $(seq 1 30); do
    kill -0 "$pid" 2>/dev/null || break
    sleep 1
  done
  kill -KILL "$pid" 2>/dev/null || true
  rm -f "$pid_file"
  echo "$name stopped (pid $pid)"
}

status_component() {
  local name="$1"
  local pid_file="$PIDS/$name.pid"
  if is_running "$pid_file"; then
    echo "$name running (pid $(cat "$pid_file"))"
  else
    echo "$name stopped"
  fi
}

case "$ACTION" in
  start)
    mkdir -p "$LOGS" "$PIDS"
    echo "[$(now_iso)] wave start: data=$DATA port=$PORT netuid=$NETUID dispute=${DISPUTE_SECONDS}s" >>"$LOGS/supervisor.log"
    if ! ls "$DATA/questions"/*.json >/dev/null 2>&1; then
      echo "warning: no questions in $DATA/questions yet; the loops will idle until questions appear" >&2
    fi
    start_component validator
    sleep 4
    for spec in "${MINERS[@]}"; do
      IFS=':' read -r wallet hotkey seed <<<"$spec"
      start_component "miner-$seed" "$wallet" "$hotkey" "$seed"
    done
    echo "validator heartbeat: $RUNTIME/validator.json; logs: $LOGS"
    ;;
  stop)
    for seed in 3 2 1; do stop_component "miner-$seed"; done
    stop_component validator
    echo "[$(now_iso)] wave stop" >>"$LOGS/supervisor.log" 2>/dev/null || true
    ;;
  status)
    status_component validator
    for seed in 1 2 3; do status_component "miner-$seed"; done
    echo "heartbeat: $RUNTIME/validator.json"
    echo "weights:   $RUNTIME/weights.json"
    ;;
  *)
    echo "usage: $0 {start|stop|status} [--data DIR] [--port N] [--dispute-seconds N]" >&2
    exit 2
    ;;
esac
