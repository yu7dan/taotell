# Home first fold: header-aware stage, mobile rail and icon controls

Follow-up on `reviews/006-unified-shell.md`, same branch `site-home-demo`, local
preview only. Fixes the two first-fold problems at 1280×800 and 390×844 and
checks the docs drawer by actually navigating with it.

## What changed

| File | Change |
| --- | --- |
| `site/components/home-ledger.module.css` | hero stage is now `calc(100vh - 72px)` / `calc(100vh - 60px)`; hero spacing and card height recomputed so the first screen ends above the controls; mobile rail is a 3px edge progress bar; mobile controls are icon-only |
| `site/components/home-ledger.tsx` | each control now carries an icon span and a text span; buttons got explicit `aria-label`s so the icon-only mobile bar keeps its accessible names |

### 1. 1280×800: header + hero stage

- `.sceneHero .stage` is `height: calc(100vh - 72px)` (`100svh` too),
  `padding-block: 0`, `justify-content: flex-start`. Mobile override:
  `height: calc(100vh - 60px)` / `100svh`, 14px/16px padding.
- The hero's h1 margin and grid gap are now 0 so the composition fits inside
  the 728px stage without clipping.
- `.cardHero` desktop min-height is `calc((100vh - 72px) * 0.55)` (capped at
  620px): it stays the 55% main object, but measured against the hero stage
  rather than the whole viewport. At 1280×800 that is 400px.
- Measured first screen (viewport 1280×800):
  - header 0–73
  - hero stage 73–801 (728px)
  - record card 356–756 (400px)
  - SCROLL hint 742–756
  - controls 759–786
  - card/controls overlap: **false**; everything is above the 800px fold.
- `scene` heights are unchanged (hero and board 100vh, the four middle scenes
  140vh). The 72px difference between the 100vh hero section and the 728px
  stage is paper-coloured whitespace below the stage once it pins; it is not
  the fold cut, and the next scene arrives at the same scroll point as before.

### 2. 390×844: the rail no longer touches the hero

- Below 760px the six-dot rail and its labels are gone (`display: none`).
  What remains is one 3px progress line fixed to the viewport's left edge,
  with the same scroll-driven `scaleY` fill. It sits in the 34px gutter, so it
  cannot cover the PRE-OPEN line, the stats, or the card's left edge.
- Measured first screen (viewport 390×844):
  - header 0–61
  - hero stage 61–845 (784px)
  - SCROLL hint 381–395
  - card 425–731
  - controls 812–836
  - rail 0–3px wide, labels `display: none`
  - no horizontal overflow (`scrollWidth = 390`).

### 3. 390: controls are icons now

Desktop keeps the words. Mobile shows:

`↺` replay · `♪` sound · `◐` reduced motion · `01/06` · `←` · `→`

The LED dots are hidden on mobile (the pressed state still shows as the green
border/colour), and the text spans are hidden with `aria-label` on every button
so the controls keep their names in the accessibility tree. `REDUCED MOTION`
can no longer be truncated because the phrase is not rendered on mobile.

### 4. Docs drawer at 390 — opened and used

Checked with a real browser, not a static screenshot:

- `Docs menu` sets `aria-expanded="true"`, the sidebar becomes
  `position: fixed` with the scrim shown, and all 14 links are present (ten
  docs + Evidence, Security, Glossary, Back to the site).
- Clicking `Validator guide` navigates to `/docs/validator`, renders
  "What a validator runs and what it signs", closes the drawer
  (`display: none`, `aria-expanded="false"`) and marks "Validator guide"
  current in the sidebar.
- Reopening the drawer on that page and clicking `Question schema` navigates to
  `/docs/questions` ("How a question is written").

## Verification

- `npm run build`, `npm test` (43 pages, 45 links, 10 docs routes, 28 unit
  tests) and `npm run typecheck` are green.
- Overflow sweep: 22 routes × 15 widths (360–1440), 0 pages with
  `scrollWidth > innerWidth`; 0 console/page errors.
- Header crops still group by active section exactly as in review 006.
- Scene objects at 1280×800: hero card 400 (55% of the 728px hero stage),
  record 446, commit 440, reveal/flip 448, score plot 448, closing block 490.
- Reduced-motion screenshots regenerated at both gates.
- The logo is untouched (still the blue `/assets/logo.svg` mark).

## Screenshots

First screens (new):

- `shots/home-first-fold-1280.png` — header + full hero card + SCROLL + controls
- `shots/home-first-fold-390.png` — edge rail, icon controls, full card
- `shots/home-first-fold-1280-scrolled80.png`,
  `shots/home-first-fold-390-scrolled80.png` — one small scroll later, to show
  the stage pinning

Docs drawer (new):

- `shots/docs-drawer-390.png` — drawer open, all groups and links
- `shots/docs-drawer-390-after-nav.png` — after clicking Validator guide:
  drawer closed, new page rendered, breadcrumb and drawer current state correct

Regenerated scene sets:

- `shots/home-{start,record,commit,reveal,score,board}-1280.png`
- `shots/home-{...}-390.png`
- `shots/home-{...}-1280-reduced.png`
- `shots/home-{...}-390-reduced.png`

Unchanged shell shots from review 006 (`shell-header-*`, `docs-*`,
`shell-drawer-390`, `shell-menu-product-1280`) still apply; `docs-drawer-390.png`
is the updated open state.
