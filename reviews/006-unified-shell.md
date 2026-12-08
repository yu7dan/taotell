# Unified site shell, docs shell and homepage scale

Branch `site-home-demo` (from tip `f1e198a`). Local preview only: nothing
pushed, nothing deployed. The built export is served from
`/tmp/taotell-shell-preview` on port 8907 by the detached screen session
`taotell-shell` (`node /tmp/taotell-tools/serve.mjs`, a small static server with
clean URLs; Python's `http.server` cannot serve `out/docs/api` because Next 16
writes `docs/api.html` next to an internal `docs/api/` directory).

## What changed

### 1. One shell for the whole site

| File | Role |
| --- | --- |
| `site/app/(site)/layout.tsx` | the marketing/product shell: `SiteHeader`, `main > .wrap`, `SiteFooter`, on every non-docs route |
| `site/components/site-header.tsx` | 72px / 60px header, max-width 1200, logo + wordmark, four groups, GitHub, mobile drawer |
| `site/components/site-footer.tsx` | logo, the four groups in columns, Apache-2.0 line, "Read-only testnet · NetUID 674 · no funds" |
| `site/lib/routes.ts` | `HEADER_GROUPS`, `FOOTER_GROUPS`, `sectionFor()`, `DOCS_GROUPS`, `DOCS_ORDER` |
| `site/app/layout.tsx` | now only `<html>/<body>`, skip link, metadata and `globals.css` |
| `site/app/not-found.tsx` | renders the same header/footer (the build-stamp check covers 404) |
| `site/app/(site)/**` | the previous `app/**` routes, moved into the route group (URLs unchanged) |

Header behaviour:

- Product (Board, Track record, Miners, Run a miner), Docs (`/docs`), Evidence
  (`/evidence`, `/security`), About (`/about`, `/faq`), GitHub icon.
- Each group title is a real link; a separate chevron button opens its menu.
  Menus open on hover or click, ArrowDown/ArrowUp opens and steps through links,
  Home/End jump, Escape closes and returns focus to the toggle, Tab-out and a
  pointer-down outside close them.
- The active group is underlined; `/questions/*` counts as Product and
  `/how-it-works`, `/glossary`, `/legal` map to their nearest group without
  putting extra items in the menus.
- Under 900px the nav becomes a full drawer under the header with the same four
  groups; Escape and route changes close it, and body scroll is locked while it
  is open.
- The demo top bar is gone. Its pre-open sentence (`Pre-open · Wave 1 opens
  17 Dec 2026 · 10 questions`) now sits in the hero's meta column, still from
  `status.next_event`.
- `Miners` points at `/track-record#miners`; the leaderboard card got that id.

### 2. Docs shell

| File | Role |
| --- | --- |
| `site/app/(docs)/layout.tsx` | renders `DocsShell` + the one `SiteFooter` |
| `site/components/docs-shell.tsx` | 56px docs header, sidebar, breadcrumb, TOC, pager, drawer state |
| `site/app/(docs)/docs/**` | the ten docs pages, moved unchanged except for the removed per-page `doc-next` block |
| `site/components/docs-nav.tsx`, `site/app/docs/layout.tsx` | deleted; the shell owns both |

- 56px header: logo mark, "TaoTell / Docs", a read-only search field
  (`Search docs`, labelled as a placeholder in this build), "Back to site".
  It shares the logo, type and colour tokens with the marketing header and none
  of its navigation.
- 1200px+: 240px sidebar (Start / Reference / Trust, all ten docs, plus a
  "More" group for Evidence/Security/Glossary/Back to site), 720px-max content
  column (648px at 1280 because of the three-column budget), 200px sticky TOC.
- The TOC is generated after hydration from the page's own `h2`/`h3`; a heading
  without an id gets a slug, and an IntersectionObserver marks the active
  section. Breadcrumb and previous/next come from `DOCS_ORDER`.
- 768–1199: the sidebar is a collapsible block (a "Docs menu" toggle), TOC
  hidden. Below 768: the sidebar is a drawer with a scrim, and the TOC is a
  `<details>` block at the end of the content. Escape closes the drawer.
- The nine per-page `doc-next` blocks were removed: the shell's previous/next
  is the same navigation, and keeping both repeated "Next: …". Page prose,
  code, tables and metadata are unchanged.

### 3. Homepage scale

| Rule | Value |
| --- | --- |
| h1 | `clamp(88px, 12vw, 168px)`, line-height `.92`, letter-spacing `-.03em` |
| section titles | `clamp(56px, 7vw, 108px)` (scene heads and the closing "The record is public.") |
| record/commit/reveal card | `clamp(440px, 40vw, 620px)` wide, 32–40px padding, 15–16px field text |
| stats numbers | `clamp(40px, 5vw, 64px)` |
| scene heights | hero 100vh, record/commit/reveal/score 140vh (down from 200/200/200/170), board 100vh |
| main object at 1280×800 | hero card 440px, record card 446, commit card 440, flip 448, plot 448, closing block 490 (all ≥ 55% = 440) |

The hero was re-composed to carry the 12vw headline: the h1 spans the full
1040px column, and the meta column (kicker, sub, stats, pre-open line) sits
beside the record card. Six scenes, the rail, stamps, flip, reduced motion and
all copy are unchanged. The rail and controls fade out once the last scene has
gone, so they no longer sit over the shared footer; the footer is `z-index: 50`
above them as a second guard.

