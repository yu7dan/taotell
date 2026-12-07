# Deploying the read-only site

The web surface is plain static files: HTML, one local stylesheet, two inline-SVG
chart helpers, and a frozen JSON API. There is no server-side rendering at request
time, no CDN script, no external font, no analytics, no environment variable and
no secret. That is why it can be deployed to a static host as it is.

The live Python API (`taotell serve`) is a separate, optional entry point. It is
not part of this deployment.

## What gets deployed

`web/` only:

```text
web/
  index.html                 board
  questions/<id>.html        one page per question
  track-record.html
  how-it-works.html
  assets/style.css
  api/                       frozen JSON API (static_api.py)
    README.md
    health.json
    questions.json
    questions/<id>.json
    questions/<id>/consensus.json
    questions/<id>/records.json
    miners/<hotkey>.json
    miners/<hotkey>/calibration.json
```

The files under `web/api/` come from the same dataset and the same router as the
live API (`taotell.api.server.route`), so their envelopes and `data` match a live
response for the same observation instant. They are snapshots: `updated_at` is the
newest record time in the store, not the time of the request.

## Build before deploying

```sh
# Python 3.11+; the site is generated, never edited by hand
.venv/bin/python scripts/build_site.py --data data --out web --static-api
```

`--static-api` is what writes `web/api/`. Without it the pages are still built and
`web/api/` is left untouched. Build from the store you intend to publish; the
committed `web/` on `main` is pinned at `2026-12-06T00:00:00Z` and therefore
shows the honest pre-open state (20 scheduled questions, zero records). Build
without `--now` before a deploy so the lifecycle status follows the clock.

The site is a snapshot, not a live view. During the live waves, rebuild and
redeploy after every settlement (at least daily) so the board, question statuses
and the frozen `web/api/` are current.

For a labelled, non-production build (fixtures, screenshots) add
`--label "SYNTHETIC FIXTURE"`; the banner is part of the page.

## Deploy with Vercel

Production site: <https://taotell-site.vercel.app> — Vercel project
`taotell-site`, the static build of `web/`. `/api/health.json` answers `200` with
the frozen envelope. The deployment at the time of writing is the pre-open
snapshot: 20 questions, zero records, every question `scheduled`.

### Do not deploy from the repository root

`npx vercel --prod` at the repository root does not work for this project:

- `pyproject.toml` makes Vercel treat the repository as a **Python project** and
  select a Python runtime/build instead of serving a static directory.
- Vercel reserves a project-root `api/` directory for serverless **Functions**.
  Pointing a project at `web/` itself (`cd web && npx vercel`) makes
  `web/api/*.json` function candidates instead of static JSON.

The site tree and the Vercel project root must therefore be separated: the
project root holds only `vercel.json` and a `web/` directory, and nothing else.

### The deployment that works

```sh
# 1. build the site you want to publish (from the repository root)
uv run python scripts/build_site.py --data data --out web --static-api

# 2. copy only web/ into a temporary project directory, next to vercel.json
TMP="$(mktemp -d)"
mkdir -p "$TMP/web"
cp -R web/. "$TMP/web/"
cp vercel.json "$TMP/vercel.json"

# 3. deploy from that temporary directory
( cd "$TMP" && npx vercel --prod --yes --name taotell-site )
```

`vercel.json` sets `"outputDirectory": "web"`, so Vercel serves the copied tree
statically: `web/api/*.json` stays static JSON (no Functions), and there is no
`pyproject.toml` in the temporary directory to trigger Python detection. Only
`web/` is uploaded — `data/`, `docs/` and the rest of the repository are never
sent.

The same steps are scripted:

```sh
scripts/deploy-vercel.sh
```

The script uses a global `vercel` when it is installed and falls back to
`npx --yes vercel` otherwise, refuses to run without a logged-in session, copies
only `web/` (never `data/` or `docs/`), deploys to `taotell-site`, and does not
print any token. A `VERCEL_TOKEN` in the environment is used by the CLI as usual
and is never echoed.

The first deploy of a given `--name` is a production deployment; later runs
update it. To roll back, use `vercel rollback taotell-site` (or redeploy an older
build from the Vercel dashboard). Deployment is the maintainer's action: nothing
in this repository runs `vercel` from CI.

## Check before deploying

```sh
# 1. the build is clean
.venv/bin/python scripts/build_site.py --data data --out web --static-api

# 2. the files are self-contained (no external host references)
grep -rInE 'https?://|@import|url\(' web --include='*.html' --include='*.css' || echo "no external resources"

# 3. serve the exact output directory and look at it
.venv/bin/python -m http.server 8000 --directory web
#   /                     board
#   /api/health.json      frozen health envelope
#   /api/questions.json   frozen full list
```

Deployment is the owner's action: nothing in this repository runs `vercel` from
CI or from an agent.

## Not deployed

- `taotell serve` (the live Python API with `?status=` filtering and pagination).
- Miner, validator, settlement and scoring commands — they write to `data/` and
  are run by operators, not by the web host.
- Any write endpoint. v1 has none by design.
