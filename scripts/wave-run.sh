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
#
# Miner roster: WAVE_MINERS is a space-separated list of wallet:hotkey:seed
# entries that replaces the default three bootstrap miners, so a rehearsal can
# run against fresh identities without editing this file. Unset, the roster is
# the one the last `start` persisted under <data>/runtime/wave-miners (not
# <data>/runtime/miners, which is the miners' own state directory), and with no
# such file it is the historical three (taotell:miner:1 miner2:default:2
# miner3:default:3) — so behaviour is unchanged on a data dir that was never
# started with a custom roster. An explicit WAVE_MINERS always wins; start,
# stop and status all resolve the roster the same way, and stop additionally
# reaps whatever the pid directory records, so changing or dropping the
# variable between commands cannot orphan a running miner.
#
#   WAVE_MINERS="fresh1:default:1 fresh2:default:2 fresh3:default:3" \
#     scripts/wave-run.sh start --data data/local/fresh-dress --port 8095
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

ACTION="${1:-status}"
[ $# -gt 0 ] && shift

DATA="${TAOTELL_DATA_DIR:-data}"
PORT=8091
NETWORK="test"
NETUID=674
DISPUTE_SECONDS=7200
POLL=30
CAFFEINATE=1
START_VERIFY_SECONDS="${START_VERIFY_SECONDS:-1}"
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

# macOS TCC blocks launchd/background processes from reading or replacing files
# under Desktop/Documents/Downloads. The live wave must run from a non-TCC
# live-root (scripts/migrate-live.sh) so its scripts, venv and data live
# together outside those folders; warn loudly here because an interactive
# start works while the next launchd/keepalive start fails with EPERM. Resolve
# relative --data paths and symlinks before comparing so `--data data` from a
# Desktop checkout is caught too.
DATA_ABS="$DATA"
case "$DATA_ABS" in
  /*) ;;
  *) DATA_ABS="$PWD/$DATA_ABS" ;;
esac
DATA_REAL="$(/usr/bin/python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$DATA_ABS" 2>/dev/null || printf '%s' "$DATA_ABS")"
case "$DATA_REAL" in
  "$HOME/Desktop"|"$HOME/Desktop"/*|"$HOME/Documents"|"$HOME/Documents"/*|"$HOME/Downloads"|"$HOME/Downloads"/*)
    echo "wave-run: warning: data dir '$DATA_REAL' is under a macOS TCC-protected folder; launchd/background processes get Operation not permitted. Move the live tree with scripts/migrate-live.sh (TAOTELL_DATA_DIR)." >&2
    ;;
esac

# The taotell entry point as an argv array (a path or "uv run taotell").
if [ -x ".venv/bin/taotell" ]; then
  TAOTELL=(.venv/bin/taotell)
else
  TAOTELL=(uv run taotell)
fi

DEFAULT_MINERS="taotell:miner:1 miner2:default:2 miner3:default:3"
# The roster the last start used, so stop and status address those components
# even when WAVE_MINERS is not exported in their environment. It must not be a
# name the runtime already owns: `<data>/runtime/miners/` is a directory of one
# `<hotkey>.json` per miner (runtime.py `Miner.state_path`), so the roster lives
# next to validator.json and pids/ as `<data>/runtime/wave-miners`.
ROSTER_FILE="$RUNTIME/wave-miners"

# One release wrote the roster to $RUNTIME/miners before it existed as a
# directory here. A file at that path blocks the miner loop from creating its
# state directory (*and* the roster would be lost), so move it out of the way —
# but never touch that name when it is a directory (the runtime's own data).
if [ -f "$RUNTIME/miners" ]; then
  if [ -e "$ROSTER_FILE" ]; then
    mv "$RUNTIME/miners" "$ROSTER_FILE.legacy"
    echo "wave-run: moved the legacy roster file $RUNTIME/miners to $ROSTER_FILE.legacy" >&2
  else
    mv "$RUNTIME/miners" "$ROSTER_FILE"
    echo "wave-run: moved the legacy roster file $RUNTIME/miners to $ROSTER_FILE" >&2
  fi
fi

# One wallet:hotkey:seed per line, blank lines and # comments ignored so an
# operator can annotate the file. Prints the specs on one line.
roster_file_specs() {
  local line
  [ -f "$ROSTER_FILE" ] || return 1
  while IFS= read -r line || [ -n "$line" ]; do
    case "$line" in
      ''|'#'*) continue ;;
    esac
    printf '%s ' "$line"
  done <"$ROSTER_FILE"
}

ROSTER_SOURCE="default"
ROSTER_SPECS="$DEFAULT_MINERS"
if [ -n "${WAVE_MINERS:-}" ]; then
  ROSTER_SPECS="$WAVE_MINERS"
  ROSTER_SOURCE="WAVE_MINERS"
elif persisted="$(roster_file_specs)" && [ -n "${persisted// /}" ]; then
  ROSTER_SPECS="${persisted% }"
  ROSTER_SOURCE="$ROSTER_FILE"
fi

# miner-<seed> for one wallet:hotkey:seed entry; the entry is rejected when it
# is not exactly three colon-separated fields with a numeric seed.
miner_name_of() {
  local spec="$1" wallet hotkey seed rest
  IFS=':' read -r wallet hotkey seed rest <<<"$spec"
  if [ -z "$wallet" ] || [ -z "$hotkey" ] || [ -z "$seed" ] || [ -n "${rest:-}" ]; then
    echo "roster entry '$spec' is not wallet:hotkey:seed" >&2
    return 1
  fi
  case "$seed" in
    ''|*[!0-9]*) echo "roster entry '$spec': seed must be a number" >&2; return 1 ;;
  esac
  printf 'miner-%s\n' "$seed"
}

# Component names follow the seed, exactly as start has always named them
# (miner-<seed>), so stop/status address the roster that was actually started.
# A space-separated string, not an array: bash 3.2 treats an empty array as an
# unbound variable under `set -u`.
MINER_NAMES=""
add_miner_name() {
  case " $MINER_NAMES " in
    *" $1 "*) return 0 ;;
  esac
  MINER_NAMES="${MINER_NAMES:+$MINER_NAMES }$1"
}

for spec in $ROSTER_SPECS; do
  if ! name="$(miner_name_of "$spec")"; then
    # A bad WAVE_MINERS value is an operator error; a bad persisted line must
    # not stop an operator from stopping the wave.
    [ "$ROSTER_SOURCE" = "WAVE_MINERS" ] && exit 2
    echo "ignoring that ${ROSTER_SOURCE} entry" >&2
    continue
  fi
  add_miner_name "$name"
done

if [ "$ACTION" = "start" ] && [ -z "$MINER_NAMES" ]; then
  echo "the miner roster is empty (WAVE_MINERS, $ROSTER_FILE or the default); refusing to start" >&2
  exit 2
fi

now_iso() { date -u +%Y-%m-%dT%H:%M:%SZ; }

LOCK="$RUNTIME/.wave.lock"
# A lock whose holder is provably gone may be reclaimed only after this grace;
# a live holder is never reclaimed, no matter how old the lock is.
LOCK_STALE_SECONDS=30
GROUP_TERM_GRACE_SECONDS=30
GROUP_KILL_GRACE_SECONDS=10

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

lock_holder_lstart() {
  cut -d'|' -f2- "$LOCK/holder" 2>/dev/null
}

lock_is_stale() {
  # A live holder always wins, even if the lock is old: a stop can legitimately
  # hold the lock for a minute, and reclaiming it would let a second supervisor
  # start. lstart guards against PID reuse. Only a provably dead/missing holder
  # (or a reused PID) older than the short grace is reclaimed.
  local holder holder_lstart current_lstart age
  holder="$(lock_holder_pid)"
  holder_lstart="$(lock_holder_lstart)"
  age="$(lock_age_seconds)"

  if [ -n "$holder" ] && kill -0 "$holder" 2>/dev/null; then
    current_lstart="$(lstart_of_pid "$holder")"
    if [ -n "$holder_lstart" ] && [ "$holder_lstart" = "$current_lstart" ]; then
      echo "lock is held by live process $holder (age ${age}s); respecting it" >&2
      return 1
    fi
    echo "stale lock: pid $holder was reused (lstart mismatch)" >&2
  elif [ -n "$holder" ]; then
    echo "stale lock: holder pid $holder is not running" >&2
  else
    echo "stale lock: no holder recorded" >&2
  fi

  if [ "${age:-0}" -gt "$LOCK_STALE_SECONDS" ]; then
    echo "stale lock: age ${age}s > ${LOCK_STALE_SECONDS}s grace" >&2
    return 0
  fi
  echo "lock without a live holder is fresh (age ${age}s); treating as in progress" >&2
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

# Does the command line ps printed belong to the component we recorded? The
# direct comparison is exact and is what ASCII paths always use. macOS ps
# rewrites bytes outside printable ASCII as M-xx / M^X escapes whenever its
# stdout is not a tty (cron, launchd, a script piping its output), so a --data
# path under a non-ASCII directory never matched and every component was
# reported as failed to start. The fallback collapses each escaped byte on the
# ps side and each non-ASCII byte on the marker side to one placeholder, which
# keeps the comparison meaningful without weakening it for ASCII paths.
marker_matches() {
  local cmd="$1" marker="$2" escaped normalised
  [[ "$cmd" == *"$marker"* ]] && return 0
  escaped="$(printf '%s' "$cmd" | LC_ALL=C sed -e 's/M\^./#/g' -e 's/M-./#/g')"
  normalised="$(printf '%s' "$marker" | LC_ALL=C sed -e 's/[^ -~]/#/g')"
  [ -n "$normalised" ] && [[ "$escaped" == *"$normalised"* ]]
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
    || ! marker_matches "$current_cmd" "$stored_marker"; then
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
  # wait up to N seconds for a single pid to disappear
  local pid="$1" limit="${2:-30}"
  for _ in $(seq 1 "$limit"); do
    kill -0 "$pid" 2>/dev/null || return 0
    sleep 1
  done
  return 1
}

group_alive() {
  local pid="$1"
  [ -n "$pid" ] || return 1
  kill -0 -- "-$pid" 2>/dev/null
}

wait_group_gone() {
  local pid="$1" limit="${2:-30}"
  for _ in $(seq 1 "$limit"); do
    group_alive "$pid" || return 0
    sleep 1
  done
  return 1
}

# wait until none of the named components' process groups is alive
wait_all_groups_gone() {
  local limit="$1" name pid any
  shift
  local -a names=("$@")
  for _ in $(seq 1 "$limit"); do
    any=0
    for name in "${names[@]}"; do
      pid="$(pid_of "$PIDS/$name.pid")" || continue
      if group_alive "$pid"; then any=1; break; fi
    done
    [ "$any" -eq 0 ] && return 0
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
  # macOS has no setsid(1): scripts/session_exec.py starts the component in its
  # own process group (or accepts an existing one when the wrapper is already a
  # group leader), so the recorded pid is the group id and stop can signal the
  # whole group, background children included.
  nohup /usr/bin/python3 "$ROOT/scripts/session_exec.py" "${CMD[@]}" >>"$log_file" 2>&1 &
  local pid=$!
  write_pid_file "$pid_file" "$pid" "$(marker_for "$name")"

  # The wrapper can die before exec (bad stub path, missing interpreter): wait a
  # moment and verify the recorded process is alive and is the expected command
  # before reporting success, so a component is never silently lost.
  local wait_seconds="${START_VERIFY_SECONDS:-1}"
  sleep "$wait_seconds"
  pid_identity "$pid_file"
  if [ $? -ne 0 ]; then
    echo "$name failed to start (see $log_file)" >&2
    tail -n 3 "$log_file" 2>/dev/null | sed 's/^/  /' >&2 || true
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      # It is running but its identity could not be verified: keep the pid file
      # so a stop can still reap the whole group instead of leaking it.
      echo "$name pid $pid is alive but unverified; kept $pid_file for stop" >&2
    else
      rm -f "$pid_file" "$caff_file"
    fi
    return 1
  fi
  if [ "$CAFFEINATE" = "1" ] && command -v caffeinate >/dev/null 2>&1; then
    # -w waits for the component pid; the watcher exits by itself if the
    # component dies and is also stopped explicitly on `stop`. Give it its own
    # session (session_exec setsid) exactly like the components: a plain
    # background child stays in the launchd job's process group and is killed
    # when the one-shot `wave-run.sh start` job exits, leaving the host free to
    # sleep through a close.
    nohup /usr/bin/python3 "$ROOT/scripts/session_exec.py" "$(command -v caffeinate)" -s -w "$pid" >/dev/null 2>&1 &
    write_pid_file "$caff_file" "$!" "caffeinate -s -w $pid"
  fi
  echo "$name started (pid $pid, log $log_file)"
}

# Signal a whole component process group. Identity is checked by the caller
# first, so a reused pid can never be signalled.
signal_group() {
  local name="$1" sig="$2" pid
  pid="$(pid_of "$PIDS/$name.pid")" || return 0
  if kill -"$sig" -- "-$pid" 2>/dev/null; then
    : >"$PIDS/$name.signalled"
    return 0
  fi
  # a leader without a group (older pid file / different launch) still gets it
  kill -"$sig" "$pid" 2>/dev/null && : >"$PIDS/$name.signalled"
  return 0
}

# Final bookkeeping for one component after the TERM/KILL phases: verify the
# whole group is gone, stop its caffeinate watcher, drop the files, report.
finish_component() {
  local name="$1"
  local pid_file="$PIDS/$name.pid"
  local caff_file="$PIDS/caffeinate-$name.pid"
  local signalled=0 pid caff
  [ -f "$PIDS/$name.signalled" ] && signalled=1

  pid_identity "$pid_file"
  local identity=$?
  pid="$(pid_of "$pid_file")" || pid=""

  if [ "$identity" -eq 2 ]; then
    echo "$name: pid $pid is not the recorded process (lstart/command mismatch); refusing to kill, removing stale file" >&2
    rm -f "$pid_file" "$caff_file" "$PIDS/$name.signalled"
    return 1
  fi

  if [ -n "$pid" ] && group_alive "$pid"; then
    kill -KILL -- "-$pid" 2>/dev/null
    if ! wait_group_gone "$pid" 5; then
      echo "$name FAILED to stop (process group $pid still alive)" >&2
      return 1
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

  if [ -n "$pid" ] && group_alive "$pid"; then
    echo "$name FAILED to stop (process group $pid still alive)" >&2
    return 1
  fi
  if [ "$signalled" -eq 1 ] || [ "$identity" -eq 0 ]; then
    echo "$name stopped"
  else
    echo "$name not running"
  fi
  return 0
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
    # Persist the roster before launching anything: if a component fails halfway,
    # stop still knows every name start was about to use.
    # shellcheck disable=SC2086 # word splitting: one spec per line
    printf '%s\n' $ROSTER_SPECS >"$ROSTER_FILE"
    echo "[$(now_iso)] wave start: data=$DATA port=$PORT netuid=$NETUID dispute=${DISPUTE_SECONDS}s stub=${STUB:-none} miners=${ROSTER_SPECS} roster=${ROSTER_SOURCE}" >>"$LOGS/supervisor.log"
    if [ -z "$STUB" ] && ! ls "$DATA/questions"/*.json >/dev/null 2>&1; then
      echo "warning: no questions in $DATA/questions yet; the loops will idle until questions appear" >&2
    fi
    rc=0
    start_component validator || rc=1
    sleep 4
    for spec in $ROSTER_SPECS; do
      IFS=':' read -r wallet hotkey seed <<<"$spec"
      start_component "miner-$seed" "$wallet" "$hotkey" "$seed" || rc=1
    done
    if [ "$rc" -ne 0 ]; then
      echo "one or more components failed to start; run 'scripts/wave-run.sh status'" >&2
      exit 1
    fi
    echo "validator heartbeat: $RUNTIME/validator.json; logs: $LOGS"
    ;;
  stop)
    # logs/ too: the final supervisor.log line must not fail on a data dir that
    # was never started from this checkout.
    mkdir -p "$RUNTIME" "$LOGS"
    acquire_lock || exit 1
    rc=0
    # Stop every component start could have launched: the resolved roster plus
    # every component the pid directory still records. A changed or missing
    # WAVE_MINERS can therefore never leave a miner running.
    COMPONENTS="validator"
    add_component() {
      case " $COMPONENTS " in
        *" $1 "*) return 0 ;;
      esac
      COMPONENTS="$COMPONENTS $1"
    }
    for name in $MINER_NAMES; do add_component "$name"; done
    for pid_file in "$PIDS"/*.pid; do
      [ -e "$pid_file" ] || continue
      name="$(basename "$pid_file" .pid)"
      case "$name" in
        caffeinate-*) continue ;;
      esac
      add_component "$name"
    done
    names=($COMPONENTS) # shellcheck disable=SC2206 # names are miner-<seed>/validator
    # identity first: never signal a pid that is not the recorded process
    for name in "${names[@]}"; do
      pid_identity "$PIDS/$name.pid"
      if [ $? -eq 2 ]; then
        echo "$name: pid $(pid_of "$PIDS/$name.pid") is not the recorded process; refusing to kill" >&2
        rm -f "$PIDS/$name.pid" "$PIDS/caffeinate-$name.pid" "$PIDS/$name.signalled"
        rc=1
      fi
    done
    # TERM every group, wait once, then KILL whatever survives, wait once
    for name in "${names[@]}"; do
      pid_identity "$PIDS/$name.pid" && signal_group "$name" TERM
    done
    wait_all_groups_gone "$GROUP_TERM_GRACE_SECONDS" "${names[@]}" || true
    for name in "${names[@]}"; do
      pid="$(pid_of "$PIDS/$name.pid")" || continue
      if group_alive "$pid"; then
        echo "$name did not exit on TERM, sending KILL to its group" >&2
        signal_group "$name" KILL
      fi
    done
    wait_all_groups_gone "$GROUP_KILL_GRACE_SECONDS" "${names[@]}" || true
    for name in "${names[@]}"; do
      finish_component "$name" || rc=1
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
    for name in $MINER_NAMES; do status_component "$name"; done
    echo "roster:    $ROSTER_SPECS (from $ROSTER_SOURCE)"
    echo "heartbeat: $RUNTIME/validator.json"
    echo "weights:   $RUNTIME/weights.json"
    ;;
  *)
    echo "usage: $0 {start|stop|status} [--data DIR] [--port N] [--dispute-seconds N]" >&2
    exit 2
    ;;
esac
