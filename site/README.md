# TaoTell site v2 (M1)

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
npm run build           # export + next build  ->  site/out
npm test                # pages vs build/*.json, dead links, one <h1> per page
npm run typecheck
```

`TAOTELL_NOW` pins the build instant (reproducible builds), `TAOTELL_BUILD_DIR`
points the app at a different export, `TAOTELL_DATA_DIR` at a different store.

## Routes in M1

| Route | Source | Data |
| --- | --- | --- |
| `/` | `app/page.tsx` | `status.json` |
| `/board` | `app/board/page.tsx` + client filter | `questions.json` |
| `/questions/[id]` | `app/questions/[id]/page.tsx` | `questions/<id>.json` |
| `/track-record` | `app/track-record/page.tsx` | `scores.json` |
| `/how-it-works` | `app/how-it-works/page.tsx` | `status.json` (network, sample settlement) |
| `/docs/quickstart` | `app/docs/quickstart/page.tsx` | `status.json` (chains, verify) |
| `/mine` | `app/mine/page.tsx` | `status.json` — explainer only, no signing |
| `404` | `app/not-found.tsx` | — |

Nav and CTAs render from `lib/routes.ts` and are filtered by `MILESTONE`. M1
cannot link to a route that does not exist yet: raise `MILESTONE` as `/docs/*`,
`/evidence`, `/miners` and the signing console land. `npm test` fails on an
internal link with no built page.

## Data contract

`lib/types.ts` names the JSON; `src/taotell/api/export.py` produces it. The
export reuses the API view models, so a page and a `/questions` response cannot
disagree. Fields worth knowing:

- `status.chains.scoring` and `status.chains.data` are two different networks
  (testnet NetUID 674 vs the question's `chain_id`), each with its genesis hash.
- `question.network.signable` is `false` when the question has no `chain_id`;
  contract v2 needs one before a signed commit can be built. The page says so.
- `status.last_settlement` is `null` until a resolution is final.
  `status.sample_settlement` is the published G1 evidence run and is labelled as
  a sample, never promoted to an official settlement.
- `scores.settled_questions === 0` is a real empty state, not a broken page.

## Design system

One token layer in `app/globals.css`: type scale, spacing scale, one radius per
role, one shadow, colour set. Components in `components/`: nav, footer, card,
stat, pill, table, timeline, code, callout, empty state, histogram, CTA.

Gates: no horizontal overflow at 1280 or 390; tables stack into labelled rows
below 640px; long hashes and commands wrap (`overflow-wrap: anywhere`); focus
states are visible; reduced motion is respected.

## Not in M1

Docs set, `/evidence`, `/security`, `/about`, `/changelog` (M2); extension
signing, `/miners`, `/validate` (M3); `/status`, redirects, deploy switch (M4).
The Vercel deploy still serves `web/`; nothing here changes it.
