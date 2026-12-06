#!/bin/bash
# Live wave process supervisor: one validator + three bootstrap miners.
#
#   scripts/wave-run.sh start  [--data data] [--port 8091] [--dispute-seconds 7200]
#   scripts/wave-run.sh stop   [--data data]
#   scripts/wave-run.sh status [--data data]
#
# Each component is launched directly (no shell wrapper) and its own PID is
# recorded, so `stop` signals the real taotell process and waits for it to exit;
# `caffeinate -s -w <pid>` is a separate tracked process that keeps the host
# awake while the component lives and is stopped after it. `start` is idempotent:
# a component whose PID is already alive is left alone, so a repeated start, a
# cron entry, or a launchd RunAtLoad cannot stack processes.
#
# Testing hook: --stub-command "sleep 100" (or WAVE_COMPONENT_STUB) replaces the
# taotell argv for both components, so start/stop can be exercised without a
# network. PIDs and logs live under <data>/runtime/{pids,logs}.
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
STUB="${WAVE_COMPONENT_STUB:-}"

while [ $# -gt 0 ]; do
  case "$1" in
    --data) DATA="$2"; shift 2 ;;
    --port) PORT="$2"; shift 2 ;;
    --network) NETWORK="$2"; shift 2 ;;
    --netuid) NETUID="$2"; shift 2 ;;
    --dispute-seconds) DISPUTE_SECONDS="$2"; shift 2 ;;
    --poll) POLL="$2"; shift 2 ;;
    --no-caffeinate) CAFFEINATE=0; shift ;;
    --stub-command) STUB="$2"; shift 2 ;;
    *) echo "unknown flag $1" >&2; exit 2 ;;
  esac
done

RUNTIME="$DATA/runtime"
LOGS="$RUNTIME/logs"
PIDS="$RUNTIME/pids"

# The taotell entry point as an argv array (a path or "uv run taotell").
if [ -x ".venv/bin/taotell" ]; then
  TAOTELL=(.venv/bin/taotell)
else
  TAOTELL=(uv run taotell)
fi

MINERS=(
  "taotell:miner:1"
  "miner2:default:2"
  "miner3:default:3"
)

now_iso() { date -u +%Y-%m-%dT%H:%M:%SZ; }

# Fills the global CMD array for one component; every value is quoted.
component_argv() {
  local name="$1" wallet="$2" hotkey="$3" seed="$4"
  if [ -n "$STUB" ]; then
    # shellcheck disable=SC2206
    CMD=($STUB)
    return
  fi
  if [ "$name" = "validator" ]; then
    CMD=("${TAOTELL[@]}" validator run --data "$DATA" --network "$NETWORK" --netuid "$NETUID" \
      --wallet-name "taotell" --hotkey "validator" --port "$PORT" \
      --dispute-seconds "$DISPUTE_SECONDS" --poll "$POLL")
  else
    CMD=("${TAOTELL[@]}" miner run --data "$DATA" --validator-url "http://127.0.0.1:$PORT" \
      --wallet-name "$wallet" --hotkey "$hotkey" --seed "$seed" --poll "$POLL")
  fi
}

pid_of() {
  local pid_file="$1"
  [ -f "$pid_file" ] || return 1
  local pid
  pid="$(cat "$pid_file" 2>/dev/null)"
  [ -n "$pid" ] || return 1
  echo "$pid"
}

is_running() {
  local pid
  pid="$(pid_of "$1")" || return 1
  kill -0 "$pid" 2>/dev/null
}

wait_gone() {
  # wait up to 30s for a pid to disappear
  local pid="$1" limit="${2:-30}"
  for _ in $(seq 1 "$limit"); do
    kill -0 "$pid" 2>/dev/null || return 0
    sleep 1
  done
  return 1
}

start_component() {
  local name="$1"
  local pid_file="$PIDS/$name.pid"
  local caff_file="$PIDS/caffeinate-$name.pid"
  local log_file="$LOGS/$name.log"
  local wallet="${2:-}" hotkey="${3:-}" seed="${4:-1}"
  if is_running "$pid_file"; then
    echo "$name already running (pid $(pid_of "$pid_file"))"
    return 0
  fi
  # a stale pid file is harmless; drop it before recording the new pid
  rm -f "$pid_file" "$caff_file"
  component_argv "$name" "$wallet" "$hotkey" "$seed"
  nohup "${CMD[@]}" >>"$log_file" 2>&1 &
  local pid=$!
  echo "$pid" >"$pid_file"
  if [ "$CAFFEINATE" = "1" ] && command -v caffeinate >/dev/null 2>&1; then
    # -w waits for the component pid; the watcher exits by itself if the
    # component dies and is also stopped explicitly on `stop`
    caffeinate -s -w "$pid" >/dev/null 2>&1 &
    echo "$!" >"$caff_file"
  fi
  echo "$name started (pid $pid, log $log_file)"
}

stop_component() {
  local name="$1"
  local pid_file="$PIDS/$name.pid"
  local caff_file="$PIDS/caffeinate-$name.pid"
  local pid caff
  pid="$(pid_of "$pid_file")" || pid=""

  if [ -z "$pid" ]; then
    rm -f "$pid_file" "$caff_file"
    echo "$name not running"
    return 0
  fi

  if kill -0 "$pid" 2>/dev/null; then
    kill -TERM "$pid" 2>/dev/null
    if ! wait_gone "$pid" 30; then
      echo "$name did not exit on TERM, sending KILL" >&2
      kill -KILL "$pid" 2>/dev/null
      wait_gone "$pid" 10 || true
    fi
  fi

  caff="$(pid_of "$caff_file")" || caff=""
  if [ -n "$caff" ] && kill -0 "$caff" 2>/dev/null; then
    kill -TERM "$caff" 2>/dev/null
    wait_gone "$caff" 10 || true
  fi
  rm -f "$pid_file" "$caff_file"

  if kill -0 "$pid" 2>/dev/null; then
    echo "$name FAILED to stop (pid $pid still alive)" >&2
    return 1
  fi
  echo "$name stopped (pid $pid)"
}

status_component() {
  local name="$1"
  local pid_file="$PIDS/$name.pid"
  local caff_file="$PIDS/caffeinate-$name.pid"
  if is_running "$pid_file"; then
    local line="$name running (pid $(pid_of "$pid_file"))"
    if is_running "$caff_file"; then
      line="$line, caffeinate $(pid_of "$caff_file")"
    fi
    echo "$line"
  else
    echo "$name stopped"
  fi
}

case "$ACTION" in
  start)
    mkdir -p "$LOGS" "$PIDS"
    echo "[$(now_iso)] wave start: data=$DATA port=$PORT netuid=$NETUID dispute=${DISPUTE_SECONDS}s stub=${STUB:-none}" >>"$LOGS/supervisor.log"
    if [ -z "$STUB" ] && ! ls "$DATA/questions"/*.json >/dev/null 2>&1; then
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
    rc=0
    for seed in 3 2 1; do
      stop_component "miner-$seed" || rc=1
    done
    stop_component validator || rc=1
    echo "[$(now_iso)] wave stop" >>"$LOGS/supervisor.log" 2>/dev/null || true
    # final check: no component pid files left behind
    if ls "$PIDS"/*.pid >/dev/null 2>&1; then
      echo "warning: pid files remain: $(ls "$PIDS"/*.pid)" >&2
      rc=1
    fi
    exit $rc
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
