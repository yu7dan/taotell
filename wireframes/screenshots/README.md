# Screenshots

Captured from the static build with headless Microsoft Edge over the DevTools
protocol on macOS (2026-12-06). Full page height, device scale factor 1.

| file | width | build source |
|---|---|---|
| `board-1280.png` | 1280 | the ten wave-1 question files from the mechanism worktree (`data/questions`, incl. `sn58-uids-600`), observed at 2026-12-06 → 10 `scheduled`, wave banner visible |
| `board-390.png` | 390 | same |
| `question-1280.png` | 1280 | `sn58-uids-600-20261224` from the same set; scheduled, empty consensus, four rules, timeline |
| `question-390.png` | 390 | same |
| `track-record-1280.png` | 1280 | same set; honest empty state (no settled question) |
| `how-it-works-1280.png` | 1280 | same set plus `data/attacks/results.json`; the seven checks show their published statuses (Pass ×5, Not implemented, Pending core fix), all marked simulated |
| `fixture-settled-question-1280.png` | 1280 | `tests/product` fixture with **`--label "SYNTHETIC FIXTURE"`**; banner visible at the top |
| `fixture-settled-question-390.png` | 390 | same fixture and label |
| `fixture-settled-track-record-1280.png` | 1280 | same fixture and label |

The six question-set images were built without a label because they show real
question files and real attack results; the three `fixture-*` images carry a
visible banner inside the image, so synthetic numbers cannot be quoted as subnet
data even if the filename is lost.

## What each source is

- The ten-question screenshots are the real v2 question files from the mechanism
  worktree. This branch's own `data/` has no question files yet, so the committed
  `web/` shows the empty state and no wave banner. No commit, reveal, resolution
  or score exists for those ten questions yet: every row is `scheduled` (the
  file says `draft`, which is a registry state, not a lifecycle position) and
  every consensus cell is empty by design.
- The board's wave line is derived from the question files: earliest `opens_at`,
  question count, the first settle date, and any later settle dates (the two
  price questions resolve on 2026-12-25; the other eight on 2026-12-24).
- Attack statuses come from `data/attacks/results.json` (mechanism-owned). With
  no such file the page shows all seven checks as `not run`, which is what the
  committed `web/` does.
- The `fixture-settled-*` screenshots come from the test fixtures in
  `tests/product/conftest.py` and are built with
  `scripts/build_site.py --label "SYNTHETIC FIXTURE"`. The banner is part of the
  page, not an annotation added afterwards. Fixtures are never placed in `data/`
  and are never served as subnet data.

## No horizontal scrolling

Every page was measured at 1280 px and 390 px with
`document.documentElement.scrollWidth == window.innerWidth`, no element crossing
the right edge, and no `overflow: hidden` element clipping its content (the
board's status column was widened so `Opens 2026-12-17T00:00Z` fits). Tables
restack into labelled rows below 520 px.

## Reproduce

```sh
# question set + attack results (read-only export of the mechanism worktree)
mkdir -p /tmp/taotell-wave1/data
cp -R ../taotell-mechanism/data/questions /tmp/taotell-wave1/data/
cp -R ../taotell-mechanism/data/attacks /tmp/taotell-wave1/data/
.venv/bin/python scripts/build_site.py --data /tmp/taotell-wave1/data --out /tmp/taotell-wave1-web --now 2026-12-06T00:00:00Z

# settled fixture, labelled so the banner appears in the image
.venv/bin/python -c 'import sys, pathlib; sys.path.insert(0, "tests/product"); import conftest; conftest.build_settled(pathlib.Path("/tmp/taotell-fixture-data"))'
.venv/bin/python scripts/build_site.py --data /tmp/taotell-fixture-data --out /tmp/taotell-fixture-web --now 2026-12-19T13:00:00Z --label "SYNTHETIC FIXTURE"
```

Then open `file:///tmp/taotell-wave1-web/index.html`, or serve both trees with
`taotell serve --data /tmp/taotell-wave1/data --web /tmp/taotell-wave1-web`, or take
screenshots with a headless browser at the widths above.
