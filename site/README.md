# TaoTell site v2

Next.js App Router + TypeScript, fully static (`output: "export"`). The app owns
the pages; the Python record store owns the numbers. At build time the app reads
`../build/*.json` written by `taotell build-site --format json` — no database, no
runtime data call, no client-side fetch for page content.

```
record store (data/, signed JSON)
        │  uv run taotell build-site --data data --out build --format json
        ▼
build/questions.json, build/questions/<id>.json,
build/scores.json, build/status.json
        │  npm run build
        ▼
site/out  (static HTML/CSS/JS)
```

## Commands

```bash
npm install
npm run export:data     # uv run python ../scripts/build_site.py --format json
npm run dev             # export + next dev
npm run build           # export + next build + export:api  ->  site/out
npm test                # test:unit, then pages vs build/*.json, docs set, links, h1, jargon
npm run test:unit       # canonical fixtures + console decisions (node --test)
npm run typecheck
```

`TAOTELL_NOW` pins the build instant (reproducible builds), `TAOTELL_BUILD_DIR`
points the app at a different export, `TAOTELL_DATA_DIR` at a different store,
`TAOTELL_OUT_DIR` at a different static output for `export:api`.

`npm run export:api` copies the Python exporter's `build/api/health.json` to
`out/api/health.json` byte for byte. That is the only frozen API file the
deploy serves, and it uses the same `GET /health` envelope as `taotell serve`
(`vercel.json` sets `outputDirectory: "out"` and `cleanUrls: true`).

## Routes

| Route | Source | Data |
| --- | --- | --- |
| `/` | `home/index.html` (static Lumen page) + `scripts/build-home.mjs` | counts, snapshot date, mean Brier and chart series injected from `status.json`, `scores.json` and `api/health.json`; build stamp from `status.json` |
| `/board` | `app/(lumen)/board/page.tsx` + client filter | `questions.json`, `api/health.json` for the stat cards |
| `/questions/[id]` | `app/(site)/questions/[id]/page.tsx` | `questions/<id>.json` |
| `/track-record` | `app/(site)/track-record/page.tsx` + `components/track-record-tabs.tsx` | `scores.json`, `status.json` (the wave that opens the leaderboard) |
| `/how-it-works` | `app/(site)/how-it-works/page.tsx` | `status.json` |
| `/docs` + nine doc pages | `app/(docs)/docs/**` (Lumen docs shell) | static copy, `status.json` where a fact is live |
| `/evidence` | `app/(site)/evidence/page.tsx` | `status.json` (attacks, network, verify) |
| `/security`, `/faq`, `/glossary`, `/legal`, `/about` | `app/(site)/<route>/page.tsx` | static copy, `status.json` where a fact is live |
| `/mine` | `app/(site)/mine/page.tsx` + `components/mine-console.tsx` | `status.json`, `questions.json`, `questions/<id>.json` — client-side signing, no writes |
| `/api/health.json` | `scripts/export-api.mjs` | `build/api/health.json` from the live `/health` router |
| `/assets/logo.png`, `logo.svg` | `public/assets/` | the same paths the old site used |
| `404` | `app/not-found.tsx` (Lumen wrapper) | — |
| `/sitemap.xml`, `/robots.txt` | `app/sitemap.ts`, `app/robots.ts` | `PAGE_ROUTES` + question ids |

Nav and CTAs render from `lib/routes.ts` and are filtered by `MILESTONE`.
`npm test` fails on an internal link with no built page, a missing docs route,
missing page metadata, a second `<h1>`, or milestone jargon in page copy.

## Shells

One design language, three surfaces. The URLs never changed.

- `/` is a standalone static Lumen page in `home/`. It carries its own
  stylesheet, scene, GSAP/Lenis choreography and fonts; `scripts/build-home.mjs`
  copies the assets to `out/lumen/`, injects the build stamp and writes
  `out/index.html`. It is not a Next route, so client-side navigation from it is
  a full page load.
