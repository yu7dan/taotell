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

LOCK="$RUNTIME/.wave.lock"
LOCK_STALE_SECONDS=120

lock_age_seconds() {
  # mtime of the lock directory; 0 when it cannot be read
  local mtime now
  mtime="$(stat -f %m "$LOCK" 2>/dev/null || stat -c %Y "$LOCK" 2>/dev/null)" || return 0
  [ -n "$mtime" ] || { echo 0; return 0; }
  now="$(date +%s)"
  echo $((now - mtime))
}

lock_holder_pid() {
  cut -d'|' -f1 "$LOCK/holder" 2>/dev/null
}

lock_is_stale() {
  # stale when the holder pid is gone, or the lock is older than the grace
  # window (a start takes <10s and a stop at most ~40s)
  local holder age
  holder="$(lock_holder_pid)"
  age="$(lock_age_seconds)"
  if [ -n "$holder" ] && ! kill -0 "$holder" 2>/dev/null; then
    echo "stale lock: holder pid $holder is not running" >&2
    return 0
  fi
  if [ "${age:-0}" -gt "$LOCK_STALE_SECONDS" ]; then
    echo "stale lock: age ${age}s > ${LOCK_STALE_SECONDS}s" >&2
    return 0
  fi
  if [ -z "$holder" ] && [ "${age:-0}" -eq 0 ]; then
    # a lock with no holder that we cannot age is treated as busy
    return 1
  fi
  return 1
}

acquire_lock() {
  mkdir -p "$RUNTIME"
  local attempt
  for attempt in 1 2; do
    if mkdir "$LOCK" 2>/dev/null; then
      printf '%s|%s\n' "$$" "$(lstart_of_pid "$$")" >"$LOCK/holder"
      trap 'rm -rf "$LOCK"' EXIT INT TERM
      return 0
    fi
    if [ "$attempt" -eq 1 ] && lock_is_stale; then
      echo "removing stale lock $LOCK and retrying once" >&2
      rm -rf "$LOCK"
      continue
    fi
    echo "another wave-run start/stop is in progress ($LOCK, holder $(lock_holder_pid)); refusing" >&2
    return 1
  done
  echo "could not acquire $LOCK" >&2
  return 1
}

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

# A pid file holds "pid|lstart|marker". The marker is a substring of the
# expected command line (the data path, or the stub command); lstart pins the
# process instance. A stale file whose pid now belongs to another process must
# never be killed.
pid_of() {
  local pid_file="$1"
  [ -f "$pid_file" ] || return 1
  cut -d'|' -f1 "$pid_file" 2>/dev/null
}

lstart_of_pid() {
  # -ww: never truncate a long command line / data path
  ps -ww -p "$1" -o lstart= 2>/dev/null | sed 's/^ *//; s/ *$//'
}

command_of_pid() {
  ps -ww -p "$1" -o command= 2>/dev/null
}

write_pid_file() {
  local pid_file="$1" pid="$2" marker="$3"
  printf '%s|%s|%s\n' "$pid" "$(lstart_of_pid "$pid")" "$marker" >"$pid_file"
}

# 0 = alive and identity matches; 1 = not running; 2 = pid exists but is a
# different process (stale file, do not kill)
pid_identity() {
  local pid_file="$1"
  [ -f "$pid_file" ] || return 1
  local pid stored_lstart stored_marker current_lstart current_cmd
  pid="$(cut -d'|' -f1 "$pid_file")"
  stored_lstart="$(cut -d'|' -f2 "$pid_file")"
  stored_marker="$(cut -d'|' -f3- "$pid_file")"
  [ -n "$pid" ] || return 1
  kill -0 "$pid" 2>/dev/null || return 1
  current_lstart="$(lstart_of_pid "$pid")"
  current_cmd="$(command_of_pid "$pid")"
  if [ -z "$stored_lstart" ] || [ -z "$stored_marker" ] \
    || [ "$current_lstart" != "$stored_lstart" ] \
    || [[ "$current_cmd" != *"$stored_marker"* ]]; then
    return 2
  fi
  return 0
}

is_running() {
  pid_identity "$1"
  [ $? -eq 0 ]
}

