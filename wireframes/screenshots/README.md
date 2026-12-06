# Screenshots

Captured from the static build with headless Microsoft Edge over the DevTools
protocol on macOS (2026-12-06). Full page height, device scale factor 1.

| file | width | build source |
|---|---|---|
| `board-1280.png` | 1280 | ten v2 question files from branch `mechanism` (`data/questions`), no submissions yet |
| `board-390.png` | 390 | same |
| `question-1280.png` | 1280 | `sn42-uids-450-20261224` from the same set; empty consensus, four rules, timeline |
| `question-390.png` | 390 | same |
| `track-record-1280.png` | 1280 | same set; honest empty state (no settled question) |
| `how-it-works-1280.png` | 1280 | same set; NetUID 674, weights "reveal pending", all seven attack checks `not run` |
| `fixture-settled-question-1280.png` | 1280 | `tests/product` fixture with **`--label "SYNTHETIC FIXTURE"`**; banner visible at the top |
| `fixture-settled-question-390.png` | 390 | same fixture and label |
| `fixture-settled-track-record-1280.png` | 1280 | same fixture and label |

The six question-set images were built without a label because they show real
question files; the three `fixture-*` images carry a visible banner inside the
image, so the synthetic numbers cannot be quoted as subnet data even if the
filename is lost.

## What each source is

- The ten-question screenshots are the real v2 question files that exist on
  branch `mechanism` today. This branch's own `data/` has no question files, so
  the committed `web/` shows the empty state. No commit, reveal, resolution or
  score exists for those ten questions yet; every consensus cell is therefore
  empty by design, not by a rendering bug.
- The `fixture-settled-*` screenshots come from the test fixtures in
  `tests/product/conftest.py` and are built with
  `scripts/build_site.py --label "SYNTHETIC FIXTURE"`. The banner is part of the
  page, not an annotation added afterwards. Fixtures are never placed in `data/`
  and are never served as subnet data.

## No horizontal scrolling

Every page was measured at 1280 px and 390 px with
`document.documentElement.scrollWidth == window.innerWidth` and no element
crossing the right edge. Tables restack into labelled rows below 520 px.

## Reproduce

```sh
# question set (read-only export of the mechanism branch, never into data/)
mkdir -p /tmp/taotell-real-data
git archive origin/mechanism data/questions | tar -x -C /tmp/taotell-real-data --strip-components=1
.venv/bin/python scripts/build_site.py --data /tmp/taotell-real-data --out /tmp/taotell-real-web --now 2026-12-06T00:00:00Z

# settled fixture, labelled so the banner appears in the image
.venv/bin/python -c 'import sys, pathlib; sys.path.insert(0, "tests/product"); import conftest; conftest.build_settled(pathlib.Path("/tmp/taotell-fixture-data"))'
.venv/bin/python scripts/build_site.py --data /tmp/taotell-fixture-data --out /tmp/taotell-fixture-web --now 2026-12-06T00:00:00Z --label "SYNTHETIC FIXTURE"
```

Then open `file:///tmp/taotell-real-web/index.html`, or serve both trees with
`taotell serve --data /tmp/taotell-fixture-data --web /tmp/taotell-fixture-web`, or take
screenshots with a headless browser at the widths above.
