# Nav: About/Docs, track-record tabs, three beats per scene, the text system

Follow-up on `site-home-demo`, same branch, from the working tree that carries
`reviews/006-unified-shell.md` and `reviews/007-home-first-fold.md`. Local
preview only: nothing pushed, nothing deployed. The built export is served from
`/tmp/taotell-nav-preview` on **port 8908** by the detached screen session
`taotell-nav` (`node /tmp/taotell-tools/serve-nav.mjs`, the same static server
with clean URLs that 006 used, pointed at the new root).

Owner decisions implemented as given: Track record is one page with two tabs;
the merged top-level group is **About** (About, Evidence, Security, FAQ); long
scenes are 220–260vh.

## 1. Navigation

`site/lib/routes.ts` is the only place the nav is defined, so the header, the
footer and the tests all moved together:

| Group | Items |
| --- | --- |
| Product | Board · Track record · Run a miner |
| About | About · Evidence · Security and limits · FAQ |
| Docs | a single link (`/docs`) |
| — | GitHub icon, last |

- **Miners is gone as an item.** The old `Miners → /track-record#miners` link
  and the `id="miners"` anchor are removed; miners live in the Miners tab.
- **The standalone Evidence group is gone.** `/evidence` and `/security` are
  About items, so `sectionFor()` marks About active on both (`/glossary` and
  `/legal` still map to About, `/how-it-works` to Product).
- **Docs sits after About, immediately before the GitHub icon.** It is still a
  single link with no menu.
- The footer mirrors the three groups (Product, About, Docs) instead of the old
  Product / Docs / Evidence / About order. About carries About, Evidence,
  Security, FAQ and then Glossary and Legal, which have no menu slot, so no page
  became footer-orphaned.
- A menu that would reach past the viewport flips to open leftward
  (`data-align="right"`); a hidden menu still contributes to `scrollWidth`, so
  this is also what keeps `/docs` from overflowing at 900–1200px (see §6).

### One header on every route, docs included

