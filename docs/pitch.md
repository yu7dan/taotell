# TaoTell: who needs it, who pays, and how it gets to mainnet

This is the commercial side of the project, written the same way as the
mechanism paper: what is measured is stated as measured, what is a plan is
stated as a plan, and nothing here is a signed customer or a partnership.

## The problem

Since dTAO, every subnet has its own token, its own pool and its own emission.
Three groups make decisions about tomorrow's state of those pools every day:

- **Stakers and allocators** decide which subnets hold their TAO. What they
  earn depends on where emission and price go next, not where they are now.
- **Subnet owners** watch their own moving price: the subnet with the lowest
  one among those out of immunity is the next to be deregistered.
- **Agents and tools** (staking dashboards, portfolio bots, risk models) need
  a number they can act on, with a known error, through an API.

What exists today is descriptive: explorers and dashboards show the current
price, the current emission, the current reserve. Nobody publishes a forecast
with a track record, and nobody is accountable for one. A forecast without a
score is an opinion.

## The product

A probability, with a record behind it.

> "Will Chutes' moving price be at or above 0.0540 τ in 24 hours?" → **61%**
> (public base rate 6%), from round 81, resolved by one storage read.

- 400 questions every six hours on the 16 subnets with the most emission:
  moving price, spot price, emission (6 h and 24 h) and TAO reserve, five
  levels each. Any level in between is interpolated.
