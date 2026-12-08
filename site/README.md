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
| `/` | `app/(site)/page.tsx` + `components/home-ledger.tsx` | `status.json`, `questions.json` (the Wave 1 emission-sum question), `questions/<id>.json` |
| `/board` | `app/(site)/board/page.tsx` + client filter | `questions.json` |
| `/questions/[id]` | `app/(site)/questions/[id]/page.tsx` | `questions/<id>.json` |
| `/track-record` | `app/(site)/track-record/page.tsx` + `components/track-record-tabs.tsx` | `scores.json`, `status.json` (the wave that opens the leaderboard) |
| `/how-it-works` | `app/(site)/how-it-works/page.tsx` | `status.json` |
| `/docs` + nine doc pages | `app/(docs)/docs/**` | static copy, `status.json` where a fact is live |
| `/evidence` | `app/(site)/evidence/page.tsx` | `status.json` (attacks, network, verify) |
| `/security`, `/faq`, `/glossary`, `/legal`, `/about` | `app/(site)/<route>/page.tsx` | static copy, `status.json` where a fact is live |
| `/mine` | `app/(site)/mine/page.tsx` + `components/mine-console.tsx` | `status.json`, `questions.json`, `questions/<id>.json` — client-side signing, no writes |
| `/api/health.json` | `scripts/export-api.mjs` | `build/api/health.json` from the live `/health` router |
| `/assets/logo.png`, `logo.svg` | `public/assets/` | the same paths the old site used |
| `404` | `app/not-found.tsx` | — |
| `/sitemap.xml`, `/robots.txt` | `app/sitemap.ts`, `app/robots.ts` | `PAGE_ROUTES` + question ids |

Nav and CTAs render from `lib/routes.ts` and are filtered by `MILESTONE`.
`npm test` fails on an internal link with no built page, a missing docs route,
missing page metadata, a second `<h1>`, or milestone jargon in page copy.

## Shells

Two route groups, two shells. They keep their URLs; the group only decides
which chrome a page gets.

- `components/site-header.tsx` is the site header on every non-docs route
  (`app/(site)/layout.tsx`): 72px desktop / 60px mobile, max-width 1200, logo +
  wordmark, Product (Board, Track record, Run a miner), About (About, Evidence,
  Security and limits, FAQ), the Docs link, then GitHub. Product and About open
  on hover, click or keyboard; Docs is a single link and sits immediately before
  the GitHub icon. The active section is marked with a 2px underline;
  `/questions/*` counts as Product and `/glossary`, `/legal`, `/how-it-works`
  map to their nearest group. A menu near the right edge flips to open
  leftward, so a hidden menu can never widen the document.
  `components/site-footer.tsx` is the one footer on every route, marketing and
  docs alike: no logo and no tagline, four equal columns from `FOOTER_GROUPS`
  (Product: Question board, Track record, Run a miner; Docs: Docs map, Miner
  quickstart, CLI reference, JSON API, Verify a score; Trust: Evidence, Security
  and limits, Legal and licence; About: Why TaoTell, FAQ, Glossary), each gated
  by the same `live()` milestone as the header, then a hairline and two 13px
  note lines — the record/build stamp with the verify command, and the
  read-only testnet plus licence line. On `/` only the footer takes the
  ledger's paper surface; every other route keeps `--surface`.
- `app/(docs)/layout.tsx` — `components/docs-shell.tsx`: its own 56px docs
  header (logo + "TaoTell / Docs", a search field whose form submits to
  `/docs?q=`, and "Back to site"), then a 240px sidebar with the ten docs in
  Start / Reference / Trust, a 720px content column with a breadcrumb, a "Docs
  menu" toggle and previous/next, and a 200px table of contents generated from
  the page's own h2/h3. At 1200px and up all three columns show; 768–1199
  collapses the sidebar behind the toggle and hides the TOC; below 768 the
  sidebar is a drawer under the docs header and the TOC is a collapsible block.
  The footer is the one site footer. The docs pages keep their own `h1` and
  metadata.

## The home page

`/` is the ledger: six scroll scenes (start, record, commit, reveal, score,
board) on one sticky stage, driven by scroll position. The question card, the
record lines, the payload hash and the first-screen numbers all come from the
same build JSON as the board; only the 72% and 0.0676 are labelled samples. The
card's window, close and resolve lines are all computed from that one question's
`opens_at`, `closes_at` and `resolves_at` — the card carries no hand-written
instants.

- `components/home-ledger.tsx` is the one client component: a single effect
  collects refs, caches the scene geometry on resize and writes transforms from
  one `render()` per frame. Arrow keys step scenes; `R` replays; `M` toggles
  reduced motion; sound is off until the reader turns it on.
- `components/home-ledger.module.css` is the page's only stylesheet. CSS
  Modules hash every class and the tokens are prefixed `--l-`, so nothing here
  can reach another route. The few `:global()` rules are anchored on
  `.page:has(.ledger)`, which only `/` renders.
- `prefers-reduced-motion` collapses each scene to one screen and paints the
  finished frame (full hash, stamps, 72%, 0.0676) with no travel.
- The four long scenes are 240vh (hero and board stay 100vh) and each is three
  explicit beats driven by its own progress: record = strike the claim → fields
  land → Ready stamp; commit = payload writes (with the byte count) → hash types
  → Committed stamp; reveal = sheet turns → number resolves → Revealed stamp and
  Brier; score = dots fall → calibration curve forms → number settles. Every
  value is eased between beats; the last ~6% of each scene holds the end frame.
- Numbers use one mechanical counter: the stats band, the payload size, the
  percentage and the Brier score all step their digits from the same progress.
  Headlines reveal by line (clip-path + 24px rise, 80ms stagger) when a scene
  pins; card rows rise 2px with a 1px label rule drawn by `--u`; links draw
  their underline over 160ms; focus-visible is an ink ring. All of it is
  transform/opacity/clip-path, and reduced motion renders only the end state.
- The shared site header and footer are on `/` too; the scene rail and the
  scroll controls are the only extra chrome. The closing frame still carries the
  build stamp the footer prints on every page.
- Scale: the h1 is `clamp(88px, 12vw, 168px)` at `line-height: .92` and
  `letter-spacing: -.03em` (a 12vw mobile curve takes over under 760px so 360px
  has no overflow); section titles are `clamp(56px, 7vw, 108px)`; stats are
  `clamp(40px, 5vw, 64px)`; the record, commit and reveal cards are
  `clamp(440px, 40vw, 620px)` wide with 32–40px padding and 15–16px field text.
  Scene heights are 100vh (hero, board) and 240vh (record, commit, reveal,
  score); at 1280 every scene's main object is at least 440px tall.

## Track record

`/track-record` is one page with two tabs, Questions and Miners. The active tab
is in the URL (`?tab=miners`; Questions is the bare `/track-record`), so a link
can be shared, Back returns to the previous tab, and the state survives a
reload. `components/track-record-tabs.tsx` reads the parameter after hydration
and writes it with the History API — the static export needs no server route.

Questions keeps the scoreboard: the four stats, mean Brier per question, the
cumulative row and the arithmetic note. Miners renders the leaderboard table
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
- `scores.settled_questions === 0` is a real empty state, not a broken page.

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
