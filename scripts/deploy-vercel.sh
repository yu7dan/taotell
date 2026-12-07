#!/usr/bin/env bash
# Deploy the static site in web/ to the Vercel project "taotell-site".
#
# Why a temporary directory: running `vercel --prod` at the repository root makes
# Vercel detect a Python project from pyproject.toml, and a project-root `api/`
# directory is read as serverless Functions. This script therefore copies only
# web/ into a temporary directory next to vercel.json ("outputDirectory": "web")
# and deploys from there. data/ and docs/ are never copied or uploaded.
#
# Needs: Node.js with the Vercel CLI (`npm i -g vercel`) and a logged-in session
# (`vercel login`, or VERCEL_TOKEN in the environment — the token is never
# echoed by this script). Run from anywhere; paths are resolved from the script.

set -euo pipefail

PROJECT="taotell-site"
PRODUCTION_URL="https://taotell-site.vercel.app"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SITE="$ROOT/web"
CONFIG="$ROOT/vercel.json"

die() {
    printf 'deploy-vercel: %s\n' "$1" >&2
    exit 1
}

[ -d "$SITE" ] || die "web/ not found at $SITE"
[ -f "$SITE/index.html" ] || die "web/index.html is missing; build first: uv run python scripts/build_site.py --data data --out web --static-api"
[ -f "$SITE/api/health.json" ] || die "web/api/health.json is missing; build with --static-api"
[ -f "$CONFIG" ] || die "vercel.json not found at $CONFIG"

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

TMP="$(mktemp -d)"
cleanup() { rm -rf "$TMP"; }
trap cleanup EXIT INT TERM

# Only the built site goes into the upload directory.
mkdir -p "$TMP/web"
cp -R "$SITE/." "$TMP/web/"
cp "$CONFIG" "$TMP/vercel.json"

printf 'deploying %s (%s files) to Vercel project %s via %s\n' \
    "$SITE" "$(find "$TMP/web" -type f | wc -l | tr -d ' ')" "$PROJECT" "${VERCEL[*]}"
printf 'production URL after deploy: %s\n' "$PRODUCTION_URL"

cd "$TMP"
"${VERCEL[@]}" --prod --yes --name "$PROJECT"
