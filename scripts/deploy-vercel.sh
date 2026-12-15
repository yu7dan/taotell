#!/usr/bin/env bash
# Build the Next.js site in site/ and deploy the static export to the Vercel
# project "taotell-site".
#
# Why a temporary directory: running `vercel --prod` at the repository root makes
# Vercel detect a Python project from pyproject.toml, and a project-root `api/`
# directory is read as serverless Functions. This script therefore copies only
# site/out into a temporary directory next to vercel.json ("outputDirectory":
# "out") and deploys from there. data/, docs/, the repository and site/ itself
# are never uploaded.
#
# Needs: Node.js and npm (the build), plus the Vercel CLI (`npm i -g vercel`) and
# a logged-in session (`vercel login`, or VERCEL_TOKEN in the environment — the
# token is never echoed by this script). Run from anywhere; paths are resolved
# from the script.

set -euo pipefail

PROJECT="taotell-site"
PRODUCTION_URL="https://taotell-site.vercel.app"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SITE="${TAOTELL_SITE_DIR:-$ROOT/site}"
OUT="${TAOTELL_OUT_DIR:-$SITE/out}"
CONFIG="${TAOTELL_VERCEL_CONFIG:-$ROOT/vercel.json}"

# The live runtime may have been migrated to a macOS non-TCC live-root
# (~/Library/Application Support/TaoTell/live/data); repo data/ is then an old
# copy. Source the same env file the launchd wave uses and, if it does not name
# TAOTELL_DATA_DIR, follow ~/.config/taotell/live-root so the daily rebuild
# always renders the live store (settlements, daily commits, health.json).
WAVE_ENV="${TAOTELL_WAVE_ENV:-$HOME/.config/taotell/wave.env}"
if [ -f "$WAVE_ENV" ]; then
    set +u
    # shellcheck disable=SC1090
    . "$WAVE_ENV"
    set -u
fi
if [ -z "${TAOTELL_DATA_DIR:-}" ] && [ -f "$HOME/.config/taotell/live-root" ]; then
    live_root="$(cat "$HOME/.config/taotell/live-root" 2>/dev/null || true)"
    if [ -n "$live_root" ] && [ -d "$live_root/data/questions" ]; then
        TAOTELL_DATA_DIR="$live_root/data"
    fi
fi
if [ -z "${TAOTELL_DATA_DIR:-}" ] && [ -d "$HOME/Library/Application Support/TaoTell/live/data/questions" ]; then
    TAOTELL_DATA_DIR="$HOME/Library/Application Support/TaoTell/live/data"
fi
TAOTELL_DATA_DIR="${TAOTELL_DATA_DIR:-$ROOT/data}"
if [ ! -d "$TAOTELL_DATA_DIR/questions" ]; then
    printf 'deploy-vercel: data dir %s has no questions/ (set TAOTELL_DATA_DIR)\n' "$TAOTELL_DATA_DIR" >&2
    exit 1
fi
export TAOTELL_DATA_DIR

die() {
    printf 'deploy-vercel: %s\n' "$1" >&2
    exit 1
}

[ -d "$SITE" ] || die "site/ not found at $SITE"
[ -f "$SITE/package.json" ] || die "site/package.json is missing"
[ -f "$CONFIG" ] || die "vercel.json not found at $CONFIG"
command -v npm >/dev/null 2>&1 || die "npm not found; install Node.js first"

if command -v vercel >/dev/null 2>&1; then
    VERCEL=(vercel)
elif command -v npx >/dev/null 2>&1; then
    VERCEL=(npx --yes vercel)
else
    die "Vercel CLI not found; install it with 'npm i -g vercel' (or install Node.js for npx)"
fi
if ! "${VERCEL[@]}" whoami >/dev/null 2>&1; then
    die "not logged in to Vercel; run 'vercel login' (or export VERCEL_TOKEN) first"
fi

# The Python exporter writes build/*.json and build/api/health.json first;
# `npm run build` then renders site/out. The build stamp is the real build time
# (TAOTELL_NOW is only for a deliberately reproducible build).
printf 'building %s with data %s ...\n' "$SITE" "$TAOTELL_DATA_DIR"
( cd "$SITE" && npm run build )

[ -f "$OUT/index.html" ] || die "site/out/index.html is missing after the build"
[ -f "$OUT/api/health.json" ] || die "site/out/api/health.json is missing; check the export:api step"
[ -f "$OUT/assets/logo.png" ] || die "site/out/assets/logo.png is missing; the logo path must not change"
[ -f "$OUT/sitemap.xml" ] || die "site/out/sitemap.xml is missing after the build"

# Validate the fresh build (counts, health.json, page/JSON agreement, unit
# checks) BEFORE uploading: an old out/ passing earlier tests does not prove
# the new export from live data is consistent.
printf 'checking the fresh build ...\n'
( cd "$SITE" && npm test ) || die "fresh build failed its checks; not deploying"

TMP="$(mktemp -d)"
cleanup() { rm -rf "$TMP"; }
trap cleanup EXIT INT TERM

# Only the built site goes into the upload directory. The Vercel project root is
# the temporary directory: vercel.json plus out/, nothing else.
mkdir -p "$TMP/out"
cp -R "$OUT/." "$TMP/out/"
cp "$CONFIG" "$TMP/vercel.json"

printf 'deploying %s (%s files) to Vercel project %s via %s\n' \
    "$OUT" "$(find "$TMP/out" -type f | wc -l | tr -d ' ')" "$PROJECT" "${VERCEL[*]}"
printf 'production URL after deploy: %s\n' "$PRODUCTION_URL"

cd "$TMP"
"${VERCEL[@]}" --prod --yes --name "$PROJECT"
