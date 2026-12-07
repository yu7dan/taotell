# Home page: motion prototype ported into the site

Branch `site-home-demo`, created from `main` at `f5d8aa0`. Not pushed, not
deployed. The prototype at `/tmp/taotell-motion-demo` is the design authority;
its `index.html`, `styles.css` and `app.js` were ported value for value.

Preview of the built export (static, port 8906):

```sh
screen -dmS taotell-home bash -lc 'cd /tmp/taotell-home-preview && exec python3 -m http.server 8906 --bind 0.0.0.0'
# /tmp/taotell-home-preview is a copy of site/out
```

Screenshots: `shots/home-<scene>-<1280|390>.png` (six scenes, both gate
widths) and `shots/home-<scene>-1280-reduced.png` (the `prefers-reduced-motion`
end states). Scene names: `start`, `record`, `commit`, `reveal`, `score`,
`board`.

## What changed

| File | Role |
| --- | --- |
| `site/app/page.tsx` | server component: picks the first Wave 1 question, derives the four frozen lines, hashes the payload, reads the counts and the pre-open event, renders the ledger |
| `site/components/home-ledger.tsx` | the one client component: markup + a single effect (refs, geometry cache, `render()` per frame, controls, reduced-motion, sound) |
| `site/components/home-ledger.module.css` | the page's stylesheet, CSS Modules, tokens prefixed `--l-` |
| `site/README.md` | route table + a short "The home page" section |
| `shots/` | review screenshots |

`app/layout.tsx` and `app/globals.css` are untouched. The module CSS is loaded
only by `/` (board/html links only the shared stylesheet chunk), every class is
hashed, and the four `:global()` rules are anchored on `.page:has(.ledger)` — a
page that does not render the ledger cannot inherit them. `/board`, `/docs`,
`/questions`, `/about`, `/evidence` are byte-identical to before apart from the
build stamp.

## What is real, what is labelled sample

- **Question card (scene 01)**: first Wave 1 row of `build/questions.json`,
  `btcusdt-close-45000-20261225`. Source, threshold and window are derived from
  the question's `resolution_source` and `resolution_rule`, not typed by hand:
  `Gate.io · BTC/USDT · 1D closed candle`, `close ≥ 45,000.00 USDT`,
  `2026-12-24 00:00–23:59 UTC`.
- **Record lines (scenes 02, 03)** are the same four values, so the claim scene
  cuts the real question into its frozen fields.
- **Payload hash (scenes 03, 04)**: sha-256 of the payload JSON the card shows
  (`id`, `title`, `opens_at`, `closes_at`, `resolution_source`,
  `resolution_rule`), computed at build time. The committed hash and the
  revealed front face are the same value.
- **First-screen numbers**: `20` questions, `0` settled, testnet `674`, and the
  pre-open line `Wave 1 opens 17 Dec 2026, 00:00 UTC · 10 questions` — all from
  `status.json`.
- **72%, Brier 0.0784, Brier 0.0676** stay, labelled `· sample` exactly as in
  the prototype. The store holds 0 forecasts and 0 settlements, so there is no
  real score to show yet.

## Visually identical to the prototype

Paper `#FBFAF7`, ink `#111`, one signal green `#0B6E4F`; the same type step
(clamp sizes), rules, pills, stamps and card metrics. Scene heights (100/200/
200/200/170/100vh), the 76 % resolve point, the sticky stage, the left rail
(dots, numbers, fill, past/active states), the grid lines, the strike, the
field snap-ins, DRAFT→READY, the 64-hex typewriter, the COMMITTED / REVEALED
stamps, the rotateY flip, the 72 % count-up, the seeded 130-dot canvas
(identical dot field, same seed), the caption fade, the top label position and
the bottom-right control cluster. Arrow keys, `R`, `M`, the rail links and the
count all behave as in the demo. Reduced motion collapses every scene to one
screen and paints the finished frame (full hash, stamps, 72 %, 0.0676).

## Deliberate differences from the prototype

1. **Top bar**: `motion prototype, not final` is gone. It now reads
   `TaoTell — testnet · NetUID 674`, with the pre-open line and three quiet
   links (`Board`, `Docs`, `GitHub`) on the right. Below 760 px the pre-open
   line moves to the hero so the bar stays one row.
