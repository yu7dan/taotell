#!/bin/bash
# Move the live wave (scripts + venv + mutable data) to a macOS non-TCC path.
#
# Why: launchd / background processes on macOS get EPERM (Operation not
# permitted) reading or replacing files under ~/Desktop, ~/Documents and
# ~/Downloads. The repo lives on Desktop, so every atomic replace of
# data/runtime/*.json, journal appends and question reads fail once the
# interactive/TCC context is gone. Retrying os.replace cannot fix that; the
# runner and the data it writes must live outside those protected folders.
#
#   scripts/migrate-live.sh plan     [--live-root DIR] [--source-root DIR]
#   scripts/migrate-live.sh migrate  [--live-root DIR] [--source-root DIR] [--force] [--install]
#   scripts/migrate-live.sh sync-registry [--live-root DIR] [--source-root DIR]
#   scripts/migrate-live.sh verify   [--live-root DIR]
#   scripts/migrate-live.sh rollback [--live-root DIR] [--source-root DIR]
#
# Default live root: "$HOME/Library/Application Support/TaoTell/live".
# migrate COPIES code and data (the source data/ is never modified or deleted),
# builds a fresh .venv in the live root with `uv sync`, removes copied stale
# pid/lock files (processes belong to the old tree), renders the launchd plist
# from deploy/launchd/com.taotell.wave.plist.template, prepares
# ~/.config/taotell/wave.env (proxy variables), and with --install backs up the
# old LaunchAgent and loads the new one. Data copied: everything under data/,
# including records/, journal.jsonl, events.jsonl, evidence/, snapshots/,
# runtime/{validator.json,weights.json,miners/,logs/}, questions/, baselines/.
#
# `verify` runs a real launchd probe (launchctl submit) that reads and replaces
# a file inside the live root, then imports taotell from the live .venv. This is
# the only proof that matters for the TCC failure mode.
#
# `rollback` stops the live wave, unloads/removes the new plist, restores the
# backed-up LaunchAgent if there was one, and leaves the live-root data in place
# (nothing is deleted). Copy live changes back explicitly if needed (see the
# printed command).
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SOURCE_ROOT="$ROOT"
LIVE_ROOT="$HOME/Library/Application Support/TaoTell/live"
DATA_SOURCE=""
ACTION="plan"
FORCE=0
INSTALL=0
SKIP_LEGACY_STOP=0
ENV_FILE="${TAOTELL_WAVE_ENV:-$HOME/.config/taotell/wave.env}"
LIVE_ROOT_POINTER="${TAOTELL_LIVE_ROOT_FILE:-$HOME/.config/taotell/live-root}"
PLIST_DEST="$HOME/Library/LaunchAgents/com.taotell.wave.plist"
LABEL="com.taotell.wave"
PROXY_KEYS="http_proxy https_proxy all_proxy no_proxy HTTP_PROXY HTTPS_PROXY ALL_PROXY NO_PROXY"

usage() {
  sed -n '2,40p' "$0" | sed 's/^# \{0,1\}//'
}

while [ $# -gt 0 ]; do
  case "$1" in
    plan|migrate|sync-registry|verify|rollback) ACTION="$1"; shift ;;
    --live-root) LIVE_ROOT="$2"; shift 2 ;;
    --source-root) SOURCE_ROOT="$2"; shift 2 ;;
    --data-source) DATA_SOURCE="$2"; shift 2 ;;
    --env-file) ENV_FILE="$2"; shift 2 ;;
    --force) FORCE=1; shift ;;
    --install) INSTALL=1; shift ;;
    --skip-legacy-stop) SKIP_LEGACY_STOP=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown flag $1" >&2; usage >&2; exit 2 ;;
  esac
done

[ -n "$DATA_SOURCE" ] || DATA_SOURCE="$SOURCE_ROOT/data"