marker_for() {
  local name="$1"
  if [ -n "$STUB" ]; then
    echo "$STUB"
  else
    echo "--data $DATA"
  fi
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
  pid_identity "$pid_file"
  case $? in
    0) echo "$name already running (pid $(pid_of "$pid_file"))"; return 0 ;;
    2) echo "$name: stale pid file points at an unrelated process; replacing it" >&2 ;;
  esac
  rm -f "$pid_file" "$caff_file"
  component_argv "$name" "$wallet" "$hotkey" "$seed"
  nohup "${CMD[@]}" >>"$log_file" 2>&1 &
  local pid=$!
  write_pid_file "$pid_file" "$pid" "$(marker_for "$name")"
  if [ "$CAFFEINATE" = "1" ] && command -v caffeinate >/dev/null 2>&1; then
    # -w waits for the component pid; the watcher exits by itself if the
    # component dies and is also stopped explicitly on `stop`
    caffeinate -s -w "$pid" >/dev/null 2>&1 &
    write_pid_file "$caff_file" "$!" "caffeinate -s -w $pid"
  fi
  echo "$name started (pid $pid, log $log_file)"
}

# Signal every component first, then wait for each: a component that ignores TERM
# costs one grace period in total, not one per component.
signal_component() {
  local name="$1"
  local pid
  pid_identity "$PIDS/$name.pid"
  [ $? -eq 0 ] || return 0
  pid="$(pid_of "$PIDS/$name.pid")"
  if kill -TERM "$pid" 2>/dev/null; then
    # remember that we signalled it, so a fast exit is reported as stopped
    : >"$PIDS/$name.signalled"
  fi
}

stop_component() {
  local name="$1"
  local pid_file="$PIDS/$name.pid"
  local caff_file="$PIDS/caffeinate-$name.pid"
  local pid caff

  pid_identity "$pid_file"
  local identity=$?
  if [ "$identity" -eq 2 ]; then
    pid="$(pid_of "$pid_file")"
    echo "$name: pid $pid is not the recorded process (lstart/command mismatch); refusing to kill, removing stale file" >&2
    rm -f "$pid_file" "$caff_file"
    return 1
  fi
  if [ "$identity" -ne 0 ]; then
    local signalled=0
    [ -f "$PIDS/$name.signalled" ] && signalled=1
    rm -f "$pid_file" "$caff_file" "$PIDS/$name.signalled"
    if [ "$signalled" -eq 1 ]; then
      echo "$name stopped"
    else
      echo "$name not running"
    fi
    return 0
  fi
  pid="$(pid_of "$pid_file")"

  if kill -0 "$pid" 2>/dev/null; then
    if ! wait_gone "$pid" 30; then
      echo "$name did not exit on TERM, sending KILL" >&2
      kill -KILL "$pid" 2>/dev/null
      wait_gone "$pid" 10 || true
    fi
  fi

  caff="$(pid_of "$caff_file")" || caff=""
  if pid_identity "$caff_file"; then
    if [ -n "$caff" ] && kill -0 "$caff" 2>/dev/null; then
      kill -TERM "$caff" 2>/dev/null
      wait_gone "$caff" 10 || true
    fi
  fi
  rm -f "$pid_file" "$caff_file" "$PIDS/$name.signalled"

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
  pid_identity "$pid_file"
  case $? in
    0)
      local line="$name running (pid $(pid_of "$pid_file"))"
      if is_running "$caff_file"; then
        line="$line, caffeinate $(pid_of "$caff_file")"
      fi
      echo "$line"
      ;;
    2) echo "$name stale pid file (pid $(pid_of "$pid_file") is another process)" ;;
    *) echo "$name stopped" ;;
  esac
}

case "$ACTION" in
  start)
    mkdir -p "$LOGS" "$PIDS" "$RUNTIME"
    acquire_lock || exit 1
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
    mkdir -p "$RUNTIME"
    acquire_lock || exit 1
    rc=0
    for name in miner-3 miner-2 miner-1 validator; do
      signal_component "$name"
    done
    for name in miner-3 miner-2 miner-1 validator; do
      stop_component "$name" || rc=1
    done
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
