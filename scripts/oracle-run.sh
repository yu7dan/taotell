#!/bin/bash
# Start, stop or list the oracle validator and the testnet miner fleet.
#
#   scripts/oracle-run.sh start   [--no-weights]
#   scripts/oracle-run.sh stop
#   scripts/oracle-run.sh status
#
# TT_DATA is the data directory (the bundle is $TT_DATA/oracle). The fleet is
# read from $TT_DATA/fleet.tsv, one miner per line:
#
#   <wallet-name> <hotkey-name> <mode>
#
# Every process is detached, logs to $TT_DATA/logs/ and records its pid in
# $TT_DATA/run/. Starting twice is safe: a live pid is left alone.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TT_DATA="${TT_DATA:-$HOME/Library/Application Support/TaoTell/oracle-s1}"
VALIDATOR_WALLET="${VALIDATOR_WALLET:-taotell}"
VALIDATOR_HOTKEY="${VALIDATOR_HOTKEY:-validator}"
TAOTELL="$ROOT/.venv/bin/taotell"
LOGS="$TT_DATA/logs"
RUN="$TT_DATA/run"
mkdir -p "$LOGS" "$RUN"

alive() { [ -f "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null; }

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

case "${1:-status}" in
  start)
    sweep
    extra=()
    [ "${2:-}" = "--no-weights" ] && extra+=(--no-weights)
    launch validator oracle validator --data "$TT_DATA" \
      --wallet-name "$VALIDATOR_WALLET" --hotkey "$VALIDATOR_HOTKEY" ${extra[@]+"${extra[@]}"}
    if [ -f "$TT_DATA/fleet.tsv" ]; then
      while read -r wallet hotkey mode; do
        [ -z "${wallet:-}" ] || [ "${wallet:0:1}" = "#" ] && continue
        launch "miner-$wallet-$hotkey" oracle miner --data "$TT_DATA" \
          --wallet-name "$wallet" --hotkey "$hotkey" --mode "$mode"
      done <"$TT_DATA/fleet.tsv"
    fi
    ;;
  stop)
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
    ;;
  status)
    for pidfile in "$RUN"/*.pid; do
      [ -e "$pidfile" ] || { echo "nothing started"; break; }
      name="$(basename "$pidfile" .pid)"
      if alive "$pidfile"; then echo "running  $name ($(cat "$pidfile"))"; else echo "DEAD     $name"; fi
    done
    for pid in $(strays); do echo "STRAY    process $pid has no pid file (run stop, then start)"; done
    ;;
  *) echo "usage: $0 start [--no-weights] | stop | status" >&2; exit 2 ;;
esac