# Absolute paths for comparisons.
case "$LIVE_ROOT" in
  /*) ;;
  *) LIVE_ROOT="$PWD/$LIVE_ROOT" ;;
esac

tcc_protected() {
  case "$1" in
    "$HOME/Desktop"|"$HOME/Desktop"/*|"$HOME/Documents"|"$HOME/Documents"/*|"$HOME/Downloads"|"$HOME/Downloads"/*)
      return 0 ;;
  esac
  return 1
}

need_safe_live_root() {
  if tcc_protected "$LIVE_ROOT"; then
    echo "migrate-live: refusing live-root '$LIVE_ROOT': it is inside a macOS TCC-protected folder (Desktop/Documents/Downloads). Choose e.g. \"$HOME/Library/Application Support/TaoTell/live\"." >&2
    exit 2
  fi
}

check_source() {
  if [ ! -d "$SOURCE_ROOT/scripts" ] || [ ! -d "$SOURCE_ROOT/src" ]; then
    echo "migrate-live: source root '$SOURCE_ROOT' does not look like the repo (missing scripts/ or src/)" >&2
    exit 2
  fi
  if [ ! -d "$DATA_SOURCE/questions" ]; then
    echo "migrate-live: data source '$DATA_SOURCE' has no questions/ directory" >&2
    exit 2
  fi
}

assert_no_live_wave_pids() {
  local pids_dir="$1" label="$2" pid_file pid live=0
  if ! ls "$pids_dir"/*.pid >/dev/null 2>&1; then
    return 0
  fi
  for pid_file in "$pids_dir"/*.pid; do
    pid="$(cut -d'|' -f1 "$pid_file" 2>/dev/null)"
    if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
      echo "migrate-live: $label still has a live process (pid $pid in $pid_file); refusing to continue" >&2
      live=1
    fi
  done
  [ "$live" = "0" ]
}

stop_legacy_runner() {
  if [ "$SKIP_LEGACY_STOP" = "1" ]; then
    echo "legacy stop skipped (--skip-legacy-stop)"
    return 0
  fi
  # The old screen daemon (/tmp/wave-keepalive.sh, script now deleted) loses
  # Desktop TCC and loops forever; a wave-run supervisor in the source tree may
  # also still own old pids. Stop both and verify they are actually gone before
  # copying data, so the live root cannot be doubled.
  if [ -d "$DATA_SOURCE/runtime/pids" ] && ls "$DATA_SOURCE/runtime/pids"/*.pid >/dev/null 2>&1; then
    echo "stopping wave recorded under $DATA_SOURCE ..."
    local stop_output
    if ! stop_output="$(/bin/bash "$SOURCE_ROOT/scripts/wave-run.sh" stop --data "$DATA_SOURCE" 2>&1)"; then
      echo "migrate-live: failed to stop the source wave: ${stop_output:-wave-run.sh stop failed}" >&2
      return 1
    fi
  fi
  if ! assert_no_live_wave_pids "$DATA_SOURCE/runtime/pids" "source data"; then
    return 1
  fi
  if command -v screen >/dev/null 2>&1 && screen -ls 2>/dev/null | grep -q '[0-9][0-9]*\.wave-keepalive'; then
    echo "quitting legacy screen session wave-keepalive ..."
    if ! screen -S wave-keepalive -X quit >/dev/null 2>&1; then
      echo "migrate-live: failed to quit legacy screen session wave-keepalive" >&2
      return 1
    fi
    sleep 1
  fi
  if command -v screen >/dev/null 2>&1 && screen -ls 2>/dev/null | grep -q '[0-9][0-9]*\.wave-keepalive'; then
    echo "migrate-live: screen session wave-keepalive is still running; quit it before migrating" >&2
    return 1
  fi
  if pgrep -f '/tmp/wave-keepalive.sh' >/dev/null 2>&1; then
    echo "migrate-live: a /tmp/wave-keepalive.sh process is still running; stop it before migrating" >&2
    return 1
  fi
  return 0
}

copy_tree() {
  # copy_tree <label> <src> <dst>; rsync -a preserves times/permissions; source is read-only to us.
  local label="$1" src="$2" dst="$3"
  shift 3
  if [ ! -e "$src" ]; then
    echo "  skip $label (missing $src)"
    return 0
  fi
  mkdir -p "$dst"
  if command -v rsync >/dev/null 2>&1; then
    rsync -a "$@" "${src%/}/" "${dst%/}/"
  else
    cp -R "$src"/. "$dst"/
  fi
}

dir_file_count() {
  [ -d "$1" ] || { echo 0; return 0; }
  find "$1" -type f 2>/dev/null | wc -l | tr -d ' '
}

compare_preserved() {
  local ok=0 count_src count_dst
  for sub in records evidence snapshots questions baselines runtime/miners; do
    count_src="$(dir_file_count "$DATA_SOURCE/$sub")"
    count_dst="$(dir_file_count "$LIVE_ROOT/data/$sub")"
    if [ "$count_src" != "$count_dst" ]; then
      echo "migrate-live: $sub file count differs: source $count_src, live $count_dst" >&2
      ok=1
    fi
  done
  for f in journal.jsonl events.jsonl runtime/wave-miners runtime/validator.json runtime/weights.json; do
    if [ -f "$DATA_SOURCE/$f" ]; then
      if [ ! -f "$LIVE_ROOT/data/$f" ] || ! cmp -s "$DATA_SOURCE/$f" "$LIVE_ROOT/data/$f"; then
        echo "migrate-live: $f was not copied byte-for-byte" >&2
        ok=1
      fi
    fi
  done
  if command -v diff >/dev/null 2>&1 && ! diff -rq "$DATA_SOURCE/questions" "$LIVE_ROOT/data/questions" >/dev/null 2>&1; then
    echo "migrate-live: questions/ differs after copy" >&2
    ok=1
  fi
  if [ -d "$DATA_SOURCE/runtime/miners" ] && ! diff -rq "$DATA_SOURCE/runtime/miners" "$LIVE_ROOT/data/runtime/miners" >/dev/null 2>&1; then
    echo "migrate-live: runtime/miners differs after copy" >&2
    ok=1
  fi
  return "$ok"
}

render_plist() {
  local template="$1" out="$2"
  if [ ! -f "$template" ]; then
    echo "migrate-live: missing plist template $template" >&2
    return 1
  fi
  /usr/bin/python3 - "$template" "$LIVE_ROOT" "$HOME" "$out" <<'PY'
import sys
from pathlib import Path
template, root, home, out = sys.argv[1:5]
text = Path(template).read_text(encoding="utf-8")
text = text.replace("__ROOT__", root).replace("__HOME__", home)
Path(out).write_text(text, encoding="utf-8")
PY
}

write_env_file() {
  local parent
  parent="$(dirname "$ENV_FILE")"
  mkdir -p "$parent"
  if [ -f "$ENV_FILE" ]; then
    echo "updating TAOTELL_DATA_DIR in existing $ENV_FILE (other variables preserved)"
    /usr/bin/python3 - "$ENV_FILE" "$LIVE_ROOT/data" <<'PY'
import re
import sys
from pathlib import Path
path, data = Path(sys.argv[1]), sys.argv[2]
lines = path.read_text(encoding="utf-8").splitlines()
pattern = re.compile(r"^\s*(export\s+)?TAOTELL_DATA_DIR=")
lines = [line for line in lines if not pattern.match(line)]
lines.append("export TAOTELL_DATA_DIR='" + data.replace("'", "'\\''") + "'")
path.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
    chmod 600 "$ENV_FILE"
    return 0
  fi
  local found=0 key value
  local tmp="$ENV_FILE.tmp.$$"
  {
    echo "# TaoTell live wave environment, sourced by scripts/wave-launchd.sh and deploy-vercel.sh."
    echo "# Fill in the proxy URLs this host needs for bittensor/chain access."
    printf "export TAOTELL_DATA_DIR='%s'\n" "$LIVE_ROOT/data"
  } >"$tmp"
  for key in $PROXY_KEYS; do
    if value="$(printenv "$key" 2>/dev/null)" && [ -n "$value" ]; then
      /usr/bin/python3 - "$key" "$value" >>"$tmp" <<'PY'
import sys
key, value = sys.argv[1], sys.argv[2]
print(f"export {key}='{value.replace(chr(39), chr(39) + chr(92) + chr(39) + chr(39))}'")
PY
      found=1
    fi
  done
  if [ "$found" = "0" ]; then
    cat >>"$tmp" <<'EOF'
# No proxy variables were set in the migrating shell; uncomment and edit if needed:
# export https_proxy='http://127.0.0.1:7897'
# export http_proxy='http://127.0.0.1:7897'
# export all_proxy='socks5h://127.0.0.1:7897'
EOF
  fi
  mv "$tmp" "$ENV_FILE"
  chmod 600 "$ENV_FILE"
  echo "wrote $ENV_FILE (mode 600, proxy vars captured=$found)"
}

bootstrap_plist() {
  if launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1; then
    launchctl bootout "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || true
  fi
  if launchctl bootstrap "gui/$(id -u)" "$PLIST_DEST" >/dev/null 2>&1; then
    return 0
  fi
  launchctl unload -w "$PLIST_DEST" >/dev/null 2>&1 || true
  launchctl load -w "$PLIST_DEST"
}

tcc_probe() {
  # Run a probe through launchd itself (not the interactive shell) so TCC
  # enforcement matches the real LaunchAgent. Writes only inside the live root.
  local probe_dir="$LIVE_ROOT/.tcc-probe"
  local script="/tmp/taotell-tcc-probe.$$.sh"
  local output="/tmp/taotell-tcc-probe.$$.out"
  local label="com.taotell.tccprobe.$$"
  mkdir -p "$probe_dir"
  printf 'old\n' >"$probe_dir/existing.json"
  printf 'new\n' >"$probe_dir/replacing.tmp"
  cat >"$script" <<EOF
#!/bin/bash
exec >>"$output" 2>&1
echo "started \$(date)"
cat "$probe_dir/existing.json" >/dev/null && echo "read ok" || echo "read FAIL"
(echo newer >"$probe_dir/created.json") && echo "create ok" || echo "create FAIL"
/usr/bin/python3 - "$probe_dir" <<'PY'
import os, pathlib, sys
d = pathlib.Path(sys.argv[1])
try:
    os.replace(d / "replacing.tmp", d / "existing.json")
    print("replace ok")
except Exception as e:
    print("replace FAIL", repr(e))
PY
cd "$LIVE_ROOT" || exit 1
"$LIVE_ROOT/.venv/bin/python" - <<'PY'
try:
    import taotell
    from pathlib import Path
    q = Path("$LIVE_ROOT") / "data" / "questions"
    print("venv import ok", len(list(q.glob("*.json"))), "questions")
except Exception as e:
    print("venv import FAIL", repr(e))
PY
echo "TCC_PROBE_DONE"
EOF
  chmod +x "$script"
  : >"$output"
  launchctl submit -l "$label" -- /bin/bash "$script"
  local waited=0
  while [ "$waited" -lt 30 ]; do
    grep -q 'TCC_PROBE_DONE' "$output" 2>/dev/null && break
    sleep 0.2
    waited=$((waited + 1))
  done
  sleep 0.2
  launchctl remove "$label" >/dev/null 2>&1 || true
  local rc=0
  cat "$output"
  if grep -q 'replace FAIL' "$output" || grep -q 'read FAIL' "$output" || grep -q 'venv import FAIL' "$output" || ! grep -q 'TCC_PROBE_DONE' "$output"; then
    echo "migrate-live: launchd TCC probe FAILED (see above)" >&2
    rc=1
  fi
  rm -f "$script" "$output"
  rm -rf "$probe_dir"
  return "$rc"
}

do_plan() {
  need_safe_live_root
  check_source
  cat <<EOF
TaoTell live-root migration plan
  source root : $SOURCE_ROOT
  source data : $DATA_SOURCE
  live root   : $LIVE_ROOT
  launchd     : $PLIST_DEST (label $LABEL)
  wave env    : $ENV_FILE

Steps migrate performs:
  1. stop the source wave (if any pids) and quit the legacy screen wave-keepalive
  2. copy runtime code (src/, scripts/, deploy/, pyproject.toml, uv.lock) into the live root
  3. build a fresh .venv in the live root (uv sync) — no path back to Desktop
  4. rsync data/ into $LIVE_ROOT/data (records, journal.jsonl, events.jsonl,
     evidence, snapshots, questions, baselines, runtime state/logs; stale pids
     and locks excluded/removed; no tmp files), then compare counts/bytes
  5. render $LIVE_ROOT/com.taotell.wave.plist and $ENV_FILE
  6. with --install: back up an existing LaunchAgent, install and load the new one

Rollback: scripts/migrate-live.sh rollback --live-root "\$LIVE_ROOT"
EOF
}

do_migrate() {
  need_safe_live_root
  check_source
  local existed=0 reload_existing=0
  if [ -e "$LIVE_ROOT/.taotell-live-root" ]; then
    existed=1
    if [ "$FORCE" != "1" ]; then
      echo "migrate-live: '$LIVE_ROOT' already holds a migrated live root; pass --force to refresh it" >&2
      exit 1
    fi
    # Never rewrite code/data under a running live wave. Stop it (and pause the
    # launchd watchdog) first, then refresh; --install reloads the agent below.
    if [ -f "$LIVE_ROOT/scripts/wave-run.sh" ]; then
      echo "stopping the live wave in $LIVE_ROOT before refresh ..."
      local live_stop_output
      if ! live_stop_output="$(/bin/bash "$LIVE_ROOT/scripts/wave-run.sh" stop --data "$LIVE_ROOT/data" 2>&1)"; then
        echo "migrate-live: could not stop the live wave: ${live_stop_output:-wave-run.sh stop failed}; refusing to refresh a running tree" >&2
        exit 1
      fi
    fi
    if ! assert_no_live_wave_pids "$LIVE_ROOT/data/runtime/pids" "live-root data"; then
      echo "migrate-live: refusing to refresh while the live-root wave is still running" >&2
      exit 1
    fi
    if launchctl print "gui/$(id -u)/$LABEL" >/dev/null 2>&1; then
      echo "pausing launchd $LABEL during refresh ..."
      launchctl bootout "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || true
      reload_existing=1
    fi
  fi
  if ! stop_legacy_runner; then
    echo "migrate-live: source/legacy runner is still active; refusing to copy data" >&2
    exit 1
  fi
  if ! assert_no_live_wave_pids "$DATA_SOURCE/runtime/pids" "source data"; then
    echo "migrate-live: refusing to copy data while source wave processes are alive" >&2
    exit 1
  fi
  mkdir -p "$LIVE_ROOT/data/runtime/pids" "$LIVE_ROOT/data/runtime/logs"
  echo "copying runtime code ..."
  copy_tree src "$SOURCE_ROOT/src" "$LIVE_ROOT/src"
  copy_tree scripts "$SOURCE_ROOT/scripts" "$LIVE_ROOT/scripts"
  copy_tree deploy "$SOURCE_ROOT/deploy" "$LIVE_ROOT/deploy"
  for f in pyproject.toml uv.lock README.md LICENSE NOTICE; do
    [ -f "$SOURCE_ROOT/$f" ] && cp "$SOURCE_ROOT/$f" "$LIVE_ROOT/$f"
  done
  chmod +x "$LIVE_ROOT"/scripts/*.sh "$LIVE_ROOT"/scripts/*.py 2>/dev/null || true

  echo "creating live venv (uv sync) ..."
  if ! command -v uv >/dev/null 2>&1; then
    echo "migrate-live: uv is required to create the live-root venv" >&2
    exit 1
  fi
  if ! (cd "$LIVE_ROOT" && uv sync); then
    echo "migrate-live: uv sync failed in $LIVE_ROOT" >&2
    exit 1
  fi
  if [ ! -x "$LIVE_ROOT/.venv/bin/taotell" ]; then
    echo "migrate-live: $LIVE_ROOT/.venv/bin/taotell missing after uv sync" >&2
    exit 1
  fi

  echo "copying data (source data/ is read-only to this script) ..."
  local skip_data_copy=0
  if [ "$existed" = "1" ] && [ -d "$LIVE_ROOT/data/questions" ]; then
    # A refresh (--force) must never roll live progress back to the stale
    # caller's data copy. Keep the live store; only code/venv/plist and the
    # read-only question/baseline registries are updated.
    echo "preserving existing live data in $LIVE_ROOT/data (not overwritten by $DATA_SOURCE)"
    for registry in questions baselines; do
      if [ -d "$DATA_SOURCE/$registry" ]; then
        echo "syncing new read-only $registry entries from $DATA_SOURCE (existing live files kept) ..."
        copy_tree "$registry" "$DATA_SOURCE/$registry/" "$LIVE_ROOT/data/$registry/" --ignore-existing
      fi
    done
    skip_data_copy=1
  fi
  if [ "$skip_data_copy" != "1" ]; then
    # --exclude runtime pids/locks because pids name processes in the old tree;
    # --exclude stale *.tmp because writes now use unique temp names.
    copy_tree data "$DATA_SOURCE/" "$LIVE_ROOT/data/" \
      --exclude 'local/' \
      --exclude 'runtime/pids/' \
      --exclude 'runtime/.wave.lock/' \
      --exclude 'runtime/*.tmp' \
      --exclude 'runtime/.*.tmp'
    mkdir -p "$LIVE_ROOT/data/runtime/pids" "$LIVE_ROOT/data/runtime/logs"
    rm -f "$LIVE_ROOT/data/runtime/.wave.lock" 2>/dev/null || true
    if [ -d "$LIVE_ROOT/data/runtime/.wave.lock" ]; then rm -rf "$LIVE_ROOT/data/runtime/.wave.lock"; fi

    if ! compare_preserved; then
      echo "migrate-live: copy verification failed; live root left for inspection at $LIVE_ROOT (source untouched)" >&2
      exit 1
    fi
  fi

  head_sha="$(git -C "$SOURCE_ROOT" rev-parse HEAD 2>/dev/null || echo unknown)"
  cat >"$LIVE_ROOT/.taotell-live-root" <<EOF
SOURCE_ROOT=$SOURCE_ROOT
DATA_SOURCE=$DATA_SOURCE
GIT_HEAD=$head_sha
MIGRATED_AT=$(date -u +%Y-%m-%dT%H:%M:%SZ)
EOF
  mkdir -p "$LIVE_ROOT/deploy/launchd"
  render_plist "$SOURCE_ROOT/deploy/launchd/com.taotell.wave.plist.template" "$LIVE_ROOT/com.taotell.wave.plist" || exit 1
  write_env_file
  mkdir -p "$(dirname "$LIVE_ROOT_POINTER")"
  printf '%s\n' "$LIVE_ROOT" >"$LIVE_ROOT_POINTER"
  echo "wrote live-root pointer $LIVE_ROOT_POINTER"

  if [ "$INSTALL" = "1" ]; then
    stamp="$(date -u +%Y%m%dT%H%M%SZ)"
    if [ -f "$PLIST_DEST" ]; then
      backup="$PLIST_DEST.pre-migration.$stamp.bak"
      cp "$PLIST_DEST" "$backup"
      printf '%s\n' "$backup" >"$LIVE_ROOT/.launchd-backup"
      echo "backed up existing LaunchAgent to $backup"
    else
      rm -f "$LIVE_ROOT/.launchd-backup"
    fi
    mkdir -p "$(dirname "$PLIST_DEST")"
    cp "$LIVE_ROOT/com.taotell.wave.plist" "$PLIST_DEST"
    if bootstrap_plist; then
      echo "installed and loaded $PLIST_DEST"
    else
      echo "migrate-live: failed to load $PLIST_DEST; restoring previous state" >&2
      if [ -f "$LIVE_ROOT/.launchd-backup" ] && [ -f "$(cat "$LIVE_ROOT/.launchd-backup")" ]; then
        cp "$(cat "$LIVE_ROOT/.launchd-backup")" "$PLIST_DEST"
      else
        rm -f "$PLIST_DEST"
      fi
      bootstrap_plist >/dev/null 2>&1 || true
      exit 1
    fi
  else
    if [ "$reload_existing" = "1" ] && [ -f "$PLIST_DEST" ]; then
      bootstrap_plist || true
      echo "reloaded the existing $PLIST_DEST after refresh"
    fi
    echo "plist rendered at $LIVE_ROOT/com.taotell.wave.plist (not installed; pass --install to load it)"
  fi

  cat <<EOF
migration complete:
  live root : $LIVE_ROOT
  data      : $LIVE_ROOT/data
  next      : scripts/migrate-live.sh verify --live-root "$LIVE_ROOT"
  start     : bash "$LIVE_ROOT/scripts/wave-run.sh" start --data "$LIVE_ROOT/data" --port 8091 --dispute-seconds 7200
  status    : TAOTELL_DATA_DIR="$LIVE_ROOT/data" bash "$SOURCE_ROOT/scripts/wave-status.sh"
  site      : TAOTELL_DATA_DIR="$LIVE_ROOT/data" npm --prefix "$SOURCE_ROOT/site" run build
  rollback  : scripts/migrate-live.sh rollback --live-root "$LIVE_ROOT" --source-root "$SOURCE_ROOT"
EOF
}

do_sync_registry() {
  need_safe_live_root
  check_source
  if [ ! -d "$LIVE_ROOT/data/questions" ]; then
    echo "migrate-live: no live root data at $LIVE_ROOT/data; run migrate first" >&2
    exit 1
  fi
  local before after
  for registry in questions baselines; do
    [ -d "$DATA_SOURCE/$registry" ] || continue
    before="$(dir_file_count "$LIVE_ROOT/data/$registry")"
    copy_tree "$registry" "$DATA_SOURCE/$registry/" "$LIVE_ROOT/data/$registry/" --ignore-existing
    after="$(dir_file_count "$LIVE_ROOT/data/$registry")"
    echo "$registry: $before -> $after files (existing live files kept)"
  done
  echo "registry synced; running miners/validator hot-reload questions on their next tick"
}

do_verify() {
  need_safe_live_root
  local ok=0
  for f in scripts/wave-run.sh scripts/wave-launchd.sh .venv/bin/taotell data/questions data/runtime; do
    if [ ! -e "$LIVE_ROOT/$f" ]; then
      echo "migrate-live: missing $LIVE_ROOT/$f" >&2
      ok=1
    fi
  done
  if [ -f "$LIVE_ROOT/com.taotell.wave.plist" ]; then
    /usr/bin/plutil -lint "$LIVE_ROOT/com.taotell.wave.plist" || ok=1
    if ! grep -q "$LIVE_ROOT/scripts/wave-launchd.sh" "$LIVE_ROOT/com.taotell.wave.plist"; then
      echo "migrate-live: plist does not point at the live-root wave-launchd.sh" >&2
      ok=1
    fi
  else
    echo "migrate-live: missing $LIVE_ROOT/com.taotell.wave.plist" >&2
    ok=1
  fi
  if [ -d "$LIVE_ROOT/data/questions" ]; then
    echo "live questions: $(ls "$LIVE_ROOT/data/questions"/*.json 2>/dev/null | wc -l | tr -d ' ')"
  fi
  echo "records: $(dir_file_count "$LIVE_ROOT/data/records") files, evidence: $(dir_file_count "$LIVE_ROOT/data/evidence") files, snapshots: $(dir_file_count "$LIVE_ROOT/data/snapshots") files"
  [ -f "$LIVE_ROOT/data/journal.jsonl" ] && echo "journal: $(wc -l <"$LIVE_ROOT/data/journal.jsonl" | tr -d ' ') lines"
  if [ -f "$LIVE_ROOT/.venv/bin/python" ] && [ -x "$LIVE_ROOT/.venv/bin/python" ]; then
    (cd "$LIVE_ROOT" && "$LIVE_ROOT/.venv/bin/python" -c 'import taotell, pathlib; print("venv import:", pathlib.Path(taotell.__file__).resolve())') || ok=1
  fi
  echo "--- launchd TCC probe ---"
  tcc_probe || ok=1
  if [ "$ok" -eq 0 ]; then
    echo "migrate-live: verify OK"
  else
    echo "migrate-live: verify FAILED" >&2
  fi
  return "$ok"
}

do_rollback() {
  need_safe_live_root
  check_source
  if [ -f "$LIVE_ROOT/scripts/wave-run.sh" ]; then
    echo "stopping wave in $LIVE_ROOT ..."
    /bin/bash "$LIVE_ROOT/scripts/wave-run.sh" stop --data "$LIVE_ROOT/data" >/dev/null 2>&1 || true
  fi
  echo "unloading $LABEL ..."
  launchctl bootout "gui/$(id -u)/$LABEL" >/dev/null 2>&1 || true
  launchctl unload "$PLIST_DEST" >/dev/null 2>&1 || true
  if [ -f "$LIVE_ROOT_POINTER" ] && [ "$(cat "$LIVE_ROOT_POINTER" 2>/dev/null)" = "$LIVE_ROOT" ]; then
    rm -f "$LIVE_ROOT_POINTER"
    echo "removed live-root pointer $LIVE_ROOT_POINTER (site builds fall back to repo data)"
  fi
  if [ -f "$LIVE_ROOT/.launchd-backup" ]; then
    backup="$(cat "$LIVE_ROOT/.launchd-backup")"
    if [ -f "$backup" ]; then
      cp "$backup" "$PLIST_DEST"
      bootstrap_plist || true
      echo "restored previous LaunchAgent from $backup"
    else
      echo "warning: backup plist $backup is missing; leaving $PLIST_DEST removed" >&2
      rm -f "$PLIST_DEST"
    fi
  else
    rm -f "$PLIST_DEST"
    echo "removed $PLIST_DEST (there was no previous LaunchAgent)"
  fi
  cat <<EOF
rollback complete; live-root data was NOT deleted:
  live data : $LIVE_ROOT/data
  source    : $SOURCE_ROOT ($DATA_SOURCE untouched)
To bring sessions recorded in the live root back into the source tree, stop the
wave first and copy only the append-only state interactively:
  rsync -a --exclude runtime/ "$LIVE_ROOT/data/" "$DATA_SOURCE/"
Keep the live root until the restored tree has been checked, then remove it
manually if no longer needed.
EOF
}

case "$ACTION" in
  plan) do_plan ;;
  migrate) do_migrate ;;
  sync-registry) do_sync_registry ;;
  verify) do_verify ;;
  rollback) do_rollback ;;
esac
