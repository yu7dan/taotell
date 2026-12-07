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
| `/` | `app/page.tsx` + `components/home-ledger.tsx` | `status.json`, `questions.json` (the Wave 1 emission-sum question), `questions/<id>.json` |
| `/board` | `app/board/page.tsx` + client filter | `questions.json` |
| `/questions/[id]` | `app/questions/[id]/page.tsx` | `questions/<id>.json` |
| `/track-record` | `app/track-record/page.tsx` | `scores.json` |
| `/how-it-works` | `app/how-it-works/page.tsx` | `status.json` |
| `/docs` + nine doc pages | `app/docs/**` | static copy, `status.json` where a fact is live |
| `/evidence` | `app/evidence/page.tsx` | `status.json` (attacks, network, verify) |
| `/security`, `/faq`, `/glossary`, `/legal`, `/about` | `app/<route>/page.tsx` | static copy, `status.json` where a fact is live |
| `/mine` | `app/mine/page.tsx` + `components/mine-console.tsx` | `status.json`, `questions.json`, `questions/<id>.json` — client-side signing, no writes |
| `/api/health.json` | `scripts/export-api.mjs` | `build/api/health.json` from the live `/health` router |
| `/assets/logo.png`, `logo.svg` | `public/assets/` | the same paths the old site used |
| `404` | `app/not-found.tsx` | — |
| `/sitemap.xml`, `/robots.txt` | `app/sitemap.ts`, `app/robots.ts` | `PAGE_ROUTES` + question ids |

Nav and CTAs render from `lib/routes.ts` and are filtered by `MILESTONE`.
`npm test` fails on an internal link with no built page, a missing docs route,
missing page metadata, a second `<h1>`, or milestone jargon in page copy.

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
- The shared header and footer step aside on `/`; the closing frame carries the
  build stamp the footer prints on every other page.

## Docs set

Nine pages plus the overview, defined once in `DOCS_ROUTES`
(`lib/routes.ts`) and checked against every built docs page:

`/docs`, `/docs/quickstart`, `/docs/miner`, `/docs/validator`, `/docs/cli`,
`/docs/api`, `/docs/questions`, `/docs/settlement`, `/docs/verify`,
`/docs/changelog`.

`components/docs-nav.tsx` renders the same list in the sidebar of
`app/docs/layout.tsx`; `scripts/check-build.mjs` asserts every docs page links
all ten.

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
role, one shadow, colour set. Components in `components/`: nav, footer, docs
nav, card, stat, pill, table, timeline, code, callout, empty state, histogram,
CTA.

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
