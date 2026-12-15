#!/bin/bash
# Launchd/background entry point for the live wave.
#
# launchd starts this script from the non-TCC live-root (scripts/migrate-live.sh
# prepares that tree). It loads optional environment (proxy URLs and other
# operator settings) from ~/.config/taotell/wave.env, which lives outside the
# repo and is never committed, then execs the normal supervisor. A missing env
# file is fine; the supervisor still starts, but chain/GitHub calls may need the
# proxy variables on this host.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENV_FILE="${TAOTELL_WAVE_ENV:-$HOME/.config/taotell/wave.env}"

if [ -f "$ENV_FILE" ]; then
  set -a
  # shellcheck disable=SC1090
  . "$ENV_FILE"
  set +a
fi

export TAOTELL_DATA_DIR="${TAOTELL_DATA_DIR:-$ROOT/data}"
exec /bin/bash "$ROOT/scripts/wave-run.sh" "$@"
