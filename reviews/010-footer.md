# Footer: the previous version's composition is back

Follow-up on `reviews/009-docs-shell-claim-stamp.md`, branch `site-home-demo`,
tip before this pass `638497d`. Local preview only: the export is rebuilt into
`/tmp/taotell-nav-preview` and served on **port 8908** (screen `taotell-nav`,
which answered 200 throughout — it was never restarted). Nothing pushed, nothing
deployed. Header, home page scenes and every page body are untouched; the diff
is the footer component, its CSS block, `FOOTER_GROUPS` and the one nav test
that asserted the old footer shape.

## 1. What changed

`components/site-footer.tsx` is the old footer's composition again — no brand
row at all:

- logo, wordmark and the 22px serif tagline are gone; the footer opens straight
  into the link columns (the header keeps its logo — untouched);
- four equal link columns on one compact band, then a hairline and two 13px
  note lines;
- the note values are read from `getStatus()` (`generated_at`, `updated_at`,
  `network.netuid`); nothing about the record is hardcoded.

`site/lib/routes.ts` — `FOOTER_GROUPS` is its own list now, not derived from
`HEADER_GROUPS`, and is still the only source the footer renders from:

| Column | Links |
| --- | --- |
| Product | Question board `/board` (M1), Track record `/track-record` (M1), Run a miner `/mine` (M1) |
| Docs | Docs map `/docs` (M2), Miner quickstart `/docs/quickstart` (M1), CLI reference `/docs/cli` (M2), JSON API `/docs/api` (M2), Verify a score `/docs/verify` (M2) |
| Trust | Evidence `/evidence` (M2), Security and limits `/security` (M2), Legal and licence `/legal` (M2) |
| About | Why TaoTell `/about` (M2), FAQ `/faq` (M2), Glossary `/glossary` (M2) |

3 / 5 / 3 / 3 items, every footer-able page in exactly one column, and each
column still renders through `live()` with the same milestones as before, so a
column shrinks instead of linking a page that has not shipped. The old rule
"the footer mirrors the three header groups" is gone; `tests/nav.test.ts` now
asserts the four columns, their order, their sizes and that no href repeats
(33 unit tests still pass).

`app/globals.css`, `/* ---------- footer ---------- */` block:

- headings: 12px / 650 / uppercase / `letter-spacing: .06em` / muted, 8px below
  before the first link;
- links: 15px / 1.35, `--ink-2`, 8px apart, `li { margin: 0 }` so the child
  rhythm is exactly 8px; the hover underline is still the shared
  left-to-right `::before` scaleX animation in the global micro-interaction
  block (untouched);
- `padding-block: 32px 28px`, `44px 36px` at ≥760px; columns 1 / 2 / 4 at
  <480 / 480–759 / ≥760px, `gap: 24px`;
- note area: `border-top`, `padding-top: 16px`, 13px / 1.5, line 1 full width
  with the command as inline `<code>` — the sentence itself keeps
  `overflow-wrap: anywhere` so it wraps instead of widening the page, while the
  code carries `white-space: nowrap` so the command is never split mid-command
  (207.6px box in 312px of content at 360: one line, no overflow); line 2 is
  `display: flex` + `space-between` + `flex-wrap`, which stacks the testnet note
  over the licence below 640px;
- no type above 15px anywhere in the footer (measured max = 15px).

## 2. Surface: paper on `/`, `--surface` everywhere else

`.site-footer` keeps `background: var(--surface)`, and one scoped rule paints
the home page paper:

```css
body:has([data-ledger]) .site-footer {
  background: #f7f4ec;
  border-top-color: rgb(17 17 17 / 14%);
}
```

`:has()` works in the built output — verified on the served export, not just in
source, so no fallback was needed:

