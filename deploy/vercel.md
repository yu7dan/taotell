# Deploying the read-only site

The web surface is a Next.js App Router site built with `output: "export"`: the
build produces plain HTML, CSS, JS and JSON in `site/out`. There is no
server-side rendering at request time, no CDN script, no external font, no
analytics, no environment variable and no secret. That is why it can be deployed
to a static host as it is.

The live Python API (`taotell serve`) is a separate, optional entry point. It is
not part of this deployment.

## What gets deployed

`site/out/` only:

```text
site/out/
  index.html                     front door
  board.html                     board
  questions/<id>.html            one page per question
  track-record.html
  how-it-works.html
  docs.html, docs/...            the documentation set
  about.html, evidence.html, ...
  assets/logo.png, logo.svg      same public paths as the old site
  api/health.json                frozen JSON API (the only API file served)
  sitemap.xml, robots.txt
  _next/                         the app's own CSS and JS chunks
```

The app reads the JSON the Python exporter writes (`build/*.json`); it never
fetches data at page load. `build/api/health.json` is written by the same router
as the live API (`taotell.api.server.route("/health")`) and copied to
`site/out/api/health.json` after the Next build, so the deployed file has the
same envelope as `taotell serve /health` and the old `web/api/health.json`:

```json
{"ok": true, "data": {"status": "ok", "questions": 30, "records": 84, "settled": 6, "scored_questions": 4, "miners": 6, "skipped_files": 0, "updated_at": null}, "updated_at": null, "next_cursor": null}
```

Here `settled` counts every finalized resolution (including zero-forecast rounds)
and `scored_questions` counts the settled subset that actually has scored
forecasts; `scores.json` carries the same two fields (`settled_questions` and
`scored_questions`) and its `per_question` / `cumulative` arrays only contain
scored questions.

It is a snapshot: `updated_at` is the newest record time in the store, not the
time of the request.

## Build before deploying

```sh
# Node.js 20.9+; the data export needs Python 3.11+ (usually via uv)
cd site
npm install
npm run build          # export:data -> next build -> export:api -> site/out
```

`npm run export:data` runs `scripts/build_site.py --data ../data --out ../build
--format json` (or the migrated live-root data when `TAOTELL_DATA_DIR` / the
`~/.config/taotell/live-root` pointer exists). That export is the publish contract and is deterministic for a
given store and clock; `--now` pins the observation instant for a reproducible
build. Without `--now`, `status.json` and every page footer carry the **real
build time** — a production build must not reuse the old pinned
`2026-12-06T00:00:00Z` value (the check script rejects it).

`scripts/deploy-vercel.sh` sources `~/.config/taotell/wave.env` (proxy and
`TAOTELL_DATA_DIR`) or follows the live-root pointer, builds from the live
store, runs `npm test` (`check-build.mjs` + unit tests) against the **fresh**
build before uploading, and refuses to deploy if those checks fail.

`npm run build` then renders the pages and runs `scripts/export-api.mjs`, which
copies the frozen `build/api/health.json` to `site/out/api/health.json`. The
build fails if the file is missing rather than inventing a counts payload.

The site is a snapshot, not a live view. During the live waves, rebuild and
redeploy after every settlement (at least daily) so the board, question statuses
and the frozen API are current.

For a labelled, non-production build (fixtures, screenshots) set
`TAOTELL_LABEL="SYNTHETIC FIXTURE"`; the banner is part of the page.

## URLs, clean URLs and old links

`vercel.json` sets `"cleanUrls": true` and `"outputDirectory": "out"`, so the
static files are served at extensionless URLs. The old site's URLs were `.html`
files; they redirect permanently so links from the HackQuest draft and any
shared URL keep working:

| old URL | redirects to |
| --- | --- |
| `/index.html` | `/` |
| `/questions/<id>.html` | `/questions/<id>` |
| `/track-record.html` | `/track-record` |
| `/how-it-works.html` | `/how-it-works` |

`/assets/logo.png` stays at the same path, so old pages, favicons and shared
images do not break.

## Deploy with Vercel

Production site: <https://taotell-site.vercel.app> — Vercel project
`taotell-site`, the static build of `site/out`.

### Do not deploy from the repository root

`npx vercel --prod` at the repository root does not work for this project:

- `pyproject.toml` makes Vercel treat the repository as a **Python project** and
  select a Python runtime/build instead of serving a static directory.
- Vercel reserves a project-root `api/` directory for serverless **Functions**.
  Pointing a project at `site/out` itself makes `api/health.json` a function
  candidate instead of static JSON.

The site tree and the Vercel project root must therefore be separated: the
project root holds only `vercel.json` and an `out/` directory, and nothing else.

### The deployment that works

```sh
# 1. build the site you want to publish
( cd site && npm run build )

# 2. copy only site/out into a temporary project directory, next to vercel.json
TMP="$(mktemp -d)"
mkdir -p "$TMP/out"
cp -R site/out/. "$TMP/out/"
cp vercel.json "$TMP/vercel.json"

# 3. deploy from that temporary directory
( cd "$TMP" && npx vercel --prod --yes --name taotell-site )
```

`vercel.json` sets `"outputDirectory": "out"`, so Vercel serves the copied tree
statically: `out/api/health.json` stays static JSON (no Functions), and there is
no `pyproject.toml` in the temporary directory to trigger Python detection. Only
`site/out/` is uploaded — `data/`, `docs/`, the repository and the `site/`
sources are never sent.

The same steps are scripted:

```sh
scripts/deploy-vercel.sh
```

The script builds `site/`, refuses to run without a logged-in session, uses a
global `vercel` when it is installed and falls back to `npx --yes vercel`
otherwise, copies only `site/out/` (never `data/` or `docs/`), deploys to
`taotell-site`, verifies that `index.html`, `api/health.json`, `assets/logo.png`
and `sitemap.xml` are in the export, and does not print any token. A
`VERCEL_TOKEN` in the environment is used by the CLI as usual and is never
echoed.

The first deploy of a given `--name` is a production deployment; later runs
update it.

### Rollback

Every deploy records its deployment id/URL. To promote an earlier production
build back:

```sh
vercel promote <deployment-url-or-id> --yes
# or, without an argument, restore the deployment production used before:
vercel rollback --yes
```

Deployment is the maintainer's action: nothing in this repository runs `vercel`
from CI.

## Check before deploying

```sh
# 1. Python: the data contract and the full suite
uv run pytest -q
uv run ruff check src tests scripts

# 2. the site builds and the pages match the data
( cd site && npm run build )
( cd site && npm test && npm run typecheck )

# 3. serve the exact output directory and look at it
cd site && npx serve out
#   /                     front door
#   /board                board
#   /api/health.json      frozen health envelope
#   /assets/logo.png      the logo at its old path
```

The check script asserts that every page carries the build stamp, that
`out/api/health.json` exists with the documented fields, that every internal
link resolves to a built page or a real asset, and that the build is not the old
pinned `2026-12-06` snapshot.

Deployment is the owner's action: nothing in this repository runs `vercel` from
CI or from an agent.

## Not deployed

- `taotell serve` (the live Python API with `?status=` filtering and pagination).
- Miner, validator, settlement and scoring commands — they write to `data/` and
  are run by operators, not by the web host.
- Any write endpoint. v1 has none by design.
