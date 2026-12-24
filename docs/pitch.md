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
- Served three ways: an [HTTP API](https://taotell-site.vercel.app/docs/http-api),
  an [MCP server](https://taotell-site.vercel.app/docs/mcp-server) so an agent
  can call it as a tool, and a [badge](https://taotell-site.vercel.app/docs/badge)
  a subnet can put in its README.
- Every answer names its round. Every round can be recomputed from public
  files, in a browser.

Why a subnet and not a model behind an API: one model can forecast these
numbers, but it cannot keep being the best one, and its owner grades its own
homework. The subnet pays whoever removes error from the published forecast,
measured against a base rate anyone can compute, and it pays nothing to a copy.

## What has been measured

From 27 days of recorded mainnet state, replayed through the deployed engine
(82 rounds, 31,180 resolved questions; `uv run taotell oracle backtest`):

| | |
| --- | --- |
| Error removed vs the public base rate, moving price | 16.3% |
| TAO reserve / emission 24 h / emission 6 h | 3.8% / 3.1% / 2.3% |
| Spot price | 0.2% (close to a coin flip; published anyway) |
| Calibration | Ten bins; forecasts of 60 to 70% came true 67.9% of the time |
| Emission paid / burned in the last replay epoch | 80.6% / 19.4% |

These are four simple open-source reference models written in a week. They are
the floor an outside miner has to beat, not the ceiling. Extending the recorded
history to 60 days (240 sections, 232 rounds, 89,960 resolved questions) leaves
the conclusions where they were: same ranking, the oracle removes 8.5% instead
of 8.1% of the reference loss, trend +7.2% instead of +6.5%.

On **live testnet NetUID 674** (started 2026-12-19 20:00 UTC), the season
crossed the 20-batch gate on 2026-12-24 21:00 UTC (21 rounds, 7,040 resolved
questions, oracle skill **+10.92%**, **0% burned**) and set non-zero weights on
chain (`8733580-0006` / `8733886-0006`): `trend` 75.2%, `flow` 23.2%, `ema`
1.5%, `momentum` 0.1%. In the same live epoch, the ±1% `jitter` adversary
scored +9.14% (> `trend`'s +9.11%) and passed the gate yet received **0%**
weight, `clone` was deduplicated to **0%**, `replay` was rejected 20/20 times,
and a clean-checkout second validator reproduced **190/190** files byte for byte.

## Who would pay, and for what

Reading the published forecast is free and stays free: it is the track record,
and the track record is the product's credibility. Revenue is planned from
what sits around it. These are hypotheses to be tested after the hackathon,
in this order:

| Offer | Buyer | Why they would pay | Status |
| --- | --- | --- | --- |
| **Commissioned question families** | A subnet owner | "Will my moving price stay above the deregistration line this week?" answered by a market of forecasters, on a page they can show their own stakers | Not built. The question factory takes a family as five lines of configuration. |
| **Delivery, not secrecy** | Staking tools, bots | The forecast is public the minute a round unlocks. A subscriber pays for having it pushed (webhook or stream at unlock), for request volume, and for an uptime commitment | Not built. The API is stateless and already per-round. |
| **History and bulk** | Analysts, funds | The full resolved question set with every miner's answers is a labelled dataset that does not exist elsewhere | Partly packaged: every resolved question is one line of `/data/replay/history.jsonl` (reference, published forecast, outcome); every miner's sheets are in the published bundle. Bulk delivery and support are the paid part. |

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
