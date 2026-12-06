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

## Pages

| file | content |
|---|---|
| `index.html` | Board: title, category, close time, consensus, participants, status |
| `questions/<id>.html` | One question: large consensus, histogram, four frozen rules, void conditions, timeline, settlement record, per-miner score |
| `track-record.html` | Calibration, Brier per settled question, hit rate by category, miner leaderboard |
| `how-it-works.html` | Four steps, seven attack checks with honest status, runtime facts, read-only API list |
| `assets/style.css` | The only stylesheet; responsive down to 390 px with no horizontal scroll |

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

These pages were built from this branch's `data/`, which contains no question
files yet, so the board shows the empty state ("No questions yet") instead of
invented questions or probabilities. Rebuild after the mechanism workstream
lands question, commit/reveal, resolution and score records; nothing in this
directory is data, and nothing here needs to be preserved.

Screenshots of the same build script run against real question files (and
against labelled test fixtures for the settled state) are in
`wireframes/screenshots/`.