- Every Next route renders the same dark Lumen chrome. `app/(site)/layout.tsx`
  and `app/(lumen)/layout.tsx` both mount `components/lumen-header.tsx` +
  `components/lumen-footer.tsx` inside `.lumen-theme`; `app/lumen.css` maps the
  legacy tokens (`--ink`, `--bg`, `--surface`, `--accent`, …) onto the Lumen
  palette, so the older content components (tables, cards, callouts, the signing
  console) come out dark without a second stylesheet. `components/site-header.tsx`
  and `components/site-footer.tsx` are kept for reference but no longer mounted.
- `app/(docs)/layout.tsx` — `components/docs-shell.tsx`: the same floating nav
  and palette, plus a docs-specific 240px sidebar, search field, content column
  and TOC. The ten docs routes keep their own `h1` and metadata.

## The home page

`/` is the Lumen landing page: a Three.js chrome scene behind one scroll
story — hero (Forecasts, marked by reality) → statement → the three-stage
commit/reveal/score story → the bento and board console → evidence → FAQ → CTA.
The right-edge rail is the only in-page anchor navigation; the top nav contains
whole pages only.

- Source: `home/index.html`, `home/css/style.css`, `home/js/main.js`,
  `home/js/scene.js`. The Lumen MIT notice is in `home/LICENSE-LUMEN`.
- Build: `npm run build` = `export:data && next build && export:api &&
  node scripts/build-home.mjs`. The script asserts the four deploy-critical
  files (`out/index.html`, `out/api/health.json`, `out/assets/logo.png`,
  `out/sitemap.xml`) exist.
- Numbers on the home page are injected at build time from the same
  `build/status.json`, `build/scores.json` and `build/api/health.json` the board
  uses: questions, miners, records, settled and scored counts, cumulative mean
  Brier, snapshot date, area/console charts, bars and sample JSON all come from
  that export (for the committed snapshot: 30 questions / 6 miners / 239
  records / 10 settled / 6 scored / 36 scored forecasts / 0.3979 mean Brier).
  `scripts/check-build.mjs` fails if any home data attribute disagrees with the
  build data. The live board, track-record and frozen `api/health.json` read the
  same build's store.
- Runtime is self-hosted: Geist / Geist Mono / Instrument Serif in
  `home/fonts`, GSAP + ScrollTrigger + SplitText + Lenis + Three.js (and the
  four postprocessing addons) under `home/vendor`. The page makes no
  third-party request; `scripts/check-build.mjs` rejects any external script.
- `js/main.js` and `js/scene.js` read `prefers-reduced-motion: reduce` and keep
  the stage logic without the travel. The final legal row carries the build
  stamp injected at build time.

## Track record

`/track-record` is one page with two tabs, Questions and Miners. The active tab
is in the URL (`?tab=miners`; Questions is the bare `/track-record`), so a link
can be shared, Back returns to the previous tab, and the state survives a
reload. `components/track-record-tabs.tsx` reads the parameter after hydration
and writes it with the History API — the static export needs no server route.

Questions keeps the scoreboard: the four stats (settled questions, scored
questions, scored forecasts, miners scored), mean Brier per scored question, the
cumulative row and the arithmetic note. A zero-forecast settlement is shown as
settled but not scored, never as a fake score row. Miners renders the leaderboard table
with its real column headers and, while the store has no miners, an empty state
inside the table: "No miners registered yet. Wave 1 opens 17 Dec 2026." (the
wave and date come from `status.next_event`). The table is not a blank box at
390 either: the header labels stay visible above the empty row.

## Docs set

Nine pages plus the overview, defined once in `DOCS_ROUTES`
(`lib/routes.ts`) and checked against every built docs page:

`/docs`, `/docs/quickstart`, `/docs/miner`, `/docs/validator`, `/docs/cli`,
`/docs/api`, `/docs/questions`, `/docs/settlement`, `/docs/verify`,
`/docs/changelog`.