| Route | footer background | footer border-top |
| --- | --- | --- |
| `/` | `rgb(247, 244, 236)` (#f7f4ec) | `rgba(17, 17, 17, 0.14)` |
| `/docs` | `rgb(247, 249, 251)` (--surface) | `rgb(216, 224, 232)` (--line) |
| `/board` | `rgb(247, 249, 251)` | `rgb(216, 224, 232)` |
| `/track-record`, `/mine`, `/evidence` | `rgb(247, 249, 251)` | `rgb(216, 224, 232)` |

## 3. Measurements (Chromium, served export)

Page-absolute y on `/` (viewport 1280×900, the page's scene heights are vh-based
so they move with the viewport): top border **10513px**, first heading top
**10558px**. Column boxes below are `getBoundingClientRect()` on each `<nav>`.

| Viewport | top border y | first heading y | gap to heading | columns (x, width) | footer height |
| --- | --- | --- | --- | --- | --- |
| 1280 | 10513 | 10558 | 45px | Product 64/270, Docs 358/270, Trust 652/270, About 946/270 | **339.5px** |
| 768 | 10501 | 10546 | 45px | Product 24/162, Docs 210/162, Trust 396/162, About 582/162 | 359.4px |
| 390 | 10501 | 10534 | 33px | one column, x 24, width 342 | **796.6px** |
| 360 | 10501 | 10534 | 33px | one column, x 24, width 312 | 796.1px |

At 1280 the four columns share one baseline and one width: all four `h2` tops
are the same value (measured 9398.00 on `/` at 1280×800, identical to 0.01px on
`/docs` and `/board`) and every `<nav>` is 270 × 170px — 270 = (1080 − 3×24)/4
inside the 1200px inner box with a 24px gutter, so the four boxes tile
64 → 334, 358 → 628, 652 → 922, 946 → 1216. Computed values: heading `12px /
650 / letter-spacing .72px (=.06em) / margin-bottom 8px`; link `15px /
line-height 20.25px`; note `13px`; `padding` `44px 36px` at ≥760 and
`32px 28px` below.

Footer height dropped from the previous pass's tall band (3rem top padding +
brand row + 32px flex gaps) to **339.5px at 1280**; at 390 it is 796.6px because
the four columns stack one-per-row below 480px as specified, not because of
padding (the block's own top + bottom padding is 60px there).

## 4. Overflow and console sweep

23 routes (`/`, `/board`, `/track-record`, `/how-it-works`, `/mine`,
`/evidence`, `/security`, `/faq`, `/glossary`, `/legal`, `/about`, the ten docs
routes, one `/questions/<id>` page, `/404`) × widths **360, 390, 430, 768,
1024, 1280, 1440**: `documentElement.scrollWidth === clientWidth` and
`body.scrollWidth <= clientWidth` on all 161 combinations — **0 overflows**.
**0 console errors / page errors** across the sweep.

## 5. One footer, identical bytes

The footer `outerHTML` is byte-identical on `/`, `/docs`, `/board`,
`/track-record`, `/mine`, `/faq` and a `/questions/<id>` page (docs renders
`<SiteFooter />` through `DocsShell`, marketing routes through
`app/(site)/layout.tsx`). Only the computed background differs, as in §2.

## 6. Gates

- `npm run build` green (43 pages, `out/api/health.json` exported).
- `npm test` green: `all static checks passed` (20 questions / 20 JSON files,
  43 HTML pages, 44 internal links all resolvable, 10 docs routes linked from
  every docs page) and **33 / 33** unit tests, 0 fail.
- `npx tsc --noEmit` clean.
- Export rebuilt into `/tmp/taotell-nav-preview`; `http://127.0.0.1:8908/` and
  `/docs` answer **200** after the rebuild, and the served HTML carries the new
  footer copy.

## 7. Screenshots (whole-footer crops, in `shots/`)

| File | Route / viewport | Crop height |
| --- | --- | --- |
| `shots/footer-home-1280.png` | `/` at 1280×800 | 339px |
| `shots/footer-home-390.png` | `/` at 390×844 | 797px |
| `shots/footer-docs-1280.png` | `/docs` at 1280×800 | 339px |
| `shots/footer-docs-390.png` | `/docs` at 390×844 | 797px |
| `shots/footer-board-1280.png` | `/board` at 1280×800 | 339px |
| `shots/footer-board-390.png` | `/board` at 390×844 | 797px |

Each is an element screenshot of `footer.site-footer` (scrolled to the bottom
of the page first), not a viewport guess.

## 8. Deviations and what was deliberately not copied

1. **Heading offset: 45px, not ~24px.** The brief asks for both "the first row
   of headings sits ~24px below the footer's top border" and
   `padding-block: 44px 36px` at ≥760. Those cannot both hold when the headings
   are the first element, so I kept the explicit padding declaration (and
   `32px 28px` below 760) and report the measured gap honestly: **45px** at
   1280 (44px padding + 1px border), **33px** at 390. The ~24px figure matches
   the old footer's `padding-block: var(--sp-5)`. If 24px is the wanted target,
   changing the first `padding-block` value is a one-line edit.
2. **The command is the short form.** Line 1 prints `uv run taotell verify --all`
   as specified, not `status.verify.record_store`
   (`uv run taotell verify --all --data data`). The record values on that line
   are live; only the command string is fixed copy.
3. **Note line 2 wording** is the brief's `© 2026 TaoTell · Apache-2.0 ·
   Repository`; the old footer said `Apache-2.0 · Repository` with no ©, and the
   pre-pass version added "licence" and a build stamp there. The build stamp
   lives on line 1 now, where `check-build.mjs` still finds it on all 43 pages.
4. **Container width.** The old footer sat in `.wrap` (1120px); this one keeps
   the current footer's own `.site-footer__inner` (1200px, 24px gutter) so it
   lines up with the site header rather than being 40px narrower. Column widths
   and the shared baseline are unaffected.
5. **Not copied from `main`:** the old note's single-run wording ("Recompute it
   (unsettled questions report pending):" with `record_store` inline) and its
   one-row `display: flex` note that never wrapped at 390. The old footer also
   had no home-scoped surface — it was `--surface` on every route, including
   `/`; the `:has()` rule in §2 is the one addition this pass makes.
6. **Left alone:** the `.site-footer { z-index: 50 }` that keeps the footer
   above the home page's fixed rail/controls, the shared link-underline
   animation, `REPO_URL`, `live()` gating, the header.

## 9. Follow-up pass (same branch, commit after `0270e73`)

- `site/README.md` §Shells described the footer as "the same three groups as
  columns on every route (About also carries Glossary and Legal, which have no
  menu slot)" — written for the pre-pass footer. It now names the four columns,
  their items, the shared `live()` gate, the two 13px note lines and the
  paper-on-`/`-only surface. The rest of the file was read for the same
  three-group / logo-and-tagline description: line 86 ("The footer is the one
  site footer") and lines 121–123 ("the build stamp the footer prints on every
  page", still printed on note line 1) remain true and were left as they were.
- `.site-footer__built code { white-space: nowrap }` keeps
  `uv run taotell verify --all` on one line at 390 and 360 (it used to break as
  "… `uv run` / `taotell verify --all`"). Measured on the served export: the
  code box is 207.6px wide inside 312px of content at 360 and 342px at 390, one
  line at both, right edge 99.5px inside the footer; `scrollWidth ===
  clientWidth` still holds at 360, 390 and 1280 across 16 routes, with no
  console errors. Footer geometry is unchanged (1280: gap to heading 45px,
  height 339.5px; 390: 33px / 796.1px) and the six `shots/footer-*.png` crops
  were re-shot from this build.
