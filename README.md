<p align="center"><img src="site/public/assets/logo.svg" width="88" height="88" alt="TaoTell logo: an abstract eye with an orange star"></p>
<h1 align="center">TaoTell</h1>
<p align="center"><strong>A public forecast record for Bittensor.</strong><br>
Every claim is hashed before the fact and scored after it.</p>
<p align="center">
  <a href="https://taotell-site.vercel.app"><strong>Live site</strong></a> ·
  <a href="https://taotell-site.vercel.app/board">Board</a> ·
  <a href="https://taotell-site.vercel.app/docs">Docs</a> ·
  <a href="docs/evidence/g1.md">Evidence</a>
</p>

<p align="center">
  <img alt="License: Apache 2.0" src="https://img.shields.io/badge/License-Apache--2.0-0b6e4f?style=flat-square">
  <img alt="Subnet: NetUID 674" src="https://img.shields.io/badge/Subnet-NetUID%20674-0b6e4f?style=flat-square">
  <img alt="Python 3.11 and 3.12" src="https://img.shields.io/badge/Python-3.11%20%7C%203.12-0b6e4f?style=flat-square">
  <img alt="Site: Next.js static export" src="https://img.shields.io/badge/Site-Next.js%20static%20export-0b6e4f?style=flat-square">
  <img alt="Status: testnet" src="https://img.shields.io/badge/Status-testnet-111111?style=flat-square">
</p>

<p align="center"><img src="docs/assets/hero-home.png" alt="The TaoTell home page: 'Forecasts, marked by reality' over the Bittensor chrome scene, with live build telemetry injected from the same export as the board"></p>
<p align="center"><sub>The landing page — one scroll story from a question to a scored forecast.</sub></p>

