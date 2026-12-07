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
| `site/app/page.tsx` | server component: picks the Wave 1 emission-sum question, derives the four frozen lines and the close/resolve foot, hashes the payload, reads the counts and the pre-open event, renders the ledger |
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

- **Question card (scene 01)**: the Wave 1 emission-sum question,
  `sn22-emission-295-20261224`. Everything on the card is derived from that
  question's own fields, never typed:
  - source `SubtensorModule.Emission · netuid 22` (the exporter's `network.source`)
  - threshold `emission sum ≥ 295.00 TAO` (the rule's `295000000000 rao` ÷ 1e9)
  - window `2026-12-17 00:00 → 2026-12-23 12:00 UTC` (`opens_at` → `closes_at`)
  - foot `closes 2026-12-23 12:00Z` / `resolves 2026-12-24 00:00Z`
  - the title's trailing ` at 2026-12-24T00:00:00Z?` is lifted out of the
    sentence (the resolve instant is already in the foot) so the card never
    repeats a raw ISO string.
- **Record lines (scenes 02, 03)** are the same four values, so the claim scene
  cuts the real question into its frozen fields.
- **Payload hash (scenes 03, 04)**: sha-256 of the payload JSON the card shows
  (`id`, `title`, `opens_at`, `closes_at`, `resolution_source`,
  `resolution_rule`), computed at build time. The committed hash and the
  revealed front face are the same value.
- **First-screen numbers**: `20` questions, `0` settled, testnet `674`, and the
  one-line pre-open line `Pre-open · Wave 1 opens 17 Dec 2026 · 10 questions` —
  all from `status.json`.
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

1. **Top bar**: `motion prototype, not final` is gone. It reads
   `TaoTell — testnet · NetUID 674` on the left and three quiet links (`Board`,
   `Docs`, `GitHub`) on the right, 30 px apart. The pre-open line lives on the
   first screen under the stats band as one short line, so the bar never holds
   two competing groups.
2. **Stats band** on the first screen (questions / settled / testnet NetUID) —
   requested; the demo has no numbers band.
3. **The shared header and footer step aside** on `/` so the demo's top bar is
   the only chrome. The site's build stamp convention moves into the closing
   frame (`… build <status.generated_at>`), which is what `check-build` asserts.
4. **Hero card foot**: `0x7f3a…c19d / payload sealed` became
   `closes 2026-12-23 12:00Z / resolves 2026-12-24 00:00Z` — the real question is
   pre-open, so claiming a sealed payload there would be false, and the two
   instants audit the window line above them. A quiet
   `Read the question record →` links to `/questions/<id>`.
5. **Claim text** now argues about the real threshold, so scenes 02–04 describe
   the same question as scene 01.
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
3. **Short phones (390×667).** Nothing clips, but the fixed controls overlay
   the last lines of the hero / commit scenes. The demo has the same edge; if
   it matters, raise the stage's bottom padding under `max-height: 700px`.
4. **Scene 03 is the one honest fiction.** It animates a COMMITTED stamp for a
   question that is still pre-open. The desktop note says so; if you want the
   stamp to read something weaker (`Prepared`, `Illustration`), that is a copy
   change, not a layout change.
5. **Mid-transition frames** still show two half-scenes and a band of paper, by
   design (prototype's known rough edge). In motion it reads as a page slide.
6. **Hero card link.** `Read the question record →` is an addition for real
   navigation; it is the only element in the card that is not in the 底稿.

## Revision — owner review round

Five items from the screenshot review, all fixed and re-shot:

1. **Year / formatting.** No `20026` string exists in the build (`grep` of
   `build/`, `site/out/` and the live DOM is empty); what the card showed was the
   exported title's raw `2026-12-24T00:00:00Z` clause wrapping across lines. That
   clause is now lifted out of the card sentence and the instant appears only in
   the formatted rows, so no raw ISO string survives anywhere on the card. Every
   instant is formatted by one helper (`2026-12-23 12:00` / `2026-12-23 12:00Z`).
2. **Self-contradicting card.** The card is now `sn22-emission-295-20261224`
   (the emission-sum question the owner named; the exporter calls netuid 22
   "Desearch"). Window `2026-12-17 00:00 → 2026-12-23 12:00 UTC`, close
   `2026-12-23 12:00Z`, resolve `2026-12-24 00:00Z` — all three read from the
   question's `opens_at` / `closes_at` / `resolves_at`, none typed. The old
   exchange question is gone because its title named a candle open *after* its
   close, which read as a contradiction.
3. **Control cluster.** The buttons were 16 px boxes, not the demo's 10 px text:
   the scoped reset `.ledger button { font: inherit }` out-specified `.ctl` and
   `.btn` and reset their font shorthand. The resets are now `:where()` (zero
   specificity), so `REPLAY / SOUND / REDUCED MOTION` render at the prototype's
   size (≈26 px tall) and the closing-frame buttons are demo-sized too.
4. **Grid weight.** The lines were the prototype's 7.5 % black (measured:
   identical pixels in both screenshots, 230 vs paper 250). Lowered to 4.5 %
   per the feedback, which is deliberately lighter than the 底稿 — the grid now
   sits at "barely there".
5. **Top bar crowding.** The pre-open sentence left the bar; the bar is status
   left / links right with 30 px gaps, one row from 360 to 1440. The pre-open
   line is now a single short line under the stats band at every width.

Re-verified after the changes: `npm run typecheck`, `npm test` (43 pages,
links/h1/jargon + 28 unit tests), no horizontal overflow at 360–1440, all six
scenes reachable by scroll and arrows, no console errors, no scene clipped at
1280×800/720/650 or 390×844/740/667, and the card's text checked against the
question JSON (opens/closes/resolves match).
