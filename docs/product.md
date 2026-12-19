# TaoTell — A Prediction Subnet on Bittensor

Status: P0 not frozen; review blockers being fixed · 2026-12-06

## One line

A public prediction arena: one probability per question, settled in public against named data sources: a pinned chain block or a named exchange candle. Miners with good long-run calibration earn rewards, and readers get a probability with a track record.

## Product layers (order matters)

1. **Subnet layer (the product)**: miner, validator, protocol, weights, emissions, testnet NetUID. This is what Track 1 judges.
2. **Mechanism layer**: questions, commit-reveal, Brier, aggregation, settlement, anti-gaming. This is the 30% mechanism score.
3. **Product layer (the window)**: web board, question detail, track record, mechanism page, API. It lets judges and readers see the subnet; it is not the subnet.

One line: **subnet first, web second; the web cannot replace the subnet.**

## Non-goals

- No betting, no user funds, no outcome tokens.
- No rebuilding wallet, staking, or trading; use Bittensor primitives.
- No custody and no server-side signing: the browser signs with a hotkey the
  user connects and exports a receipt; the coldkey never enters the page.
- No order book, no self-built AMM, no liquidity pool.
- No market dashboard, no legacy site.
- No generic chat, image generation, or agent wrapper.
- No TUI. The user surface is web + API; the miner entry is a CLI.

## Language

- Repository docs, code comments, and commit messages: English.
- Product default copy: English. This is an international competition; the default UI must not contain Chinese.
- v1: no language switcher.
- If i18n is added later, Chinese is one locale behind the switcher, stored in locale files, never hardcoded in components or in the default UI.

## Three user types

| User | Entry | What they do |
|---|---|---|
| Reader (default) | Web, no login | See questions, current consensus, track record, settlements |
| Forecaster (miner) | CLI + API | Pull questions, submit probability and reason, see calibration, earn emission |
| Validator/operator | Validator program + backend | Settle, score, set weights, handle disputes |

## Three core pages + one mechanism page

The web is the window, not the subnet. Without the subnet layer (miner/validator/weights), these pages are an empty shell.

### 1. Board

First screen, sorted by close time. Each row:

- question title
- category (subnet growth / concentration / validators / emission / price)
- close time
- current consensus probability (large number)
- number of participating miners
- status (open / locked / resolved / void)

The first screen states what the product is in one sentence. No marketing copy.

### 2. Question

- large consensus probability + dispersion
- distribution of miner forecasts (histogram)
- five settlement rules: `source / anchor / rule / window / void conditions`
  (the first four are a table; void conditions are a separate block)
- timeline: open → close → resolve → score
- after settlement: outcome, each miner's score, reason hashes
- miner entry: two paths, same records. The CLI (`taotell miner commit` /
  `taotell miner reveal`) always works. The browser console (`/mine`, M3) builds
  the canonical Commit/Reveal record, has the Polkadot.js extension sign it with
  the hotkey, and exports a signed receipt; the miner submits the receipt with
  `taotell miner submit --file receipt.json`. There is no forecast extrinsic, no
  write API and no custody, so the board stays read-only and the API GET-only.

### 3. Track record

- calibration curve (predicted probability vs observed frequency)
- Brier score over time
- hit rate by category
- miner leaderboard (minimum question count)
- reproducible records for every historical question

### 4. How it works

- four-step mechanism diagram: question → commit → resolve → score
- results of seven attack tests: honest / lazy / copy / collusion / sybil / stale / noise
- testnet NetUID and runtime status
- statement that thresholds and reference lines are chosen by this project

## Question model

Every question is frozen before it opens:

```json
{
  "id": "sn42-uids-450-20261213",
  "title": "Will CADmind reach 450 registered UIDs at 2026-12-13T00:00:00Z?",
  "category": "subnet-growth",
  "opens_at": "2026-12-07T00:00:00Z",
  "closes_at": "2026-12-12T12:00:00Z",
  "reveal_ends_at": "2026-12-12T18:00:00Z",
  "resolves_at": "2026-12-13T00:00:00Z",
  "resolution_source": {
    "kind": "chain",
    "chain_id": "test",
    "pallet": "SubtensorModule",
    "item": "SubnetworkN",
    "netuid": 42
  },
  "resolution_anchor": {
    "kind": "block_time",
    "chain_id": "test",
    "at": "2026-12-13T00:00:00Z",
    "selection": "first_block_at_or_after"
  },
  "resolution_rule": {
    "kind": "threshold",
    "unit": "uids",
    "op": ">=",
    "threshold": 450
  },
  "void_conditions": [
    { "kind": "netuid_missing", "netuid": 42, "at": "anchor" }
  ]
}
```