`lib/routes.ts` also groups them as `DOCS_GROUPS` (Start / Reference / Trust)
for the sidebar, and `DOCS_ORDER` for breadcrumbs and previous/next;
`scripts/check-build.mjs` asserts every docs page links all ten.

## Data contract

`lib/types.ts` names the JSON; `src/taotell/api/export.py` produces it. The
export reuses the API view models, so a page and a `/questions` response cannot
disagree. Fields worth knowing:

- `status.chains.scoring` and `status.chains.data` are two different networks
  (testnet NetUID 674 vs the question's `chain_id`), each with its genesis hash.
- `question.network.signable` is `false` when the question declares no
  `chain_id`; contract v2 needs one before a signed commit can be built. The
  page says so. Price questions declare `chain_id` as their record domain, so
  the card shows the venue as the value source and the network as the signature
  domain, separately.
- `status.last_settlement` is `null` until a resolution is final.
  `status.sample_settlement` is the published G1 evidence run and is labelled as
  a sample, never promoted to an official settlement.
- `scores.scored_questions === 0` is the real empty state (no scored forecasts),
  not a broken page. `scores.settled_questions` counts every finalized
  resolution (including zero-forecast rounds) and must equal
  `status.counts.settled`; `scores.scored_questions` counts the settled subset
  with at least one score and matches `per_question` / `cumulative` /
  `status.counts.scored_questions` / `health.data.scored_questions`.
  `scores.scores` counts scored forecasts (rows), never questions. A settled
  round with no forecasts stays in `settled_questions` only — no fake score row
  is written — and the track-record page says so explicitly.

## Design system

One token layer in `app/globals.css`: type scale, spacing scale, one radius per
role, one shadow, colour set. Components in `components/`: site header, site
footer, docs shell, card, stat, pill, table, timeline, code, callout, empty
state, histogram, CTA.

Gates: no horizontal overflow at 1280 or 390; tables stack into labelled rows
below 640px; long hashes and commands wrap (`overflow-wrap: anywhere`); focus
states are visible; reduced motion is respected.

## The signing console

`/mine` is a signing surface, not a submitter. `components/mine-console.tsx`
builds the canonical Commit/Reveal body with `lib/canonical.ts`, shows the
decoded payload and its exact bytes, asks the Polkadot.js extension to sign them
with the signing account (`signRaw`, bare payload bytes, no `<Bytes>` wrapper),
and downloads a receipt. Nothing is fetched, posted, stored in the browser or
signed on a server.

The record timestamp is frozen per input set (`signingKey`/`signingAttempt` in
`lib/mine.ts`), so the bytes on screen, the bytes `signRaw` receives and the
bytes the receipt seals are the same record: no rebuild at click time. A click
after `closes_at` is refused by `signingTimeProblem`, and the CLI refuses the
same receipt on arrival, so the preview cannot promise a window the store will
reject.

`lib/canonical.ts` must match `taotell.subnet.canonical` byte for byte. The
contract is `../tests/fixtures/canonical/*.json`: Python writes them
(`uv run python tests/mechanism/canonical_fixtures.py`), the Python test checks
them against the real `build_commit`/`build_reveal`, and
`tests/canonical.test.ts` reproduces them. Regenerate the fixtures only when the
contract itself changes, then run both suites.

The receipt is stored by the CLI, which re-verifies everything:

```bash
taotell miner submit --file taotell-commit-<question>-<id>.json --store <path>
```

That command is the arrival-time gate, not just a format check: `created_at` is
signed by the miner and therefore not evidence of when the signature was made,
so a commit that reaches the store after `closes_at` (plus
`ARRIVAL_TOLERANCE_MINUTES`, two minutes of clock drift) and a reveal that
arrives after `reveal_ends_at` are refused. A refused receipt exits 1 with a
stable `code`; usage errors stay 2.

## Not live yet

`/miners`, `/miners/[hotkey]`, `/validate` and `/status` are not in this build.
Production now deploys `site/out`; `vercel.json` redirects the old `.html`
URLs, so `/` no longer serves the legacy `web/` tree.
