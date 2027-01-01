#!/bin/bash
# Build the site with fresh data and deploy it.
#
#   scripts/portal-publish.sh            build + deploy a preview
#   scripts/portal-publish.sh --prod     build + deploy to production
#   scripts/portal-publish.sh --build    build only (portal/dist), no deploy
#   scripts/portal-publish.sh --data     refresh live data in the last build and redeploy (no rebuild)
#
# The deployment is static files plus the functions in portal/api:
#   public/            the built app, /data/live, /data/replay, /data/evidence.json
#   api/               forecast, subnet, round, badge, mcp
# TT_DATA is the live data directory (the bundle is $TT_DATA/oracle).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORTAL="$ROOT/portal"
TT_DATA="${TT_DATA:-$HOME/Library/Application Support/TaoTell/oracle-s1}"
REPLAY="${TT_REPLAY:-$HOME/Library/Application Support/TaoTell/replay}"
PROJECT="${VERCEL_PROJECT:-taotell-site}"
PY="$ROOT/.venv/bin/python"
TAOTELL="$ROOT/.venv/bin/taotell"
MODE="${1:-preview}"
DATA="$PORTAL/public/data"

cd "$ROOT"
mkdir -p "$DATA"

live() {
  local roles=()
  [ -f "$TT_DATA/roles.json" ] && roles=(--roles "$TT_DATA/roles.json")
  rm -rf "$DATA/live"
  "$TAOTELL" oracle export --data "$TT_DATA" --out "$DATA/live" "${roles[@]}" >/dev/null
  # a second validator's bundle, compared file by file, when one is configured
  local other="${TT_SECOND:-$HOME/Library/Application Support/TaoTell/oracle-s2}" cross
  if [ -f "$other/oracle/config.json" ]; then
    cross="$("$TAOTELL" oracle compare --data "$TT_DATA" --other "$other" 2>/dev/null || true)"
    if [ -n "$cross" ]; then
      printf '%s' "$cross" | "$PY" -c 'import json, sys, time; d = json.load(sys.stdin); d["checked_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()); d["first"] = "operator validator"; d["second"] = "second validator (clean checkout, own data directory)"; print(json.dumps(d, indent=1, sort_keys=True))' > "$DATA/live/crosscheck.json"
    fi
  fi
  if [ -f "$ROOT/scripts/portal-evidence-live.py" ]; then
    "$PY" "$ROOT/scripts/portal-evidence-live.py" "$TT_DATA" "$DATA/live" >/dev/null || true
  fi
}

replay() {
  # the replay only changes when the dataset or the engine does; build it once
  if [ ! -f "$REPLAY/oracle/config.json" ] || [ "${TT_REBUILD_REPLAY:-0}" = "1" ]; then
    rm -rf "$REPLAY"
    "$PY" -m taotell.oracle.backtest --bundle "$REPLAY" >/dev/null
  fi
  rm -rf "$DATA/replay"
  "$TAOTELL" oracle export --data "$REPLAY" --out "$DATA/replay" --now 2026-12-19T19:00:00Z \
    --roles "$PORTAL/roles.json" --no-sections >/dev/null
}

if [ "$MODE" = "--data" ]; then
  [ -d "$PORTAL/dist" ] || { echo "no build yet; run without --data first" >&2; exit 1; }
  live
  rm -rf "$PORTAL/dist/data/live" && cp -R "$DATA/live" "$PORTAL/dist/data/live"
else
  live
  replay
  [ -f "$DATA/evidence.json" ] && [ "${TT_REBUILD_EVIDENCE:-0}" != "1" ] || "$PY" scripts/portal-evidence.py "$DATA/evidence.json" >/dev/null
  # display names from chain identity; a failed read keeps the previous file
  [ -f "$DATA/names.json" ] && [ "${TT_REBUILD_NAMES:-0}" != "1" ] || "$PY" scripts/portal-names.py "$DATA/names.json" >/dev/null 2>&1 || true
  ( cd "$PORTAL" && npm run build >/dev/null )
fi
echo "built $PORTAL/dist ($(du -sh "$PORTAL/dist" | cut -f1))"
[ "$MODE" = "--build" ] && exit 0

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/public"
cp -R "$PORTAL/dist/." "$TMP/public/"
cp -R "$PORTAL/api" "$TMP/api"
cp "$PORTAL/vercel.json" "$TMP/vercel.json"
printf '{ "name": "taotell-site", "private": true, "type": "module" }\n' >"$TMP/package.json"

cd "$TMP"
LOG="${TMPDIR:-/tmp}/taotell-deploy.log"
if [ "$MODE" = "--prod" ] || [ "$MODE" = "--data" ]; then
  vercel deploy --prod --yes --name "$PROJECT" >"$LOG" 2>&1 || { tail -20 "$LOG"; exit 1; }
  GH_BIN="$(command -v gh || ([ -x "$HOME/.local/bin/gh" ] && echo "$HOME/.local/bin/gh") || true)"
  if [ -n "$GH_BIN" ] && [ -f "$DATA/live/bundle.tar.gz" ]; then
    "$GH_BIN" release upload live-bundle "$DATA/live/bundle.tar.gz" --repo yu7dan/taotell --clobber >/dev/null 2>&1 \
      && echo "mirrored  github release live-bundle/bundle.tar.gz" || true
  fi
  if [ -f "$HOME/.config/taotell/telegram.env" ] && [ -f "$ROOT/scripts/telegram-broadcast.py" ]; then
    "$PY" "$ROOT/scripts/telegram-broadcast.py" || true
  fi
else
  vercel deploy --yes --name "$PROJECT" >"$LOG" 2>&1 || { tail -20 "$LOG"; exit 1; }
fi
grep -Eo 'https://[a-z0-9.-]+\.vercel\.app' "$LOG" | sort -u | sed 's/^/deployed  /'