`prefers-reduced-motion` still collapses every scene to one screen; the reduced
screenshots were re-taken at both gate widths.

## Verification

- `npm run build` — green (20 questions, 43 HTML pages, frozen `api/health.json`).
- `npm test` — green: 20 question pages, 43 HTML pages, 45 distinct internal
  links all resolve, all ten docs routes linked from every docs page, one h1 per
  page, no milestone jargon, 28 unit tests pass.
- `npm run typecheck` — green.
- Horizontal overflow sweep: 22 routes × 15 widths (360, 375, 390, 414, 480,
  600, 720, 768, 900, 1024, 1199, 1200, 1280, 1366, 1440) — **0** pages where
  `scrollWidth > innerWidth`; 0 console/page errors.
- Headers at 1280 (crop of the header box, md5):
  - Product routes `/board`, `/track-record`, `/questions/sn22-…`,
    `/how-it-works`, `/mine`: identical image.
  - Evidence routes `/evidence`, `/security`: identical image.
  - About routes `/about`, `/faq`, `/glossary`, `/legal`: identical image.
  - `/` has the same geometry and copy with no section underlined.
  - All ten `/docs/*` routes share one identical docs-header image.
  - The only pixel difference between sections is the required active underline.
- Docs shell: at 1280 the sidebar is 240px at x=64, content 648px at x=336,
  TOC 200px at x=1016; at 1024 sidebar/TOC/`<details>` all hidden with the
  toggle visible and working; at 390 the sidebar is `position: fixed` (drawer),
  scrim shown, TOC in the `<details>` block.
- Home scenes at 1280×800: 800 / 1120 / 1120 / 1120 / 1120 / 800 px
  (100 / 140 / 140 / 140 / 140 / 100 vh), no horizontal overflow at 390.

## What is still inconsistent / worth knowing

- The header is not byte-identical across *all* routes because the active
  section is underlined (as required): routes inside one section are identical,
  and `/` differs only by not having that 2px marker.
- The header is in normal flow, so on a 1280×800 first paint the 100vh hero
  extends 72px past the fold (the card's bottom padding). Once the scene pins
  (scroll 72px) the whole scene is visible, which is how the scene screenshots
  are taken; the 390×844 first fold fits the whole hero. Making the header
  sticky would fix it but would cost the hero 72px it cannot spare at this type
  scale.
- The requested `h1` floor of 88px cannot fit 360–390px; below 760px the same
  `12vw` curve is used with a 44px floor, so `clamp(88px, 12vw, 168px)` applies
  from tablet up. This is the one deliberate departure from the numbers, forced
  by the "no horizontal overflow 360–1440" gate.
- At 1280 the docs content column is 648px, not 720: 240 + 200 + 2×32 gaps +
  2×24 gutters fill the 1200 shell. 720 remains the column's maximum.
- The docs search field is a labelled placeholder (`readOnly`); it does not
  search. The sidebar lists every page, so no route is unreachable.
- `Miners` lands on the track-record leaderboard rather than a separate
  leaderboard page, because this build has no such route.
- The `/` closing frame still prints the build stamp; the footer prints it on
  every route including docs and 404.

## Screenshots (`shots/`)

Header, top 120px at 1280 (one per route):

`shell-header-home-1280.png`, `-board-`, `-track-record-`, `-questions-sn22-emission-295-20261224-`,
`-evidence-`, `-security-`, `-about-`, `-faq-`, `-how-it-works-`, `-mine-`,
`-glossary-`, `-legal-`; docs: `shell-header-docs-1280.png` and
`shell-header-docs-<page>-1280.png`.

Shell details:

- `shell-menu-product-1280.png` — dropdown open
- `shell-drawer-390.png` — mobile drawer
- `shell-bottom-home-1280.png`, `shell-bottom-board-1280.png`,
  `shell-bottom-docs-cli-1280.png` — footer and the rail/controls hand-off
- `home-first-fold-1280.png`, `home-first-fold-390.png`

Docs:

- `docs-three-column-1280.png`
- `docs-collapsible-1024.png`
- `docs-tablet-768.png`
- `docs-drawer-390.png`
- `docs-page-390.png`

Home scenes at 1280 and 390 (`start`, `record`, `commit`, `reveal`, `score`,
`board`) and the reduced-motion end states:

- `home-{start,record,commit,reveal,score,board}-1280.png`
- `home-{...}-390.png`
- `home-{...}-1280-reduced.png`
- `home-{...}-390-reduced.png`

## Files changed

New: `app/(site)/layout.tsx`, `app/(docs)/layout.tsx`,
`components/site-footer.tsx`, `components/docs-shell.tsx`,
`site/components/site-header.tsx` (replaced the old one).

Moved (URLs unchanged): every page into `app/(site)/**` or `app/(docs)/docs/**`.

Deleted: `components/footer.tsx`, `components/nav.tsx`,
`components/docs-nav.tsx`, `app/docs/layout.tsx`.

Edited: `app/layout.tsx`, `app/not-found.tsx`, `app/globals.css`,
`components/home-ledger.tsx`, `components/home-ledger.module.css`,
`lib/routes.ts`, `app/(site)/track-record/page.tsx` (`id="miners"`),
the nine docs pages (removed `doc-next`), `site/README.md`, and the `shots/`
images above.
