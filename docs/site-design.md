# Site design

The site is the read-only window into the subnet, not the subnet itself. This note
records the design system, the pre-open states, the logo and the measurements the
page must keep passing. It is intentionally short: one page, no component library,
no client script.

## Principles

1. **Honest first.** Every number comes from the record store; a scheduled
   question shows *Scheduled* and *pre-open*, never a placeholder probability or a
   fake countdown. There is no "live", "safer" or "adopted" claim anywhere.
2. **Plain title, then the next action.** Every page opens with a two-layer hero:
   the `<h1>` says what the page is in one line, the subhead explains it in plain
   language. The board's hero is *The open forecast record for Bittensor.* over
   "Miners submit one probability per question. The subnet settles against pinned
   chain data or a named exchange candle. The board is read-only."; the precise
   mechanism sentences stay in the How it works body, not in the headline.
3. **No dependencies.** No CDN, no web font, no analytics, no JavaScript: HTML,
   one local stylesheet, inline SVG charts and one SVG logo. The deployed site is
   a static directory.
4. **Quiet chrome.** 1 px borders, a 10 px radius, no shadows. Colour is spent on
   category chips and status pills, not on decoration.

## Tokens

| token | value | used for |
|---|---|---|
| `--bg` / `--fg` | `#fbfbf9` / `#161614` | page background, body text (17.5:1) |
| `--muted` | `#5f5f58` | secondary text (5.9:1 on `--bg`) |
| `--line` / `--line-strong` | `#e3e3dd` / `#cfcfc7` | borders, empty-state dashes |
| `--accent` | `#1f5fbf` | links, primary button, scheduled state (5.7:1 on white) |
| `--good` / `--bad` / `--warn` | `#0b6b4a` / `#a8281c` / `#7a5200` | pass, fail/void, pending |
| `--text-xs … --text-2xl` | 11.5 / 12.5 / 15 / 16 / 20 / 22 px | one size per role |
| `--hero` | `clamp(26px, 2.9vw, 32px)` | the page's single `<h1>` |
| `--s1 … --s7` | 4 / 8 / 12 / 16 / 24 / 32 / 48 px | spacing; no ad-hoc margins |

Body copy is 15 px / 1.55. Card padding is 16 px, card gap 16 px, section gap 32 px.
Focus rings are always visible: `:focus-visible` gets a 2 px accent outline with
2 px offset.

## Components

- **Header** — logo mark (`assets/logo.svg`, 28 px) + wordmark, three tabs, a
  `testnet · NetUID 674` badge; wraps at 390 px without squeezing the tabs.
- **Hero** — `<h1>` page title plus a two-line plain-language subhead, then the
  pre-open callout.
- **Callout** — the next real event, derived from the question data:
  `Pre-open · Next: wave 1 opens 17 Dec 2026, 00:00 UTC · 10 questions`, with one
  sub-line for the things a reader needs before wave 1:
  `first scores 24–25 Dec 2026 · miners submit with the CLI · the web is
  read-only`. When the wave is open it says `Wave open · Open now: wave 1 · … ·
  settles …`; when every wave has passed it says `Settled`. No countdown, no
  guessed date.
- **Flow strip** — Commit → Reveal → Settle & score, three links into the
  `#mechanism` section of How it works.
- **Times** — every timestamp a reader sees is human text (`17 Dec 2026, 00:00
  UTC`; chips use `17 Dec, 00:00 UTC`) wrapped in
  `<time datetime="2026-12-17T00:00Z" title="2026-12-17T00:00Z">`, so the exact
  value stays copyable. Storage, the JSON API and the settlement-rules prose keep
  RFC3339 — only the display layer is humanised.
- **Stats** — Scheduled / Open / Locked / Settled / Miners / Forecasts, straight
  from the dataset.
- **Wave groups** — one section per group, in exporter order: one per tournament
  `opens_at` value and one per daily UTC opening date, labelled `Daily · 9 Dec
  2026`. The header carries the count, opening time, settle date and any later
  settle date:
  `Wave 1 · 10 questions · opens 2026-12-17T00:00Z · settles 2026-12-24 · 2 later on 2026-12-25`.
  Rows carry only category chip, title, close time, consensus and state, so the
  opening time is not repeated on every row.
