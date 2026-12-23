#!/bin/bash
# Start, stop, list or supervise the oracle validator and the testnet miner fleet.
#
#   scripts/oracle-run.sh start   [--no-weights]
#   scripts/oracle-run.sh stop
#   scripts/oracle-run.sh status
#   scripts/oracle-run.sh supervise
#
# TT_DATA is the data directory (the bundle is $TT_DATA/oracle). The fleet is
# read from $TT_DATA/fleet.tsv, one miner per line:
#
#   <wallet-name> <hotkey-name> <mode>
#
# Every process is detached, logs to $TT_DATA/logs/ and records its pid in
# $TT_DATA/run/. Starting twice is safe: a live pid is left alone.
#
# `supervise` is the mode launchd owns (com.taotell.oracle.plist): it starts
# whatever is missing every few seconds, and restarts the validator when its
# heartbeat file stops moving. Everything it launches is the same `start`.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TT_DATA="${TT_DATA:-$HOME/Library/Application Support/TaoTell/oracle-s1}"
VALIDATOR_WALLET="${VALIDATOR_WALLET:-taotell}"
VALIDATOR_HOTKEY="${VALIDATOR_HOTKEY:-validator}"
TAOTELL="$ROOT/.venv/bin/taotell"
LOGS="$TT_DATA/logs"
RUN="$TT_DATA/run"
HEARTBEAT="$TT_DATA/oracle/validator/heartbeat.json"
HEARTBEAT_STALE="${TT_HEARTBEAT_STALE:-600}"
mkdir -p "$LOGS" "$RUN"

alive() { [ -f "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null; }

stamp() { date -u +%Y-%m-%dT%H:%M:%SZ; }

# Oracle processes on this data directory that no pid file records. Two miners
# on one hotkey overwrite each other's commitment, so a stray is never harmless.
strays() {
  local known pid parent
  known=" $(cat "$RUN"/*.pid 2>/dev/null | tr '\n' ' ')"
  pgrep -f "taotell oracle (validator|miner) --data $TT_DATA" | while read -r pid; do
    parent="$(ps -o ppid= -p "$pid" 2>/dev/null | tr -d ' ')"
    case "$known" in *" $pid "*|*" $parent "*) ;; *) echo "$pid" ;; esac
  done
}

sweep() {
  local pid
  for pid in $(strays); do kill "$pid" 2>/dev/null && echo "stopped  stray process $pid"; done
}

launch() { # name, args...
  local name="$1"; shift
  local pidfile="$RUN/$name.pid"
  if alive "$pidfile"; then echo "running  $name ($(cat "$pidfile"))"; return; fi
  # exec, so the recorded pid is the worker itself and not a shell around it:
  # stopping a wrapper would leave the worker running with no pid file.
  ( cd "$ROOT" && exec nohup "$TAOTELL" "$@" >>"$LOGS/$name.log" 2>&1 ) &
  echo $! >"$pidfile"
  # keep the machine awake for as long as this process lives (macOS)
  if command -v caffeinate >/dev/null 2>&1; then
    nohup caffeinate -s -w "$(cat "$pidfile")" >/dev/null 2>&1 &
  fi
  echo "started  $name ($(cat "$pidfile"))"
}

missing() { # names of the validator or fleet members that are not alive
  local wallet hotkey mode out=""
  alive "$RUN/validator.pid" || out="validator"
  if [ -f "$TT_DATA/fleet.tsv" ]; then
    while read -r wallet hotkey mode; do
      [ -z "${wallet:-}" ] || [ "${wallet:0:1}" = "#" ] && continue
      alive "$RUN/miner-$wallet-$hotkey.pid" || out="$out miner-$wallet-$hotkey"
    done <"$TT_DATA/fleet.tsv"
  fi
  echo "$out"
}

start_fleet() { # [extra validator flag...]
  sweep
  local extra=()
  [ "${1:-}" = "--no-weights" ] && extra+=(--no-weights)
  launch validator oracle validator --data "$TT_DATA" \
    --wallet-name "$VALIDATOR_WALLET" --hotkey "$VALIDATOR_HOTKEY" ${extra[@]+"${extra[@]}"}
  if [ -f "$TT_DATA/fleet.tsv" ]; then
    local wallet hotkey mode
    while read -r wallet hotkey mode; do
      [ -z "${wallet:-}" ] || [ "${wallet:0:1}" = "#" ] && continue
      launch "miner-$wallet-$hotkey" oracle miner --data "$TT_DATA" \
        --wallet-name "$wallet" --hotkey "$hotkey" --mode "$mode"
    done <"$TT_DATA/fleet.tsv"
  fi
}

stop_fleet() {
  local pidfile
  for pidfile in "$RUN"/*.pid; do
    [ -e "$pidfile" ] || continue
    if alive "$pidfile"; then
      pkill -P "$(cat "$pidfile")" 2>/dev/null  # a worker started by an older version of this script
      kill "$(cat "$pidfile")" 2>/dev/null
      echo "stopped  $(basename "$pidfile" .pid)"
    fi
    rm -f "$pidfile"
  done
  sweep
}

heartbeat_age() { # seconds since the validator last wrote its heartbeat
  [ -f "$HEARTBEAT" ] || { echo 999999; return; }
  echo $(( $(date +%s) - $(stat -f %m "$HEARTBEAT" 2>/dev/null || stat -c %Y "$HEARTBEAT") ))
}

supervise() {
  local missed age sleeper health last_health=0
  echo "$(stamp) supervise $TT_DATA (pid $$)"
  sweep
  while true; do
    missed="$(missing)"
    if [ -z "$missed" ] && alive "$RUN/validator.pid"; then
      age="$(heartbeat_age)"
      if [ "$age" -gt "$HEARTBEAT_STALE" ]; then
        echo "$(stamp) validator heartbeat is ${age}s old, restarting it"
        kill "$(cat "$RUN/validator.pid")" 2>/dev/null
        sleep 1
        missed="validator"
      fi
    fi
    if [ -n "$missed" ]; then
      echo "$(stamp) restarting:$missed"
      start_fleet
    elif [ "$(( $(date +%s) - last_health ))" -ge 60 ]; then
      # processes alive but a due round or epoch missing: say so, once a minute
      last_health=$(date +%s)
      if ! health="$("$TAOTELL" oracle health --data "$TT_DATA" 2>/dev/null)"; then
        echo "$(stamp) health: $(printf '%s' "$health" | tr -d '\n' | cut -c1-400)"
      fi
    fi
    sleep 10 &
    sleeper=$!
    wait "$sleeper" 2>/dev/null || { kill "$sleeper" 2>/dev/null; echo "$(stamp) supervise stopping"; stop_fleet >/dev/null; exit 0; }
  done
}

case "${1:-status}" in
  start) start_fleet "${2:-}" ;;
  stop) stop_fleet ;;
  supervise) supervise ;;
  status)
    for pidfile in "$RUN"/*.pid; do
      [ -e "$pidfile" ] || { echo "nothing started"; break; }
      name="$(basename "$pidfile" .pid)"
      if alive "$pidfile"; then echo "running  $name ($(cat "$pidfile"))"; else echo "DEAD     $name"; fi
    done
    for pid in $(strays); do echo "STRAY    process $pid has no pid file (run stop, then start)"; done
    ;;
  *) echo "usage: $0 start [--no-weights] | stop | supervise | status" >&2; exit 2 ;;
esac
