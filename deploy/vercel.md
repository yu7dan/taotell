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

From the repository root, with the owner's account:

```sh
npx vercel          # preview deployment
npx vercel --prod   # production
```

`vercel.json` at the repository root sets `"outputDirectory": "web"`, so Vercel
publishes exactly that directory and nothing else. There is no build step on
Vercel: the site must already be built locally (Vercel's build image is not used
for Python here).

Zero-config alternative, if the config file gets in the way:

```sh
cd web && npx vercel --prod
```

Static hosting cannot evaluate query strings: `api/questions.json` and the
`records` files contain every row and `next_cursor` is always `null`. If you need
`?status=`, `?limit=` or `?cursor=`, use the live API instead:

```sh
.venv/bin/taotell serve --data data --web web --port 8080
# GET /questions?status=open is only available here
```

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