- Served four ways: an [HTTP API](https://taotell-site.vercel.app/docs/http-api)
  (`/api/forecast`, `/api/signals`), the [dTAO Risk & Yield Radar](https://taotell-site.vercel.app/app/radar)
  plus automated 6h broadcasts on [`@taotell_live`](https://t.me/taotell_live), the interactive [Telegram bot (`@taotell_radar_bot`)](https://t.me/taotell_radar_bot) and CLI [alert script](../examples/dtao_alert_bot.py),
  an [MCP server](https://taotell-site.vercel.app/docs/mcp-server) (`get_forecast`,
  `get_dtao_signals`, `track_record`, `explain_weight`, `list_subnets`, `get_round`), and a [badge](https://taotell-site.vercel.app/docs/badge)
  a subnet can put in its README.
- Every answer names its round. Every round can be recomputed from public
  files in a browser via the [Live 5-Stage Evidence Room](https://taotell-site.vercel.app/evidence) or [`/app/verify`](https://taotell-site.vercel.app/app/verify).

Why a subnet and not a model behind an API: one model can forecast these
numbers, but it cannot keep being the best one, and its owner grades its own
homework. The subnet pays whoever removes error from the published forecast,
measured against a base rate anyone can compute, and it pays nothing to a copy.

## What has been measured

From 27 days of recorded mainnet state, replayed through the deployed engine
(82 rounds, 31,180 resolved questions; `uv run taotell oracle backtest`).
Post-gate prospective error removed (excluding pre-gate warm-up rounds):

| | |
| --- | --- |
| Error removed vs the public base rate, moving price (24 h) | **24.7%** |
| TAO reserve (24 h) / emission (24 h) / emission (6 h) | **6.0%** / **4.8%** / **3.6%** |
| Spot price (24 h) | **0.4%** (close to a coin flip; published anyway) |
| Calibration | Ten bins; forecasts of 60 to 70% came true 67.9% of the time |
| Emission paid / burned in the last replay epoch | 80.6% / 19.4% |

These are four simple open-source reference models written in a week. They are
the floor an outside miner has to beat, not the ceiling. Extending the recorded
history to 60 days (240 sections, 232 rounds, 89,960 resolved questions) leaves
the conclusions where they were: same ranking, the oracle removes 8.5% instead
of 8.1% of the reference loss, trend +7.2% instead of +6.5%.

On **live testnet NetUID 674** (started 2026-12-19 20:00 UTC), the season has
opened **55 rounds** (**21,900 questions**, **20,540 resolved** across **54
batches**, `267` canonical evidence files, `8.24 MB`) and scored **35
post-gate epochs** through `2027-01-02 09:00 UTC`:

- After crossing the 20-batch gate on `2026-12-24 21:00 UTC` (`+10.92%` skill,
  `0%` burned), the first seven post-gate epochs paid full emission; as market
  predictability eased, the **skill-gated burn** automatically engaged on
  `2026-12-26` and now burns **`32.98%`** to UID 0 at **`+6.70%`** live skill
  (latest weights extrinsic `8794702-0006`, Block `8794700`: `trend` `65.19%`,
  `momentum` `1.75%`, `ema` `0.08%`, burn `32.98%`).
- Across all 35 live epochs, the `±1%` `jitter` adversary cleared the gate yet
  received **`0.00%`** weight (`0%` residual left behind `trend`), `clone` was
  deduplicated to **`0.00%`**, and `replay` was rejected **51 / 51** times.
- Two independent third-party Windows nodes (`ext-regime` UID 14 on Native
  Windows 11 at **`+15.32%`** own skill across 795 Qs; `ext-generalist` UID 13
  on Windows/WSL1 at **`+4.36%`** across 1,280 Qs) sealed admitted sheets and
  reproduced the bundle with **cross-OS `0 diff`** (still warming toward the
  20-batch gate).
- A clean-checkout second validator (`oracle-s2`) independently reads the chain
  and reproduces **462 / 462** shared files byte-for-byte — including full
  catch-up parity after the `2026-12-30` Finney anchor stall. Every proof is
  live-inspectable in the [Evidence Room](https://taotell-site.vercel.app/evidence).

## Market sizing (measured on Finney mainnet)

Every number below is read from the latest Finney section in the repository
(`data/oracle/backtest/finney-sections-60d.json.gz`, block `#9,758,205`):

| Layer | Measured Finney basis | Quantified scope |
| --- | --- | --- |
| **Addressable on-chain economy** | **140 active subnets** holding **1,829,775 TAO** in subnet AMM pools, receiving **~1,424 TAO/day (~520,000 TAO/yr)** in direct pool emission; TaoTell's Top-16 already covers **701,883 TAO (38.4%)** of pool TAO and **58.5%** of daily emission | Multi-hundred-million-dollar dTAO staking & subnet-survival economy |
| **Target buyers (SAM)** | ~140 subnet owners (each protecting a ~192 TAO registration burn against deregistration), ~30–50 dTAO staking/analytics apps, validators, funds, and autonomous staking agents | ~$300k–$900k/yr across data feeds, commissioned risk monitors & bulk history |
| **Year-1 target (SOM)** | Break-even requires just **1–2 Builder/Pro subscribers** (validator VPS costs ~$15–$30/mo). Year-1 commercial target: **10 commissioned subnet monitors ($250/mo) + 10 push/SLA feeds ($300/mo) + 3 institutional bulk datasets ($1,000/mo)** | **~$8,500 MRR (~$102k ARR)** with >85% gross margin |

## Who would pay, and for what

Reading the published forecast is free and stays free: it is the track record,
and the track record is the product's credibility. Revenue is built around
three concrete offers:

| Offer | Buyer | Why they would pay | Status |
| --- | --- | --- | --- |
| **Commissioned question families** | A subnet owner | "Will my moving price stay above the deregistration line this week?" answered by a market of forecasters, with fees routed **50% Alpha burn / 30% miner pool / 20% treasury** | **Live on Subtensor EVM Testnet (Chain 945)**: [`0xfd4841fd5CF17335Fd939bC829158999b22C6ae8`](../contracts/deployment-chain945.json) (live `commissionFamily` tx `0xaddfd6…` verified); zero paid mainnet customers yet |
| **Delivery, not secrecy** | Staking tools, bots, allocators | Push delivery at round unlock (webhook / Telegram / SLA high-rate API) and dTAO signal alerts | **Open feed & live Telegram bot** (`/api/signals`, `/app/radar`, [`@taotell_radar_bot`](https://t.me/taotell_radar_bot), [`examples/dtao_alert_bot.py`](../examples/dtao_alert_bot.py)); paid SLA tiers planned post-mainnet |
| **History and bulk** | Analysts, funds, quant desks | Full resolved question set with every miner's prospective forecast and outcome (`history.jsonl` + full bundle) | **Packaged & downloadable** (`/data/live/history.jsonl`, `/data/live/bundle.tar.gz`); institutional licensing planned post-mainnet |

## Season-2 sustainability upgrades (implemented & benchmarked)

- **Reference Ratchet (`taotell oracle experiment --only ratchet`):** Promoting
  Season 1's best public baseline (`ema`, `trend`, or `generalist`) into the
  public reference drives copies of that baseline to **0% weight** and burns
  **50%–100%** of unearned emission until miners bring genuinely new signal.
- **Per-Family Walk (`taotell oracle experiment --only per-family`):** Running
  the sequential walk independently per question family cuts mean HHI by 22%
  (`0.5837 → 0.4552`) and restores specialists (`ema` `0% → 51.8%`, `flow`
  `0.4% → 12.4%`) even when a `generalist` is present.
- **Two-Tier Scaling:** Top-16 core stays pure 441-byte on-chain commitments;
  Tier-2 sharding + content-addressed sealed roots scale to 140+ subnets and
  commissioned families (see [docs/oracle.md](oracle.md)).

See also the interactive 10-slide [Pitch Deck](https://taotell-site.vercel.app/deck) ([PDF download](TaoTell-Pitch-Deck.pdf)).

On mainnet the subnet's own token adds the usual second leg: emission to
miners and validators, and a reason for subscribers to hold alpha if access is
priced in it. That is a design choice for the mainnet launch, not a claim
about today.

## What it costs to run

- **Validator:** one small VPS. It reads chain state four times per round and
  does integer arithmetic. No GPU, no model hosting, no inbound endpoint.
- **Miner:** the reference strategies are logistic models in numpy. A miner's
  cost is its own research, which is the thing the subnet is meant to buy.
- **Site and API:** static files plus stateless functions.

Because pay tracks measured error removed, a period with no real skill costs
the network nothing: emission is burned instead of being paid for showing up.

## Getting to users

1. **Now (testnet, during the hackathon).** Free API, MCP server and badge are
   live. The live season builds its own record next to the replay.
2. **Outside miners.** The pitch to a quant-minded miner is short: no GPU, one
   transaction per round, open baseline code, and a rule under which a copy of
   your model earns nothing. Target: ten outside hotkeys beating the reference
   models before mainnet.
3. **Distribution through tools people already use.** A badge in subnet
   READMEs; the MCP server in agent frameworks; a column of probabilities in
   the staking dashboards and explorers stakers already open. Each of these is
   an integration to ask for, none is agreed.
4. **Mainnet.** Register when three things are true, each of which can be
   checked from outside: a second, independent validator reproduces the bundle;
   at least 60 days of live record; outside miners hold a majority of the
   weight.

## Risks, stated

- **The edge may be small where it matters most.** Spot price is barely
  predictable and the product says so. The value is in moving price, emission
  and reserve, where the base rate can be beaten.
- **One operator today.** One validator and operator-run miners. The
  mechanism is built so this is checkable rather than a matter of trust: a
  second validator from a clean checkout reproduces the bundle file for file
  and the site publishes that comparison. Decentralisation — a validator and
  miners on other machines — is still ahead.
- **Short history.** 27 days is one market regime; a 60-day extension agrees with it, but both cover the same season.
- **Free riders on a public forecast.** Anyone can read the published ladder.
  That is why the paid offers are about delivery, custom questions and bulk
  history rather than about hiding the forecast.

## Asks

- Miners who think they can beat four logistic models: the
  [quickstart](https://taotell-site.vercel.app/docs/quickstart-mine) is one command.
- Subnet owners who want a question family about their own subnet.
- Dashboard and tool builders who want a probability column: the
  [API](https://taotell-site.vercel.app/docs/http-api) needs no key.