**Contents** · [What it is](#what-it-is-and-what-it-is-not) · [At a glance](#at-a-glance) · [How it works](#how-it-works) · [Quickstart](#quickstart) · [Loops](#validator-and-miner-loops) · [Data and evidence](#data-and-evidence) · [Deploy](#deploying-the-read-only-site) · [Tests](#tests-and-lint) · [Layout](#layout)

## What it is, and what it is not

TaoTell is a prediction subnet on Bittensor: miners submit one probability per
question, validators score those forecasts against delayed ground truth, and
weights and emissions reward calibration. The web board is a read-only window
into the subnet; the miner entry point is the CLI.

| What it is | What it is not |
| --- | --- |
| A Track 1 subnet: forecasts are the digital commodity; miner, validator, weights and emissions are the core. | Not a betting platform. No user funds, no outcome tokens, no order book. |
| A public board and API: questions, consensus probabilities, settlements and track record. The board is read-only and the API is GET-only. | Not a market dashboard, chat app or TUI. No self-built wallet, staking or trading — Bittensor primitives only. |
| A miner entry point in two paths: the CLI (always works) and a browser signing console that signs canonical Commit/Reveal records with the hotkey in the Polkadot.js extension and exports a receipt. | No custody anywhere: the console holds no key material, signs only with the hotkey the user connects, and never submits on the user's behalf. |
| A reproducible evidence system: every question, submission and score is a signed record with a hash, and the store verifies as a journal. | No server-side signing and no seed phrase in the browser. |

## At a glance

| Fact | Detail |
| --- | --- |
| **Network** | Testnet **NetUID 674** is registered. The validator is UID 0; the frozen live snapshot holds six bootstrap miners (UID 1-6). |
| **Questions** | Thirty schema-2 questions live in `data/questions`: twenty tournament questions in two waves, plus five two-question daily rounds (9, 10, 14, 15 and 16 Dec 2026). The build/board renders the current settled and scored counts from the record store; a settled round with no forecasts is counted as settled, not scored. |
| **Waves** | Wave 1 opens 2026-12-17T00:00Z; wave 2 opens 2026-12-24T00:00Z. |
| **Daily rounds** | Each round opens 00:05Z and settles the same day on testnet netuid 674: closes 12:00Z, reveals until 13:00Z, resolves 15:00Z. A round whose commit/reveal window was missed settles truthfully with zero forecasts (no placeholder score). |
| **Evidence** | [G1](docs/evidence/g1.md): registration, on-chain weights, one settled question. [G2](docs/evidence/g2.md): six-question runtime run, 18 scores, 6 evidence joins, weights revealed. |
| **Live** | <https://taotell-site.vercel.app> — static, read-only, no CDN, font or environment secret. |
| **License** | Apache License 2.0, Python 3.11-3.12. |

## Hackathon submission

TaoTell is built from scratch during the **2026 Bittensor Global Hackathon**
(first commit 2026-12-06): no pre-existing code for this project, no prior
awards, and no fork of another subnet. The subnet runs on testnet **NetUID 674**
with twenty tournament questions and five two-question daily rounds that settle
the same day, and the evidence is reproducible from this repository: G1 (registration, on-chain weights, one settled question) in
[`docs/evidence/g1.md`](docs/evidence/g1.md) and G2 (six-question runtime run,
18 scores, 6 evidence joins, weights revealed) in
[`docs/evidence/g2.md`](docs/evidence/g2.md).

The narrative is in [`docs/pitch.md`](docs/pitch.md) and the recording plan is
in [`docs/video-script.md`](docs/video-script.md). The remaining HackQuest form
fields (project URL, demo video link, prize wallet) are maintained outside this
repository.

## How it works

<p align="center"><img src="docs/assets/architecture.svg" alt="Architecture: four stages from sealed questions to miner commit and reveal, validator resolution and Brier scoring, and stake-weighted set_weights; the signed record store feeds the board, the GET-only JSON API and taotell verify --all"></p>

Four stages, one append-only record: questions are sealed before they open,
miners commit a hash and reveal behind it, the validator resolves and scores,
and only then does the chain see a weight vector. Nothing is rewritten on the
way through — corrections append.

- **Solid arrow — signed record.** Commit, Reveal, Resolution and Score are
  sr25519-signed and appended to `data/journal.jsonl`.
- **Dashed arrow — read-only read.** The board, the JSON API and
  `taotell verify --all` read the store and never write to it.
- The mechanism itself is in [`docs/mechanism.md`](docs/mechanism.md) and
  `src/taotell/subnet/`.

1. **Questions.** Twenty tournament schema-2 questions in `data/questions`, in
   two waves, plus two-question daily rounds that settle the same day; each
   with a source, a threshold, a window and a resolution rule.
2. **Miners.** Commit `sha256(canonical_json(...))` before `closes_at`, then
   reveal the probability and nonce before `reveal_ends_at`.
3. **Validator.** Resolve at `resolves_at` from a pinned block or a closed
   Gate.io candle, move the resolution `proposed → dispute window → finalized`,
   and write an integer Brier score per miner.
4. **Chain.** On Bittensor testnet NetUID 674, push the stake-weighted
   `set_weights` vector once per weight interval; emissions follow the weights.

## Quickstart

Requires Python 3.11-3.12 and [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run taotell --version
uv run taotell doctor --network test
uv run pytest -q
```

`python-socks[asyncio]` is a hard dependency: bittensor reaches the chain
through websockets, and a SOCKS system proxy fails without it.

### Read-only board and API

```bash
uv run taotell serve --data data --web web --port 8080
# http://127.0.0.1:8080/
```

`/questions`, `/questions/<id>`, `/questions/<id>/consensus`,
`/questions/<id>/records`, `/miners/<hotkey>`, `/miners/<hotkey>/calibration`
and `/health` return the contract envelopes. The same read-only API is frozen
for the static site as `site/out/api/health.json`, with the same envelope as
`taotell serve /health`.

<p align="center"><img src="docs/assets/board-questions.png" alt="The question board on the production build: 30 questions across two tournament waves and five daily rounds, with settled and scored counts from the record store"></p>
<p align="center"><sub>The question board on the production build — 30 questions, five daily rounds, with every question frozen with its rules, close time and consensus.</sub></p>

Export the JSON the site is built from, then build the site:

```bash
uv run taotell build-site --data data --out build --format json
cd site && npm install && npm run build   # export -> next build -> site/out
cd site && npm test && npm run typecheck  # pages vs build/*.json, no dead links
```

`build/questions.json`, `build/questions/<id>.json`, `build/scores.json`,
`build/status.json` and the frozen `build/api/health.json` are the publish
contract; `site/` (Next.js App Router, static export) renders them at build
time. The data export is deterministic for a given store and clock; `--now
2026-12-06T00:00:00Z` pins the observation instant for a reproducible build,
while a production build without it carries the real build time (the check
script rejects the old pinned value).

The old plain-HTML site still builds for reference:

```bash
uv run python scripts/build_site.py --data data --out web --static-api
```

It is no longer the deployed artifact: production serves `site/out`.

### Miner CLI

Commit before close, reveal during the reveal window. The signing key comes
from a bittensor wallet on disk (`--wallet-name` / `--hotkey`, no mnemonic in
the shell) or, for a development chain only, from an sr25519 URI
(`--keypair-uri //Alice`; never a funded key, never a real secret).

```bash
uv run taotell miner commit --question sn58-uids-600-20261224 \
  --wallet-name <wallet-name> --hotkey <hotkey> --probability 0.72 \
  --reason "one sentence"
# prints submission_id and nonce: keep both, the reveal needs them

uv run taotell miner reveal --question sn58-uids-600-20261224 \
  --wallet-name <wallet-name> --hotkey <hotkey> --submission-id <printed-id> \
  --probability 0.72 --reason "one sentence" --nonce <printed-nonce>

uv run taotell miner status --hotkey <hotkey>
```

A commit is valid only before `closes_at`; a reveal only until
`reveal_ends_at`; a committed-but-unrevealed submission scores nothing and
cools the miner out of the next round.

## Validator and miner loops

The long-running processes live in `src/taotell/subnet/runtime.py`. The
validator captures the pinned snapshot or exchange candle at `resolves_at`,
moves the resolution `proposed -> finalized` through the dispute window, writes
Brier scores, and pushes the aggregate weight vector on chain at most once per
weight interval. State is append-only, so a restart does not duplicate scores
or weight transactions.

```bash
uv run taotell validator run --data data --network test --netuid 674 \
  --wallet-name taotell --hotkey validator --port 8091 \
  --dispute-seconds 7200

uv run taotell miner run --data data --validator-url http://127.0.0.1:8091 \
  --wallet-name miner --hotkey default --seed 1
```

The contract default dispute window is 24 hours. The tournament waves settle
with a 2-hour window (`--dispute-seconds 7200`) so a 12/24 question finalizes
by 02:00Z and scores land the same night.

## Data and evidence

- `data/questions/` - the 30 official schema-2 questions (20 tournament questions plus 10 daily rounds).
- `data/baselines/mainnet/9659014.json` - the sealed pinned mainnet baseline,
  with its sha256 and generation command recorded in the artifact.
- `data/attacks/` - raw results and `results.json` for the seven attack checks,
  all simulated and all passing: noise asserts zero weight for 50/50, sybil
  asserts coldkey splitting cannot increase weight, and collusion implements a
  minimal exact-vector clone-cluster cap.
- `data/records/`, `data/evidence/`, `data/journal.jsonl`, `data/events.jsonl`,
  `data/snapshots/test/` - the frozen real live-store snapshot the published
  board renders (30 questions, 10 settled daily rounds). Provenance is recorded
  in `data/PROVENANCE.md`; `uv run taotell verify --all --data data` verifies it
  offline.
- `data/demo/` - the demo dataset used for screenshots; it is not official.
- `data/archive/v1/` - the first demo run, kept for reference.
- `docs/evidence/g1.md` - the G1 chain run, fixed-code settlement and verify
  output.
- `docs/evidence/g2.md` - the G2 runtime run on six questions (five testnet
  threshold questions on netuid 674 plus one mainnet `Emission` formula
  question), 18 scores, 6 evidence joins, and the stake-weighted weights row
  revealed on chain (`Weights[674][0] = {"2": 0.5, "3": 0.5}`).

## Deploying the read-only site

`site/out/` is the deployed static build: HTML, one local stylesheet, inline-SVG
charts and the frozen `api/health.json`, with no external CDN, font or
environment secret. Production: <https://taotell-site.vercel.app> (Vercel
project `taotell-site`). [`deploy/vercel.md`](deploy/vercel.md) has the exact
deploy step — build `site/`, copy `site/out/` to a temporary directory with
`vercel.json`, deploy from there — because the repository root triggers Python
detection via `pyproject.toml` and a project-root `api/` directory is read as
Functions. `cleanUrls` gives extensionless URLs, and `vercel.json` redirects the
old `.html` links (`/questions/<id>.html`, `/track-record.html`,
`/how-it-works.html`, `/index.html`) to their new paths. The live Python API is
not deployed; the only frozen API file served is `api/health.json`.

## Tests and lint

```bash
uv run pytest -q          # unit, integration and e2e suites
uv run ruff check .
```

`uv run pytest -q` is offline by default: tests marked `live` are skipped
unless `TAOTELL_LIVE=1` is set explicitly (`TAOTELL_LIVE=1 uv run pytest -q -m live`).

## License

Apache License 2.0. The full text is in [`LICENSE`](LICENSE); the project
copyright notice and the third-party notices are in [`NOTICE`](NOTICE).

The runtime dependencies keep their own licenses: `bittensor` 11.3.8 and
`python-socks` 3.2.2 are both Apache-2.0, and their notices are preserved in
[`NOTICE`](NOTICE).

## Docs

- [Product](docs/product.md)
- [Interfaces (contract v2)](docs/interfaces.md)
- [Questions v2](docs/questions-v2.md)
- [Mechanism](docs/mechanism.md)
- [Runbook](docs/runbook.md)
- [Pitch](docs/pitch.md)
- [Demo video script](docs/video-script.md)
- [Demo script](docs/demo-script.md)
- [Site design](docs/site-design.md)
- [Evidence (G1, G2, price, attacks)](docs/evidence/)

## Layout

```text
docs/            product, interfaces, mechanism, questions, evidence
docs/assets/     README screenshots and the architecture diagram
src/taotell/
  subnet/        protocol, chain I/O, validator, miner, runtime
  mechanism/     questions, commit-reveal, Brier, settlement, records, attacks
  api/           read-only API, JSON exporter and legacy HTML renderer
build/           exported build/*.json (generated, not committed)
site/            Next.js site v2 (static export from build/*.json)
web/             legacy static board (not deployed)
wireframes/      screenshots and mockups
scripts/         build, evidence and dev/ops scripts
deploy/          deployment notes
data/            questions, baselines, records, attacks, demo
tests/           cross-cutting tests
```