2. **Stats band** on the first screen (questions / settled / testnet NetUID) —
   requested; the demo has no numbers band.
3. **The shared header and footer step aside** on `/` so the demo's top bar is
   the only chrome. The site's build stamp convention moves into the closing
   frame (`… build <status.generated_at>`), which is what `check-build` asserts.
4. **Hero card foot**: `0x7f3a…c19d / payload sealed` became
   `closes 2026-12-23 12:00Z / 0 forecasts` — the real question is pre-open, so
   claiming a sealed payload there would be false. A quiet
   `Read the question record →` links to `/questions/<id>`.
5. **Claim text** now argues about the real threshold (45k) instead of the
   demo's 100k, so scenes 02–04 describe the same question as scene 01.
6. **Commit scene** carries one small note: the store holds no committed
   forecast yet and the hash is sha-256 of the lines on the card. Hidden below
   760 px (it would push the card out of the pinned frame); the closing frame
   repeats the disclosure.
7. **Closing frame** buttons are real links (`/board`, `/mine`) and the
   "Demo only · neither button is wired up" line is gone; it reads
   `20 questions scheduled · 0 settled … the 72% and 0.0676 numbers are samples`
   plus the testnet/licence/repository/build line.
8. **Sound control added** (the demo has no sound): default off, creates an
   AudioContext only when turned on, two quiet Web Audio clicks (hash complete,
   stamp land). No assets, no requests.
9. Under 760 px "Reduced motion" shortens to "Motion" (accessible name stays
   "Reduced motion") so the five controls fit 390 px; under 400 px they tighten
   again so 360 px also fits.

## Checks run

- `npm run typecheck` clean; `npm run build` emits the static export;
  `npm test` green (20 questions/43 pages, all internal links resolve, one
  `<h1>` per page, no milestone jargon, 28 unit tests).
- 1280×800 and 390×844: `document.scrollWidth - innerWidth == 0` on every
  scene; six scenes reachable by scroll and by `ArrowRight` (position trace
  `1,2,3,4,5`); rail count/active states track; no console errors or page
  exceptions on load, on every scene, on toggle, on rail jump, on replay.
- Reduced motion (emulated `prefers-reduced-motion: reduce`): `data-reduced`
  flips, each scene collapses to 100 svh, hash length 64, 72 %, 0.0676 all
  painted with no scroll travel. Toggling `M` overrides the OS setting both
  ways.
- No clipping at 1280×800/720/650 or 390×844/740/667 (stage content stays
  inside the pinned frame).

## Still needs polish / decisions for the owner

1. **Grain.** The prototype has no grain layer — no SVG noise, no gradient, no
   filter in `styles.css`. I did not invent one, because that would make the
   build differ from the 底稿. If grain is wanted it is a one-rule addition
   (fixed `fractalNoise` SVG at ~2–3 % opacity over the paper); say the word and
   it goes in behind the content.
2. **Sound.** Confirm the two clicks and the "Sound" label are the right
   treatment; the demo only documented Replay / Reduced motion.
3. **761–980 px.** The bar falls to two rows there (60 px) because the pre-open
   sentence and the links do not share a line. It clears the stage padding, but
   it is the tightest layout in the range. Shortening the sentence to
   `Wave 1 opens 17 Dec · 10 questions` would hold it to one row.
4. **Short phones (390×667).** Nothing clips, but the fixed controls overlay
   the last lines of the hero / commit scenes. The demo has the same edge; if
   it matters, raise the stage's bottom padding under `max-height: 700px`.
5. **Scene 03 is the one honest fiction.** It animates a COMMITTED stamp for a
   question that is still pre-open. The desktop note says so; if you want the
   stamp to read something weaker (`Prepared`, `Illustration`), that is a copy
   change, not a layout change.
6. **Mid-transition frames** still show two half-scenes and a band of paper, by
   design (prototype's known rough edge). In motion it reads as a page slide.
7. **Hero card link.** `Read the question record →` is an addition for real
   navigation; it is the only element in the card that is not in the 底稿.
