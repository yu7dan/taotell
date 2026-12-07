# web/ — generated read-only site

Do not edit these files by hand. They are the output of `scripts/build_site.py`,
built from the JSON record store in `data/`. Same data as the JSON API in
`src/taotell/api/`, so a page can never disagree with an endpoint.

## Build and run

```sh
# build from the record store
.venv/bin/python scripts/build_site.py --data data --out web

# serve the JSON API and the built site on one port (console script from `uv pip install -e .`)
.venv/bin/taotell serve --data data --web web --port 8080

# or without installing the package
PYTHONPATH=src .venv/bin/python -m taotell.api --data data --web web --port 8080
```

Both `/questions/<id>` (JSON) and `/questions/<id>.html` (the built page) work on
that port: a generated page is served from `web/` first, the API only answers
paths without `.html`. The static pages also open directly from `file://`; there
is no CDN, no web font, and no client-side data fetch.

## Static API

```sh
.venv/bin/python scripts/build_site.py --data data --out web --static-api
```

`--static-api` additionally writes the read-only API as frozen JSON under
`web/api/`, using the same dataset and the same router as `taotell serve`
(`taotell.api.server.route`), so the envelopes and `data` match a live response
for the same observation instant:

| file | live equivalent |
|---|---|
| `api/health.json` | `GET /health` |
| `api/questions.json` | `GET /questions` (complete list) |
| `api/questions/<id>.json` | `GET /questions/<id>` |
| `api/questions/<id>/consensus.json` | `GET /questions/<id>/consensus` |
| `api/questions/<id>/records.json` | `GET /questions/<id>/records` (complete list) |
| `api/miners/<hotkey>.json` | `GET /miners/<hotkey>` |
| `api/miners/<hotkey>/calibration.json` | `GET /miners/<hotkey>/calibration` |

A static host cannot evaluate query strings, so these files are complete and
`next_cursor` is always `null`; `?status=`, `?limit=` and `?cursor=` need the live
server. Stale snapshots (a question or miner that disappeared) are deleted on the
next `--static-api` build. `api/README.md` repeats this next to the files.

## Deploying (Vercel)

Production: <https://taotell-site.vercel.app> (Vercel project `taotell-site`);
`/api/health.json` answers `200` with this frozen envelope.

`web/` is pure static: HTML, one local stylesheet, inline SVG and the frozen JSON
above. No CDN script, no external font, no analytics, no environment variable, no
secret.

Deploy from a temporary directory that contains `web/` plus `vercel.json`, not
from the repository root: `pyproject.toml` makes Vercel detect a Python project,
and a project-root `api/` directory is interpreted as serverless Functions
instead of static JSON.

```sh
scripts/deploy-vercel.sh        # copies only web/, deploys to taotell-site
```

The manual steps, the reasons, the pre-deploy checks and what is *not* deployed
(the live Python API) are in [`deploy/vercel.md`](../deploy/vercel.md).

## Pages

| file | content |
|---|---|
| `index.html` | Board: title, category, close time, consensus, participants, status |
| `questions/<id>.html` | One question: large consensus, histogram, four frozen rules, void conditions, timeline, settlement record, per-miner score |
| `track-record.html` | Calibration, Brier per settled question, hit rate by category, miner leaderboard |
| `how-it-works.html` | Four steps, seven attack checks with honest status, runtime facts, read-only API list |
| `assets/style.css` | The only stylesheet; responsive down to 390 px with no horizontal scroll |
| `assets/logo.svg`, `assets/logo.png` | The mark: header wordmark (28 px) and favicon; the 512 × 512 PNG is the HackQuest logo |

Every page has one `<h1>` and a `<main>` landmark; the leading sentence of the
board, track record and mechanism pages is that `<h1>`.

## Labelled builds

```sh
.venv/bin/python scripts/build_site.py --data /tmp/fixture-data --out /tmp/fixture-web \
  --label "SYNTHETIC FIXTURE"
```

`--label` puts a visible banner above the header on every page. Use it for any
build from synthetic or fixture records so a screenshot carries its own warning.
Normal builds emit no banner.

## State of the committed copy

Built from the committed `data/` after the mechanism merge:

```sh
.venv/bin/python scripts/build_site.py --data data --out web --now 2026-12-06T00:00:00Z --static-api
```

`data/questions` holds the twenty official questions in two waves (ten open
2026-12-17, ten open 2026-12-24) and `data/attacks/results.json` holds the seven
published attack checks. There are no commit, reveal, resolution or score records
for either wave yet, so every question shows as `scheduled` / `Opens <its wave>`,
every consensus cell is empty, the board shows `Scheduled 20` with one line per
wave, the track record says "No settled questions yet", and `web/api/` contains
62 frozen JSON files (health, questions, twenty question detail/consensus/records
triples; no miners yet). That is the honest state, not a rendering failure.

`data/demo` holds one captured settled run; screenshots of it (banner:
`DEMO DATASET`) and of labelled test fixtures are in `wireframes/screenshots/`.
Nothing in this directory is data, and nothing here needs to be preserved.