`app/(docs)/layout.tsx` now renders `SiteHeader` + `DocsShell` + `SiteFooter`;
the docs-specific 56px header (logo, "Docs", search placeholder, "Back to
site") is deleted. The docs column keeps a "Docs menu" toggle (cut into the
column's own toolbar at ≤1199px), the 240px sidebar, the 720px reading column,
the breadcrumb, the pager and the 200px TOC. Its sticky offsets changed from
`top: 56px` to `top: 16px` because the one header scrolls away, and the drawer
and scrim now cover `inset: 0`.

Measured at 1280: sidebar **240px at x=64**, content **648px at x=336**, TOC
**200px at x=1016** — the same three-column budget as before, now under the
72px site header. At 1024 the toggle is visible and the sidebar collapses/opens;
at 390 the drawer opens with all **14** links and closes after navigation
(clicked "Validator guide" → `/docs/validator`, h1 "What a validator runs and
what it signs", drawer closed).

## 2. Track record: two tabs, state in the URL

`components/track-record-tabs.tsx` (client) owns the tabs; the server page
passes two rendered panels as props.

- `role="tablist"` / `role="tab"` / `role="tabpanel"` with `aria-selected`,
  `aria-controls`, roving `tabIndex`. ArrowLeft/ArrowRight/Home/End move and
  activate; the active tab is underlined in the ink/green language
  (2px `--accent-ink` rule that scales in over 180ms, label in ink, hint in
  muted).
- **URL state:** Miners is `?tab=miners`; Questions is the bare
  `/track-record`. The parameter is read after hydration (static export, no
  server route needed) and written with `history.pushState`. A shared link opens
  the tab, Back returns to the previous one, reload keeps it. A small mono
  readout beside the tab strip prints the current shareable path.
- **Questions** keeps the scoreboard unchanged: the four stats, mean Brier per
  question, cumulative, "How the arithmetic works", "Check a number".
- **Miners** renders the leaderboard with its real column headers — Hotkey,
  Scored, Mean Brier, Mean score, Ranked — and, because the store has zero
  miners, a deliberate empty state **inside the table**:
  "No miners registered yet. Wave 1 opens 17 Dec 2026." The wave and date come
  from `status.next_event` (`Wave 1`, `17 Dec 2026`), so the sentence stays true
  when the date moves. Under it: what earns a row and the disclosure that
  bootstrap miners are bootstrap.
- At ≤640 the existing table pattern hides the head and labels cells via
  `data-label`. An empty table has no rows to carry those labels, so `Table`
  gained `emptyRow` and the empty table keeps its head visible as a wrapped
  label row (HOTKEY / SCORED / MEAN BRIER / MEAN SCORE / RANKED at 390).

Checked at 1280 and 390: initial `selected [true,false]`, click → URL
`?tab=miners`, `aria-selected [false,true]`, panel shown, headers present,
empty sentence exact, reload keeps Miners, Back returns to Questions, keyboard
focus moves to `#tab-miners`.

## 3. Scroll pacing and three beats

| Scene | Height | Beats |
| --- | --- | --- |
| hero | 100vh | intro (copy, card, stats) |
| record | 240vh | strike the claim → fields land → Ready stamp |
| commit | 240vh | payload writes (byte count) → hash types → Committed stamp |
| reveal | 240vh | sheet turns → number resolves → Revealed stamp + Brier |
| score | 240vh | dots fall → calibration curve forms → number settles |
| board | 100vh | end frame |

Measured scene heights at 1280×800: `800 / 1920 / 1920 / 1920 / 1920 / 800`
(100 / 240 / 240 / 240 / 240 / 100 vh). At 390×844:
`844 / 2025.59 ×4 / 844`. The animation still resolves at 76% of the sticky
travel, so the last ~24% of each long scene holds the finished frame.

Each scene's progress is read as three windows (`.02–.31`, `.35–.64`,
`.68–.94`) and every property is an eased function of its own window inside
them — no booleans switching at a threshold:

- record: strikes `.02–.13` / `.08–.19`, note `.19–.29`; grid + card edges
  `.34–.60`; fields start `.38 + i×.055`, 90ms of progress each; foot `.64–.72`;
  Draft→Ready crossfade `.68–.94`; Ready stamp `.76–.90`.
- commit: rows `.03 + i×.06`; payload byte count across beat 1 (→ **445 B**,
  `Buffer.byteLength` of the exact JSON the hash covers); hash types `.35–.62`
  one hex character at a time; stamp `.74–.88`; confirmations `.68–.80`.
- reveal: flip `.02–.31`; percentage `.35–.64`; Brier line `.60–.68`; stamp
  `.74–.88`.
- score: dots beat 1; curve beat 2 (the canvas stroke is clipped left-to-right
  so it builds); Brier and caption `.68–.94`.

Beat-end state (read from the DOM at 1280 and 390, identical):

| Scene | beat 1 end | beat 2 end | beat 3 end |
| --- | --- | --- | --- |
| record | both strikes `scaleX(1)`, note 1, fields `[0,0,0,0]` | fields `[1,1,1,1]`, stamp 0 | stamp opacity 1 at `rotate(9deg) scale(1)`, Ready pill 1 |
| commit | rows 1, size 445, hash 0 | hash 64, stamp 0 | stamp 1, confirmations 1 |
| reveal | flip `rotateY(180deg)`, pct 0 | pct 72, Brier line 1 | stamp 1 |
| score | canvas has dots, no curve | curve drawn (ink 2167→3508 px), brier 0.0000 | brier 0.0676, caption 1 |

Mid-beat samples are strictly between: record fields `[1,.919,.006,0]`, commit
hash 41/64, reveal pct 40, score curve partially drawn. A fast flick from the
top of the record scene to its end lands on the complete end state (strikes 1,
fields 1, Ready stamp 1) — nothing is left mid-way.

## 4. Text and micro-interaction system

- **Headlines by line.** Every h1 line, scene title and the closing headline is
  a `Line`: an outer block with `clip-path: inset(0 0 100% 0)` and an inner span
  at `translateY(24px)` and `letter-spacing +0.01em`; when the scene pins, the
  clip opens and the span rises/settles over 560ms with
  `transition-delay: i × 80ms`. Measured: clip `100% → 17.6% → 0.95% → inset(0)`,
  transform `24px → 4.23 → 0.23 → none`, tracking `-3.07 → -4.34 → -4.59 →
  -4.608px` (the title's own -0.03em).
- **Card rows** rise **2px**, fade, and draw their label's 1px rule from a
  `--u` custom property set per row (so the underline is progress, not a
  transition). Stagger is 0.055 of the scene per row — the same visual cadence
  as 60ms at the reading pace.
- **One mechanical counter.** The stats band, the payload size, the percentage
  and the Brier score all step digits; each write is skipped unless the value
  moved, so no frame flickers. Stats land on 20 / 0 / 674.
- **Stamps** keep the squash (`scale 1.42→1`, rotation settling) and now spread
  ink: a 1px ring grows from 0.92 to 1.02 while fading out (`--s`), on Ready,
  Committed and Revealed.
- **Card hover** lifts 1px and deepens the shadow by 2px (hover-capable pointers
  only; reduced motion turns both off).
- **Links/buttons** draw a 1px underline from the left over 160ms (header links,
  menu items, footer links, `.button`, docs pager, the home card link and the
  closing-frame repository link). Focus-visible is a 2px **ink** ring, globally
  and inside the ledger.
- **Reduced motion** is the end state only: scenes collapse to 100vh, every
  beat reads 1 (full hash, 72%, 0.0676, all stamps), headline lines are
  unclipped from first paint (the media query sits after the base rules, so
  there is no pre-hydration flash: `clip-path: none`, `transform: none` at
  30ms), and hover lift/shadow are off. Everything animates on
  transform / opacity / clip-path (the one box-shadow is the specified shadow
  deepening).

## 5. Verification

- `npm run build` green (20 questions, 43 HTML pages, frozen `api/health.json`).
- `npm test` green: static checks (43 pages, **44** distinct internal links all
  resolve, all ten docs routes linked from every docs page, one h1, no jargon)
  plus **33** unit tests — the 28 existing plus 5 new nav tests in
  `tests/nav.test.ts` (three groups, Docs last, no Miners item, About contents,
  section mapping, footer mirrors the groups and carries no `#miners`).
- `npm run typecheck` green.
- **Overflow:** 22 routes × 15 widths (360, 375, 390, 414, 480, 600, 720, 768,
  900, 1024, 1199, 1200, 1280, 1366, 1440) = **330 checks, 0 pages** with
  `scrollWidth > innerWidth`, 0 console/page errors.
- **Header:** one component on all 22 routes + 404. Header crops at 1280 group
  by active section only: `/board,/track-record,/how-it-works,/mine,/questions/*`
  are byte-identical; `/about,/evidence,/security,/faq,/glossary,/legal` are
  byte-identical; all ten `/docs/*` are byte-identical; `/` and 404 are their
  own (no marker). With the active label colour and 2px marker neutralized, the
  1280 header image is **one md5** `24e5d4da…` on `/`, `/board`, `/track-record`,
  `/about`, `/evidence`, `/docs`, and at 390 **one md5** `19753e1f…` — so the
  header is the same geometry and copy everywhere and differs only by the
  required active marker.
- **Footer:** the footer's `outerHTML` is **byte-identical** (md5 `af7d55de…`)
  on `/`, `/board`, `/track-record`, `/about`, `/evidence`, `/faq`, `/docs`,
  `/docs/cli`, `/mine` and the 404. (Screenshot md5s differ only because each
  page's maximum scroll leaves the footer at a different subpixel offset.)
- **Tabs:** 1280 and 390, see §2.
- **Scenes:** heights, beat-end states, mid-beat values and the fast flick in
  §3; reduced-motion end states per scene at both widths, 0 errors.
- **Docs:** three columns at 1280, collapsible at 1024, drawer + in-page TOC at
  390, 14 drawer links, navigation and close verified.

## 6. Still worth knowing

- The header is identical in structure, geometry and copy on every route but
  **not byte-identical** in a screenshot, because the active section keeps its
  ink label and 2px underline — the one deliberate difference, proven above by
  neutralizing it.
- The hero scene is 100vh but its stage is `100vh − 72px` (desktop) /
  `100vh − 60px` (mobile), so the first screen is header + hero (007's fix);
  there is paper-coloured whitespace below the stage once it pins.
- The docs pages lost the 56px docs header (and its read-only search field) so
  they could get the one real header. The sidebar lists every page and the
  in-page TOC covers sections, so no route or heading is unreachable; there is
  no search.
- The mobile drawer lists group titles as links, so Product's "Board" and
  About's "About" appear as the group title rather than repeated as items (the
  desktop menus list them explicitly). This is the existing drawer pattern.
- The About menu flips left near the right edge (`data-align="right"`). At 1280
  it fits left-aligned under About; at 900–1279 it flips, which is also what
  removed the 13px document overflow the longer About menu introduced.
- The empty leaderboard sentence is data-driven (`status.next_event`): it reads
  "Wave 1 opens 17 Dec 2026" today because that is what `status.json` says.
- The score scene's calibration curve is drawn on the same canvas as the dots
  (pixel-aligned with the axes) rather than as an SVG path; the progressive
  reveal is a canvas clip, not a CSS clip-path.
- `/track-record` still renders both panels in the static HTML (the inactive one
  `hidden`), so the Miners copy and headers are present for crawlers and for the
  build check; only the visible tab changes in the URL.

## 7. Screenshots (`shots/`)

Scene set at 1280 and 390 (the required report list):

- `nav-home-hero-1280.png`, `nav-home-hero-390.png`
- `nav-home-record-mid-1280.png`, `nav-home-record-mid-390.png` (beat 2 end)
- `nav-home-commit-1280.png`, `nav-home-commit-390.png`
- `nav-home-reveal-1280.png`, `nav-home-reveal-390.png`
- `nav-home-score-1280.png`, `nav-home-score-390.png`
- `nav-home-board-1280.png`, `nav-home-board-390.png`

Reduced motion, one per scene at both widths:

- `nav-home-hero-{1280,390}-reduced.png`
- `nav-home-{record,commit,reveal,score,board}-{1280,390}-reduced.png`

Track record tabs:

- `nav-track-record-questions-{1280,390}.png`
- `nav-track-record-miners-{1280,390}.png`

Nav and shell:

- `nav-header-{home,board,track-record,about,evidence,docs,404}-1280.png`
- `nav-menu-about-1280.png` — About open with About / Evidence / Security / FAQ
- `nav-drawer-390.png` — mobile drawer: Product, About, Docs, GitHub
- `nav-docs-1280.png`, `nav-docs-1024.png`, `nav-docs-390.png`,
  `nav-docs-drawer-390.png`, `nav-docs-validator-390.png`

## 8. Files changed (this pass)

- `site/lib/routes.ts` — three groups, About/Evidence/Security/FAQ, Docs last,
  footer mirror.
- `site/components/site-header.tsx` — docblock, right-edge menu alignment.
- `site/components/track-record-tabs.tsx` — new; URL-backed tabs.
- `site/components/table.tsx` — `emptyRow` under real headers.
- `site/app/(site)/track-record/page.tsx` — tabs, Miners empty state, About
  copy.
- `site/components/home-ledger.tsx` — three beats per scene, eased windows,
  counters (stats + payload), row/underline progress, stamp helper, line
  reveal trigger, caret/ticks continuous, curve drawing.
- `site/components/home-ledger.module.css` — 240vh scenes, `.line` reveal,
  field underline, card hover, ink spread, reduced-motion end states,
  160ms link underlines, ink focus ring.
- `site/app/(docs)/layout.tsx`, `site/components/docs-shell.tsx`,
  `site/app/globals.css` — one header on docs, docs toolbar, no docs header,
  tabs + empty-table styles, global link/focus rules.
- `site/app/(site)/page.tsx` — `payloadBytes` from the exact hashed payload.
- `site/tests/nav.test.ts` — new nav contract tests.
- `site/README.md` — nav, shells, tabs, scene heights/beats.
