# Docs shell restored; record claim breathing room; REVEALED stamp inside the card

Follow-up on `reviews/008-nav-tabs-beats.md`, same branch, local preview only.
The build is still served from `/tmp/taotell-nav-preview` on **port 8908**
(screen `taotell-nav`). Nothing pushed, nothing deployed.

This pass supersedes 008 §1's "one header including docs": the owner chose the
independent docs shell again, so the docs routes keep their own 56px header
while the marketing routes keep the unified site header.

## 1. Docs has its own shell again

`app/(docs)/layout.tsx` is back to `<DocsShell footer={<SiteFooter />}>` — no
site header on docs routes. `components/docs-shell.tsx` renders its own sticky
56px header with the same logo, type and colour tokens as the site:

| Part | Detail |
| --- | --- |
| Brand | logo + `TaoTell / Docs`, linking to `/docs` |
| Search | a real `<form action="/docs">` with `input name="q"` — Enter submits to `/docs?q=…`; the placeholder is still labelled a placeholder in this build |
| Back to site | `← Back to site` to `/` |
| Docs menu | the sidebar toggle lives in this header again (icon-only below 768) |

`globals.css` regained `.docs-header*`, `.docs-brand*`, `.docs-header__search`,
`.docs-header__actions` and `.docs-back`, and the `.docs-toolbar` block from 008
is gone. Sticky offsets went back to the 56px header: sidebar/TOC `top: 56px`,
`max-height: calc(100vh - 56px)`; the mobile drawer and scrim are
`inset: 56px 0 0`, i.e. under the docs header (measured drawer top = 56, header
top = 0).

Measured at 1280: header bar **1200×56 at x=40**; sidebar **240 at x=64**,
content **648 at x=336**, TOC **200 at x=1016**, all starting at y=81. The
search field submits: filling `brier` and pressing Enter lands on
`/docs?q=brier` with the overview h1 still rendered (a static page ignores the
query; the field is honest about being a placeholder via its title).

At 390: the header is 390×56, the wordmark is hidden (logo `Docs`), the search
input is 84px, the toggle is visible and the "Back to site" link stays. The
sidebar is a drawer under the header (14 links, top = 56), Escape/route change
closes it, and clicking "Validator guide" goes to `/docs/validator` with the
drawer closed. At 1024 the sidebar is the collapsible block behind the same
toggle.

Marketing routes still render only `components/site-header.tsx`; docs routes
render only `.docs-header` (checked on `/`, `/board`, `/track-record`, `/about`,
`/evidence` vs `/docs`, `/docs/cli`). The footer is the one `SiteFooter` on
every route: its `outerHTML` md5 is still a single value across all of them,
including docs and 404.

## 2. The struck claim no longer looks clipped

The record scene's claim was set at `line-height: 1.45` and the strike at
`top: 53%` of that box. At 20px that put the 2px rule within ~2px of the
baseline, so it visibly merged with the descenders of `g`/`y` and read as a flat
cut.

- `.claim` is now `line-height: 1.75` (35px) with `padding: 0.02em 0 0.16em`;
  the extra leading separates the two claim lines and the padding gives the
  descenders room under the text box.
- `.strike` is `top: 50%` of the taller box: **17.5px** from the top, i.e.
  6.5px above the baseline, with the glyph ink running 10→28.5px. The descender
  bottoms (≈28.5) are 11px below the rule; nothing is clipped by the line.
- Verified by pixel profile: with the strike shown or hidden, the ink rows below
  the rule are identical (ink continues to 28.5px), so no glyph is actually
  clipped — the rule now simply has paper between it and the baseline.

## 3. REVEALED stamp sits inside the card

The REVEALED stamp used to be anchored at `right: -10px; bottom: -14px` with a
centred rotation origin, so its rotated box hung about 10px right and 21px
below the flip card — the "half in the air" look the owner flagged.

- `.stampRevealed` is now **inside** the card: `right: 16px; bottom: 20px`.
  Measured: 13.7px inside the right edge, 7px inside the bottom edge, and 184px
  of clear space before the "BRIER 0.0784 IF YES · SAMPLE" line at 1280 (47px
  at 390). No text is covered.
- The tilt is kept, and the stamp carries the shadow added in this pass
  (`0 2px 0 8%` + `0 6px 16px 10%`), so it reads as pressed onto the paper
  rather than pasted on.
- `.stampReady` and `.stampCommitted` keep their previous corner placement
  (`-8/-12` and `-12/-14`); only their shadow is new. The commit stamp still
  lands on the card's bottom-right corner over the payload box, which the owner
  did not flag.

## 4. Verification

- `npm run build` green (20 questions, 43 HTML pages, frozen `api/health.json`).
- `npm test` green: 43 pages, 44 internal links all resolve, ten docs routes
  linked from every docs page, 33 unit tests pass (the 5 nav tests unchanged).
- `npm run typecheck` green.
- Overflow sweep: 22 routes × 15 widths (360–1440) = **330 checks, 0** with
  `scrollWidth > innerWidth`, 0 console/page errors — including the restored
  docs header at 360/390.
- Home scenes unchanged and still complete: heights
  `800 / 1920 / 1920 / 1920 / 1920 / 800` at 1280 and
  `844 / 2025.6 ×4 / 844` at 390; reduced motion collapses to 100vh each;
  record beat 2 fields `[1,1,1,1]`, beat 3 Ready stamp 1; reveal beat 3 stamp 1,
  `72`, `0.0676`.
- Docs shell: header 56px, search submits to `/docs?q=brier`, sidebar/TOC
  columns at 1280, collapsible at 1024, drawer under the header at 390 (14
  links, navigation closes it), 0 errors.

## 5. Screenshots (`shots/`)

- `nav-docs-1280.png` — docs with its 56px header, search, Back to site, three
  columns
- `nav-docs-390.png` — docs at 390 with the 56px header
- `nav-docs-drawer-390.png` — drawer open under the header
- `nav-docs-1024.png` — collapsible sidebar behind the docs header
- `nav-docs-validator-390.png` — after navigating from the drawer
- `nav-home-record-mid-1280.png`, `nav-home-record-mid-390.png` — claim with the
  new line-height and strike position
- `nav-home-reveal-1280.png`, `nav-home-reveal-390.png` — REVEALED stamp inside
  the card
- the rest of the scene sets and reduced-motion shots were regenerated from the
  same build (`nav-home-{hero,commit,score,board}-{1280,390}*`,
  `nav-home-{record,commit,reveal,score,board}-{1280,390}-reduced.png`)

## 6. Files changed

- `site/app/(docs)/layout.tsx` — docs routes render `DocsShell` only (no site
  header).
- `site/components/docs-shell.tsx` — the 56px docs header is back (brand,
  search form, Back to site, menu toggle); the 008 toolbar is removed.
- `site/app/globals.css` — docs header/search/back rules restored, toolbar rules
  removed, sticky and drawer offsets back to 56px.
- `site/components/home-ledger.module.css` — claim line-height/padding and
  strike position; REVEALED stamp inset; shared stamp shadow.
- `site/README.md` — shells section describes the independent docs shell again.
