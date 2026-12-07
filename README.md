# TaoTell

A prediction subnet on Bittensor: miners submit one probability per question,
validators score those forecasts against delayed ground truth, and weights and
emissions reward calibration. The web board is a read-only window into the
subnet; the miner entry point is the CLI.

## Status

Testnet **NetUID 674** is registered. The validator is UID 0 and three clearly
labelled bootstrap miners are UID 1-3. Twenty official questions live in
`data/questions`: wave 1 opens 2026-12-17T00:00Z, wave 2 opens
2026-12-24T00:00Z. G1 evidence (registration, on-chain weights, one settled
question) is in [`docs/evidence/g1.md`](docs/evidence/g1.md); every later
result is recorded in [`docs/evidence/`](docs/evidence/).

## Hackathon submission

TaoTell is built from scratch during the **2026 Bittensor Global Hackathon**
(first commit 2026-12-06): no pre-existing code for this project, no prior
awards, and no fork of another subnet. The subnet runs on testnet **NetUID 674**
with twenty official questions, and the evidence is reproducible from this
repository: G1 (registration, on-chain weights, one settled question) in
[`docs/evidence/g1.md`](docs/evidence/g1.md) and G2 (six-question runtime run,
18 scores, 6 evidence joins, weights revealed) in
[`docs/evidence/g2.md`](docs/evidence/g2.md).

The narrative is in [`docs/pitch.md`](docs/pitch.md) and the recording plan is
in [`docs/video-script.md`](docs/video-script.md). The remaining HackQuest form
fields (project URL, demo video link, prize wallet) are maintained outside this
repository.

## What it is

- A Track 1 subnet: forecasts are the digital commodity; miner, validator,
  weights and emissions are the core.
- A public board and API: questions, consensus probabilities, settlements and
  track record. The board is read-only and the API is GET-only.
- A miner entry point in two paths: the CLI (always works) and a browser signing
  console that signs canonical Commit/Reveal records with the hotkey in the
  Polkadot.js extension and exports a receipt — no custody, no server-side
  signing, no seed phrase in the browser.
- A reproducible evidence system: every question, submission and score is a
  signed record with a hash, and the store verifies as a journal.

## What it is not

- Not a betting platform. No user funds, no outcome tokens, no order book.
- No self-built wallet, staking or trading. Bittensor primitives only.
- Not a market dashboard, chat app or TUI.
- No custody anywhere: the browser console holds no key material, signs only
  with the hotkey the user connects, and never submits on the user's behalf.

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

Commit before close, reveal during the reveal window. `--keypair-uri` is an
sr25519 keypair URI (a dev URI or a mnemonic; never commit a real secret).

```bash
uv run taotell miner commit --question sn58-uids-600-20261224 \
  --keypair-uri <sr25519-uri> --probability 0.72 \
  --reason "one sentence" --nonce <nonce>

uv run taotell miner reveal --question sn58-uids-600-20261224 \
  --keypair-uri <sr25519-uri> --submission-id <id> \
  --probability 0.72 --reason "one sentence" --nonce <nonce>

uv run taotell miner status --hotkey <hotkey>
```

A commit is valid only before `closes_at`; a reveal only until
`reveal_ends_at`; a committed-but-unrevealed submission scores nothing and
cools the miner out of the next round.

### Validator and miner loops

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

- `data/questions/` - the 20 official schema-2 questions (wave 1 and wave 2).
- `data/baselines/mainnet/9659014.json` - the sealed pinned mainnet baseline,
  with its sha256 and generation command recorded in the artifact.
- `data/attacks/` - raw results and `results.json` for the seven attack checks.
  Every check is simulated, and `collusion` is reported as `not_implemented`.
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

Live-network tests are marked `live` and are opt-in:
`TAOTELL_LIVE=1 uv run pytest -q -m live`.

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