- **Category chips** — one tinted class per category, dark text on a light tint:
  `cat-growth`, `cat-emission`, `cat-concentration`, `cat-validators`, `cat-price`.
- **Status pills** — `Scheduled`, `Open`, `Locked`, `Resolving`, `Resolved`,
  `Void`, `Awaiting`.
- **Empty consensus cells** — a scheduled question with no forecasts shows `—`
  labelled `no forecasts yet`, not an unlabelled gap; the state pill beside it
  still says `Scheduled`.
- **Pre-open panels** — where a settled question would show a probability, a
  scheduled one explains what happens next: commit window, reveal deadline, first
  settlement date (from `resolves_at`), the exact CLI command and a link to the
  mechanism. No empty big number, no black bar.
- **Evidence strip** — five compact cards on the board, not only in the footer:
  `Testnet NetUID 674`, `G1 on-chain` (weights block), `G2 six questions · 18
  scores`, `Attacks 7 pass` (detail: collusion exact-vector clone cap only,
  near-clone detection not implemented), and `Read-only · no wallet, no funds,
  no order book`. The NetUID/G1/G2/attacks cards link to the
  published evidence files in the repository; the counts come from `facts.py`
  (NetUID, G2 run) and `data/attacks/results.json` (attack statuses). A store
  without published attack results says `Attacks 0 pass · checks not run`.

## Pre-open and empty states

The shipped build is the pre-open state: **24 questions (twenty tournament, four
daily), all `scheduled`, 0 records, 0 miners**. The board therefore shows the
round headers and a single state pill per row (the consensus cell is just `—`; the status word is not repeated next
to it), the track record opens with *The public scoreboard for TaoTell forecasts.*
and the factual empty state "No settled questions yet — the next settlement is 9
Dec. Calibration, Brier and hit rate will appear here from signed records.", and each
question page shows the pre-open panel. If `data/questions` is empty the board
renders a pre-open card (what happens next, how miners commit with the CLI, how a
question settles) with the How it works / GitHub / Evidence links — never a fake
example question.

## Logo

- Source: `src/taotell/api/assets/logo.svg` — 64 × 64 viewBox, rounded square in
  `#1f5fbf`, a 45° calibration line and a probability point. No text, no gradient.
- Raster: `src/taotell/api/assets/logo.png` — 512 × 512, transparent background,
  generated from the same SVG.
- `scripts/build_site.py` copies both into `web/assets/`, where the pages load them:
  - header mark: `<img class="brand-mark" src="assets/logo.svg" width="28" height="28">`
  - favicon: `<link rel="icon" type="image/svg+xml" href="assets/logo.svg">` plus a
    512 px PNG fallback.
- Legibility was checked at 32 px (the shape keeps its line and point).
- HackQuest logo URL after the next deploy:
  `https://taotell-site.vercel.app/assets/logo.png` (512 × 512 PNG).

## Responsive gate

Measured with headless Edge over CDP on the built site; every page must report
`document.documentElement.scrollWidth == window.innerWidth`, no element past the
right edge and no `overflow: hidden` element clipping content:

| page | 1280 | 390 |
|---|---|---|
| board | 1280 / 1280 | 390 / 390 |
| question (wave 2, pre-open) | 1280 / 1280 | 390 / 390 |
| track record | 1280 / 1280 | 390 / 390 |
| how it works | 1280 / 1280 | 390 / 390 |
| demo board / track record / question | pass | pass |
| fixture settled question / track record | pass | pass |

Below 720 px the header becomes two rows (logo + badge on the first, three equal
tabs on the second), the stats are a 3 × 2 grid (no lone wrapped value), the
evidence strip is two cards per row with the odd last card spanning the width, and
the board rows become stacked cards: title full width, then the consensus and
state on one line. Tables restack into labelled rows below 520 px.
Long question ids wrap inside their cell (`overflow-wrap: anywhere`), which keeps
the 390 px gate green.

## Rebuild

```sh
uv run python scripts/build_site.py --data data --out web --now "$(date -u +%Y-%m-%dT%H:%M:%SZ)" --static-api
```

The `--now` stamp keeps the lifecycle states consistent with the build instant;
without `--static-api` the frozen JSON under `web/api/` is left untouched. The
demo and fixture captures in `wireframes/screenshots/` are built the same way with
`--label "DEMO DATASET"` / `--label "SYNTHETIC FIXTURE"`.