Lifecycle: `draft → open → locked → resolving → resolved → archived`
Exception: `resolving` longer than 2 hours → `void`, handled by `void_conditions`.

## Mechanism

### Submission

- probability `probability_bp ∈ [0,10000]`, integer basis points (contract v2 stores no floats)
- one-sentence reason + reason hash
- commit-reveal: commit before `closes_at`, reveal before `reveal_ends_at`; no reveal = invalid; a committed-but-unrevealed submission triggers a one-round cooldown (the next wave of questions)

### Scoring

- per-question Brier: `(p - outcome)^2`, `outcome ∈ {0,1}`
- per-question score: `1 - Brier` (0 to 1)
- total: time-decayed weighted average
- weight = skill above the 50/50 floor × linear stake: `raw_weight = max(0, (decayed_score_bp - 7500) × effective_stake_tao)`.
  A 50/50 forecast (score 7500 bp) and anything worse earn zero weight; a zero-stake hotkey adds no weight. Effective stake is capped at 10,000 TAO. Exact-vector clone clusters are capped at their strongest member's raw weight, and unallocated weight is burned to UID 0.
- leaderboard threshold: at least N questions (v1: 5)
- versioned commits: each re-commit before `closes_at` is a new version; only the latest version is revealed and scored

### Aggregation

- "subnet consensus" = stake-weighted median (robust to outliers); when fewer than five miners or total stake is zero, use the unweighted median
- also publish: simple median, mean, dispersion (IQR)
- no single large stake decides consensus: each stake is capped at `max(1 TAO, 3 × median non-zero stake)`

### Anti-gaming

| Attack | Defense |
|---|---|
| lazy (empty submission) | no valid submission, no score |
| copy (copy a peer) | commit-reveal + submission similarity check |
| collusion (ring) | minimal exact-vector clone-cluster cap (clones together earn at most one copy); statistical near-clone detection is not implemented |
| sybil (many keys) | linear stake (no concave splitting gain) + registration cost + 10,000 TAO stake cap |
| stale (old answer) | close time + question version + server wall-clock/skew check |
| noise (random) | strict skill floor: 50/50 (7500 bp) and worse earn zero weight |
| honest | normal participation, rewarded by calibration |

## Settlement

- Chain questions: pin `chain_id`, `block_number`, and `block_hash`; the anchor is the first block at or after the stated UTC time. Read the exact pallet/item for the netuid; publish the snapshot file, state hash, and sha256. Wall-clock windows are not an anchor.
- Price questions: Gate.io daily candle whose open time is exactly the stated UTC date; `must_be_closed=true`; use the `close` field.
- Missing data: retry for 2 hours; still missing → VOID.
- Dispute: 24-hour window by default; the tournament waves use an explicit 2-hour window so a 12/24 question finalizes by 02:00Z. Anyone can submit evidence; the operator reviews and publishes a ruling; scores are written only after the resolution is finalized.
- Edges: equality counts as YES; subnet deregistration at the anchor → VOID; exchange outage → VOID unless a pre-declared fallback is in the question.

## MVP scope (5 weeks)

- 20 questions (8 chain + 2 price in the first wave; 20 total in MVP)
- one scoring + aggregation + anti-gaming implementation
- 3 bootstrap miners (labeled as bootstrap)
- 3 pages + API + mechanism page
- one host running the validator + 3 miners

Explicitly out: trading, funds, mobile, multilingual UI, generic questions, complex frontend animation.

## Timeline

| Date | Deliverable |
|---|---|
| 12/07 | Spec + 20 questions + wireframes + demo script approved (done 12/06) |
| 12/07–12/10 | NetUID gate: wallet → test TAO → register → minimal miner/validator → set weights (passed 12/06, NetUID 674) |
| 12/11–12/16 | Freeze MVP, start the three build tracks; one question end-to-end (testnet run done 12/06; runtime G2 in progress) |
| 12/17–12/24 | 20 questions + 3 miners + board |
| 12/23–01/04 | 40-question stretch only if the pipeline is fully automated; anti-gaming + track record |
| 01/05–01/09 | Hardening, docs, video, pitch |
| 01/10–01/12 | Submission buffer; submit by 01/10 |

## Demo script

See `demo-script.md`. Every feature must appear in the script before it is built.

## Risks / kill criteria

- 12/10 no NetUID → stop; do not start development
- 12/16 no end-to-end question → cut scope, keep one question closed loop
- 01/05 demo not credible → submit what works; no fake data
- Question quality fails → do not ship it

## Open items

- Product name: TaoTell (fixed 2026-12-06)
- Host: no VPS for v1; one host runs the validator + 3 miners
- Price questions: two per wave (Gate.io daily candle); implemented in the 20-question set
