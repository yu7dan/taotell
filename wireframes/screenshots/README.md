# Screenshots

Captured from the static build with headless Microsoft Edge over the DevTools
protocol on macOS (2026-12-06). Full page height, device scale factor 1.

Two datasets are shown, and the difference matters:

* the **official rounds** — the twenty-four v2 question files committed in
  `data/questions` (ten tournament questions open 2026-12-17, ten open
  2026-12-24, four daily questions open 2026-12-09 and 2026-12-10), with the
  published attack results in `data/attacks/results.json`;
* the **demo dataset** — `data/demo`, one captured live run used to show a settled
  question end to end. Every page carries a `DEMO DATASET` banner;
* the **synthetic fixture** — `tests/product` fixtures, used only to exercise the
  settled-state rendering. Every page carries a `SYNTHETIC FIXTURE` banner.

| file | width | build source |
|---|---|---|
| `board-1280.png` | 1280 | `data` observed at 2026-12-06: two-layer hero, pre-open callout, Commit → Reveal → Settle strip, evidence strip, and 20 `scheduled` tournament questions grouped into two waves |
| `board-390.png` | 390 | same |
| `question-1280.png` | 1280 | wave-2 question `sn58-uids-800-20261231` from `data`; scheduled, pre-open panel instead of an empty number, four rules, timeline |
| `question-390.png` | 390 | same |
| `track-record-1280.png` | 1280 | `data`; *The public scoreboard for TaoTell forecasts.* with the factual empty state naming wave 1's settle date |
| `track-record-390.png` | 390 | same |
| `how-it-works-1280.png` | 1280 | `data` + `data/attacks/results.json`: 6 Pass, 1 Not implemented (collusion), all simulated; weights block 8597956 and evidence run anchor 8599429 |
| `how-it-works-390.png` | 390 | same |
| `demo-board-1280.png` | 1280 | `data/demo`: 1 settled question, 3 bootstrap miners, 40% unweighted median, `DEMO DATASET` banner |
| `demo-board-390.png` | 390 | same |
| `demo-question-1280.png` | 1280 | `data/demo` question page: 40% median, histogram of 3 forecasts, settlement YES (observed 546 UIDs), per-miner Brier |
| `demo-question-390.png` | 390 | same |
| `demo-track-record-1280.png` | 1280 | `data/demo`: calibration and Brier from the one settled question; miners below 5 questions are "not ranked" |
| `demo-track-record-390.png` | 390 | same, the case that used to overflow: the long question id now wraps inside its cell |
| `fixture-settled-question-1280.png` | 1280 | `tests/product` fixture, `SYNTHETIC FIXTURE` banner |
| `fixture-settled-question-390.png` | 390 | same |
| `fixture-settled-track-record-1280.png` | 1280 | same |

## What each source is

- `data/questions` holds twenty real tournament question files in two waves plus
  four daily questions, all still stored
  as `status: draft`; the board derives `scheduled` from the clock and groups the
  rows into `Wave 1 opens 2026-12-17T00:00Z · 10 questions · settles 2026-12-24 ·
  2 later on 2026-12-25` and `Wave 2 opens 2026-12-24T00:00Z · 10 questions ·
  settles 2026-12-31 · 2 later on 2027-01-01`. Every consensus cell is empty. That
  is the honest state: no commit, reveal, resolution or score exists for either
  wave yet. `data/demo` is the one place a full lifecycle exists.
- The demo dataset is a captured live run (`data/demo/records`, `resolutions`,
  `scores`, snapshot and journal), not synthetic Brier numbers: three bootstrap
  miners submitted 20/40/60% with zero stake, so the mechanism publishes an
  *unweighted* median of 40%, and the outcome was YES at 546 registered UIDs.
  The banner says "not production subnet data" because it is one demo run, not the
  subnet's record.
- Consensus numbers come from `taotell.mechanism.aggregate.consensus` through the
  adapter in `src/taotell/api/consensus.py`; the board, the question page and
  `/questions/<id>/consensus` all read the same view.
- Attack statuses come from `data/attacks/results.json`: honest, lazy, copy, stale,
  noise and sybil Pass; collusion is Not implemented. All seven are marked
  simulated (synthetic keys and rounds).
- The synthetic fixture screenshots come from `tests/product/conftest.py` and are
  built with `--label "SYNTHETIC FIXTURE"`. Fixtures are never placed in `data/`.

## No horizontal scrolling

Every page was measured at 1280 px and 390 px with
`document.documentElement.scrollWidth == window.innerWidth`, no element crossing
the right edge, and no `overflow: hidden` element clipping its content. Below
720 px the board rows become stacked cards (title, then consensus and state) and
the wave headers wrap; below 520 px tables restack into labelled rows. Long
question ids wrap inside their cell. The design system and the full measurement
table are in [`docs/site-design.md`](../../docs/site-design.md).

The 390 px demo track record used to fail this gate: the 43-character question id
inherited `white-space: nowrap` from `td code` and pushed
`document.documentElement.scrollWidth` to 441 px against a 390 px viewport. Table
cells now wrap (`overflow-wrap: anywhere`, `word-break: break-word`,
`min-width: 0`) and only the short hotkey keeps `code.hotkey` on one line; the
page now measures 390 / 390 and 1280 / 1280 with no clipped element, and
`demo-track-record-390.png` is that measurement's picture.

## Reproduce

```sh
# official wave (the committed site and its frozen API)
.venv/bin/python scripts/build_site.py --data data --out web --now 2026-12-06T00:00:00Z --static-api

# demo dataset, labelled so the banner is part of the page
.venv/bin/python scripts/build_site.py --data data/demo --out /tmp/demo-web --now 2026-12-06T02:00:00Z --label "DEMO DATASET"

# synthetic fixture, labelled
.venv/bin/python -c 'import sys, pathlib; sys.path.insert(0, "tests/product"); import conftest; conftest.build_settled(pathlib.Path("/tmp/taotell-fixture-data"))'
.venv/bin/python scripts/build_site.py --data /tmp/taotell-fixture-data --out /tmp/taotell-fixture-web --now 2026-12-19T13:00:00Z --label "SYNTHETIC FIXTURE"
```

Then open `file:///` on `web/index.html` or `/tmp/demo-web/index.html`, or serve
them with `taotell serve --data data --web web`, or take screenshots with a
headless browser at the widths above.
