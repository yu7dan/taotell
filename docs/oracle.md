# The oracle mechanism

TaoTell is a forecast oracle for Bittensor's own economy. Every six hours it
asks 400 questions about the subnets that receive the most emission — where
each subnet's moving price, emission, pool depth and spot price will be in 6 or
24 hours — and publishes one probability per question. Miners compete to move
those probabilities toward the truth. Validators pay each miner for the edge
it adds, and burn the rest.

Three properties define the design:

1. **The chain is the only channel.** Questions are derived from chain state,
   forecasts are drand-timelocked commitments in chain state, outcomes are
   storage reads at a pinned block. A validator is a pure function of public
   data, so independent validators compute byte-identical weights without
   talking to each other or to miners.
2. **Pay for added information, not for accuracy.** Miners are ranked by
   proven skill, and each is paid for the error it removes from what the
   miners above it left. A second copy of a model finds nothing left and
   earns nothing.
3. **Every claim is a command.** The attack table, the backtest and the
   recomputation below are all run by CI from this repository.

The code is `src/taotell/oracle/`. The older per-question tournament is
described in [`mechanism.md`](mechanism.md); its two waves settle on
2026-12-24/25 and 2026-12-31/2027-01-01 under their original rules.

## 1. A round

```text
 opens_at            closes_at   +60 s          closes_at + 6 h     closes_at + 24 h
    |---- commit window ----|------|-------------------|-------------------|
    |  questions are fixed  |      drand round R       resolve batch 1     resolve batch 2
    |  miners seal sheets   |      sheets unlock
 open anchor            close anchor               resolve anchor      resolve anchor
 (data chain)           (scoring chain)            (data chain)        (data chain)
```

Rounds open every 6 hours and the commit window is 1 hour
(`rounds.py`). An *anchor* is the first block whose `Timestamp.Now` is at or
after a schedule time; it is found by search and returned only after reading
`ts(block) >= T` and `ts(block - 1) < T` (`data.py`). The data chain is
Bittensor mainnet (finney); the scoring chain is where the subnet is registered
(testnet, NetUID 674).

Times are integer Unix seconds and the drand round is computed from the public
quicknet parameters, so a miner needs no validator to know what to seal to.

## 2. Questions

Nobody writes questions (`factory.py`). At the open anchor the factory takes
the 16 subnets with the largest `SubnetTaoInEmission` and, for each family
below, builds a five-rung ladder:

> Will *metric* of subnet *N* be at or above *X* at the first block at or after *T*?

| family | metric, from storage at one block | horizon |
| --- | --- | --- |
| moving price | `SubnetMovingPrice.bits * 10^9 >> 32` (rao per alpha) | 24 h |
| emission | `SubnetTaoInEmission` (rao per block) | 6 h, 24 h |
| pool depth | `SubnetTAO` (rao) | 24 h |
| spot price | `SubnetTAO * 10^9 // SubnetAlphaIn` (rao per alpha) | 24 h |

The moving price is the on-chain price EMA: the lowest moving price among
non-immune subnets is the next subnet to be deregistered. Emission is a
staker's yield, pool depth is their slippage. These are the numbers a
delegator, a subnet owner or a miner choosing where to register would want a
day ahead, and no market quotes them.

**Thresholds.** `X = base * (1 + m * s)` for `m` in `(-2.5, -0.8, 0, +0.8, +2.5)`,
where `base` is the metric at the open anchor and `s` is the median absolute
relative change of that metric on that subnet over the same horizon in the last
7 days. The ladder is narrow for a quiet subnet and wide for a volatile one, so
no question is trivially yes or no. Five rungs trace the forecast distribution;
the mean Brier score over a ladder is a discretised CRPS.

**Outcome.** One storage read and one integer comparison. A question is void
(unscored) when the netuid is gone, was re-registered to another subnet, or the
metric is undefined at the resolve anchor.

**The reference.** Each question carries a public reference forecast: the base
rate of its rung — how often questions of that family on that rung resolved yes
so far — shrunk toward a fixed prior with 100 pseudo-observations. It is
calibrated and knows nothing about any particular subnet. Everything below is
measured against it.

### What is forecastable

Before choosing the families we replayed 27 days of mainnet state (110 sections
six hours apart, `data/oracle/backtest/`) through the factory and asked whether
a walk-forward model beats the base rate:

| family | questions in the 14-day window | reference Brier | best reference miner | |
| --- | ---: | ---: | ---: | --- |
| moving price, 24 h | 4,480 | 0.1488 | 0.1105 | −26% |
| emission, 6 h | 4,420 | 0.1554 | 0.1468 | −6% |
| emission, 24 h | 4,360 | 0.1506 | 0.1406 | −7% |
| pool depth, 24 h | 4,480 | 0.1530 | 0.1463 | −4% |
| spot price, 24 h | 4,480 | 0.1506 | 0.1505 | 0% |

The spot price is the honest hard case: nothing built from past prices beats
its base rate, as an efficient market predicts. It stays in the round because
it is the question people ask first, because a miner with real private
information can still be paid there, and because a miner without any should
abstain — which costs nothing.

```bash
uv run --extra miner taotell oracle backtest
```

The same replay on the extended 60-day set (240 sections from 2026-10-20,
`--data data/oracle/backtest/finney-sections-60d.json.gz`) moves nothing:

| | 27 days (110 sections) | 60 days (240 sections) |
| --- | ---: | ---: |
| rounds / resolved questions | 102 / 38,165 | 232 / 89,960 |
| moving price, best reference miner | −26% | −26% |
| emission, 6 h / 24 h | −6% / −7% | −5% / −6% |
| pool depth, 24 h | −4% | −6% |
| spot price, 24 h | 0% | −1% |
| oracle: share of the reference loss removed | 8.1% | 8.5% |

## 3. Sheets on chain

A miner answers a whole round with one transaction: a
`Commitments.set_commitment` signed by its hotkey, timelock-encrypted to the
round's drand round (`sheet.py`, `chainio.py`). The plaintext is a *sheet*:

```text
offset  size  field
0       2     magic "TT"
2       1     version (1)
3       4     round index, u32 little endian
7       32    the miner's hotkey public key
39      2     question count n
41      n     one byte per question: 0 = abstain, 1..199 = probability / 0.5%
```

**Admission rule.** A sheet counts for round `k` if and only if a
`TimelockEncrypted` commitment by a registered hotkey is present in the state
of the round's close anchor block with `reveal_round` equal to the round's
drand round. The validator opens it with the public drand signature of that
round; the signature is stored in the evidence bundle, so reopening is offline.

What this removes:

- **No validator endpoint.** A miner needs a wallet and a chain connection.
  Nothing has to be reachable, nothing can be censored by a validator, and a
  second validator needs no cooperation from the first.
- **No reveal step.** Nobody can read a sheet before the last moment anyone can
  submit one, and nobody can decline to reveal a bad one.
- **No backdating.** A commitment made after the close block is not in the
  state of the close block.
- **No copying.** A sheet is unreadable until after the close. A timelock
  ciphertext is not bound to its sender, though, and the chain does accept a
  replayed ciphertext from another hotkey — which is why the hotkey is inside
  the plaintext: a replayed sheet names someone else and is void.

Measured on testnet 674 on 2026-12-19: an honest seal (`8696680-0006`) was
admitted; another hotkey replaying its ciphertext bytes (`8696684-0006`) was
rejected as "sealed for a different hotkey"; a seal two blocks after close
block 8,696,686 (`8696688-0006`) was accepted by the chain and not admitted.

A commitment carries about 500 plaintext bytes (500 accepted, 1,000 rejected on
testnet), which bounds a round at 440 questions.

## 4. Scoring

`contribution.py`, one function: `compute_epoch`. Inputs: the questions
resolved in the last 14 days, the sheets, and each hotkey's seniority (blocks
since registration). All arithmetic is integer — probabilities in basis points,
exact sums, floor division of non-negative integers and one explicit floored
signed division — so a second implementation reproduces every number bit for
bit.

Write `b_q` for the reference, `p_iq` for miner `i`'s answer (an abstention is
`b_q`), `y_q` for the outcome, and

```text
d_iq = p_iq - b_q        the miner's deviation from the reference
r_q  = y_q  - b_q        what the reference got wrong
```

**Gate.** A miner is eligible only if its own Brier skill over the reference,
`(b_q - y_q)^2 - (p_iq - y_q)^2`, is positive beyond `Z = 3.54` standard errors.
The standard error is clustered by resolution batch: questions resolved at one
block share the market move and are not independent draws. `Z` is the one-sided
5% level across 256 UID slots, which is what keeps an army of no-skill
identities from passing by luck. The window must hold at least 20 batches and
the miner at least 40 answers.

**Rank.** A miner's *rate* is its Brier skill per question over the batches
resolved since it registered (the batches weighted by their questions, an
unanswered question counting zero). A newcomer is therefore measured over the
window it could have answered instead of being charged for the days before it
existed, and an older miner that abstains is still charged for what it sat
out. Eligible miners start in order of seniority. A miner moves ahead of a
more senior one only when its rate is higher by 5% *and* the paired,
batch-clustered difference of their skill over the mover's own span clears
`Z = 2`. Proven skill ranks first; among miners the data cannot tell apart,
the one who was there first.
Sheets that are identical over the whole window are one sheet, kept by the most
senior identity.

**Pay.** Walk the ranking once. Each miner is fitted against what the miners
ranked above it left unexplained:

```text
res   = r
for i in ranking:
    c_i   = clamp( <d_i, res> / <d_i, d_i>, 0, 1 )
    pay_i = |res|^2 - |res - c_i d_i|^2
    res   = res - c_i d_i
```

`pay_i` is exactly the squared error the oracle loses when miner `i` is added,
so the pays sum to the oracle's total improvement over the reference. Weights
are proportional to pay.

**Burn.** The oracle's skill is the share of the reference's Brier loss it
removes. Miners together receive `min(1, skill / 10%)` of the emission; the rest
goes to UID 0. A window in which nobody passes the gate burns everything.

**The published forecast** for an open question is
`b_q + sum_i c_i (p_iq - b_q)` with the coefficients of the latest epoch,
clamped to 1%..99%.

### What the walk guarantees

Two properties follow from the construction, not from tuning:

> A miner's pay depends only on itself and the miners ranked above it. Nothing
> a lower-ranked identity submits can reduce it.

> A copy of a sheet — exact, jittered, or re-derived from the same model —
> ranks below the original unless it is significantly better, finds nothing
> left to explain, and is paid nothing.

Both are tests (`test_nothing_ranked_below_a_miner_can_reduce_its_pay`,
`test_rank_margin_blocks_a_lucky_near_copy`).

The margin in the ranking, not the significance test, is what stops a jittered
copy from overtaking by luck. Tiny jitter cannot change the skill rate by 5%, and
jitter large enough to vary that much costs more skill than luck returns. With
the backtest's figures (a mean skill of 0.012 per question, a residual standard
deviation of 0.37) the attacker's best choice of jitter is still about
`0.07 * sqrt(Q)` standard deviations short: about ten for a 14-day window of
22,000 questions.

### Why not a joint fit

The first version of this mechanism fitted all coefficients jointly
(box-constrained least squares) and paid `c_i <d_i, r>`. It passed every
synthetic attack we had written. Replaying 27 days of mainnet state through it
did not: a second identity submitting the best miner's sheet with ±1% noise took
86% of that miner's credit.

The reason is arithmetic. A joint fit is free to put weight on the noise that
separates a copy from its original, and with `Q` questions that noise direction
earns a coefficient of order `σ_r / (σ_noise · √Q)` — *larger* for smaller
jitter. The lab had only tested an attacker copying its own model, where the
total is unchanged. Copying someone else's is now rows 17 to 19 of the attack
table and a test.

### Why not something simpler

The same attacks, on the same synthetic worlds, under three rules
(`taotell prove-mechanism --compare`):

| attacker's share of emissions | (score − 0.75), no reference | gate, then ∝ skill | contribution (deployed) |
| --- | ---: | ---: | ---: |
| one identity, one real model | 19.9% | 26.5% | 25.2% |
| 10 exact copies of that model | 71.3% | 78.2% | 25.2% |
| 40 copies with 3% jitter | 90.7% | 93.2% | 23.8% |
| 20 identities copying the public reference | 67.8% | 0% | 0% |
| 100 identities = reference + noise | 90.1% | 0% | 0% |
| 5 late registrants with the best miner's exact sheets | 61.1% | 72.4% | 0% |

The first column is the rule this subnet deployed before.

### On mainnet history

`taotell oracle backtest` runs the fleet's four reference strategies over the
recorded sections. All four beat the reference. One of them is a weaker version
of another and is left with nothing:

| miner | answers | own skill over reference | coefficient | weight |
| --- | ---: | ---: | ---: | ---: |
| trend (all families) | 22,220 | +6.5% | 0.939 | 65.4% |
| flow (emission, pool depth) | 13,260 | +5.2% | 0.523 | 11.7% |
| ema (moving price only) | 4,480 | +25.8% | 0.269 | 3.8% |
| momentum (all families, fewer features than trend) | 22,220 | +4.4% | 0.000 | 0.0% |
| burned | | | | 19.2% |

The oracle removes 8.1% of the reference's Brier loss; full payout is at 10%.
On the 60-day extension the ordering is unchanged and every figure moves by
less than a point: oracle 8.5%, trend +7.2%, flow +5.8%, ema +26.0%,
momentum 0.0%, burned 15.2% (240 sections, 232 rounds, 89,960 resolved
questions, `--data data/oracle/backtest/finney-sections-60d.json.gz`).

The rule is winner-take-most on shared information. Adding a fifth strategy
that combines everything the other four know (`--strategies
trend,ema,flow,momentum,generalist`) gives it 92% and leaves the specialists
under 1% between them. That is the intended reading of "pay for what you add",
and it is harsh.

### Experiments: stickiness and payouts

`taotell oracle experiment` measures two properties the attack lab does not:
how long a better newcomer stays locked out, and how emission is split across
epochs. It runs the same `compute_epoch` the validator runs and writes nothing.

**Stickiness.** Five 30-day incumbents (the lab's honest population) and one
challenger registered `k` six-hour batches before the latest resolution, over
20 seeds of 40 batches. The challenger is either *richer* (one information
component the incumbent lacks) or a *re-implementation* (the incumbent's own
information, independent noise). "Overtakes" is the share of seeds where it
ranks above the incumbent `5Honest_best_123`; shares are mean / median emission
weights, the rest burns.

| k | richer: overtakes | richer: share | re-implementation: overtakes | re-implementation: share |
| ---: | ---: | ---: | ---: | ---: |
| 1 (6 h) | 0% | 3.6% / 4.0% | 0% | 0.0% / 0.0% |
| 2 (12 h) | 15% | 18.4% / 4.9% | 5% | 5.0% / 0.0% |
| 4 (1 day) | 10% | 14.4% / 5.5% | 0% | 0.1% / 0.0% |
| 8 (2 days) | 25% | 28.9% / 7.2% | 0% | 0.2% / 0.0% |
| 12 (3 days) | 30% | 34.5% / 7.9% | 0% | 0.3% / 0.0% |
| 16 (4 days) | 60% | 61.8% / 98.4% | 0% | 0.3% / 0.0% |
| 20 (5 days) | 70% | 71.4% / 98.8% | 0% | 0.3% / 0.0% |
| 32 (8 days) | 90% | 89.8% / 99.2% | 5% | 5.3% / 0.0% |
| 40 (10 days) | 95% | 94.5% / 99.3% | 5% | 5.3% / 0.0% |

The gate is over the whole window, so the richer challenger is eligible from
day one; the ranking is over its own span, so seniority still holds it back.
It overtakes on more than half the seeds from four days of answers, on nine in
ten by eight days, and on nineteen in twenty by ten days; while it ranks below
it is paid only for what it adds (a few percent, mean 3.6% at six hours). Once
it overtakes, the median share jumps to about 99% — the winner-take-most rule
on shared information. A re-implementation of the incumbent's own model has a
median share of 0% at every tenure: it found nothing left to explain. It
overtook on at most 2 of 20 seeds at any tenure (realized noise that happened
to clear the 5% margin and Z = 2), which is why its mean share is not zero.

**Payout concentration.** Every resolving round of the 60-day replay is scored
as an epoch over its trailing 14-day window (212 epochs, of which 201 paid at
least one miner; the first 11 paid nobody while the reference strategies had
no history yet):

| per epoch | mean | median | min | max |
| --- | ---: | ---: | ---: | ---: |
| oracle skill (bp) | 630 | 647 | 306 | 972 |
| burned (bp of 10,000) | 3,697 | 3,527 | 278 | 6,933 |
| largest single miner (bp) | 5,321 | 5,201 | 3,067 | 7,874 |
| miners paid (count) | 2.8 | 3 | 1 | 4 |
| HHI, miners + burn | 0.475 | — | 0.337 | 0.646 |

One miner takes over half the emission in 130 of 201 paid epochs; the largest
recipient is `ema` in 173 and `trend` in 28. The four reference strategies are
equally senior in the replay, so their order is decided by rate alone: `ema`
answers only moving price but has the largest per-question edge there, and
`trend`, the broadest model, overtakes the top spot when its overall rate
clears the 5% margin. Burn moves with skill because payout is pro rata below
10%: between 2.8% and 69.3% burned, never the whole emission after warm-up.

### Season-2 upgrades: Reference Ratchet & Per-Family Walk

Two mechanism upgrades are implemented and benchmarked offline on the 60-day
mainnet dataset (`taotell oracle experiment --only ratchet` and
`taotell oracle experiment --only per-family`), while keeping the live
NetUID 674 Season-1 scoring parameters frozen for uninterrupted continuity.

**1. Reference Ratchet (`--ratchet`).** To prevent mainnet emissions from
paying indefinitely for reproducing a known public formula (such as the EMA
moving-price update), Season 2 promotes the prior season's best public baseline
to become the new public reference. On the final 56-round window (22,220
questions, 60-day dataset) with six strategies (`trend`, `ema`, `flow`,
`momentum`, `generalist`, `regime`):

| promoted reference | oracle skill | burned | paid weights |
| --- | ---: | ---: | --- |
| `base_rate` (Season 1) | 9.74% | 2.55% | `generalist` 96.94%, `regime` 0.38%, `flow` 0.13% |
| `ema` | 4.96% | 50.38% | `generalist` 48.17%, `regime` 1.45% (`ema` → **0%**) |
| `trend` | 2.87% | 71.28% | `generalist` 27.25%, `regime` 1.47% (`trend`, `momentum` → **0%**) |
| `generalist` | 0.00% | **100.00%** | none — all burned until genuinely new signal arrives |

Promoting `ema` immediately drops copies of the EMA formula to **0% weight**
and burns 50.38% of emission; promoting `generalist` burns **100.00%** until
outside miners bring new information beyond the public model.

**2. Per-Family Walk (`--per-family`).** Running `compute_epoch` independently
per question family (`compute_epoch_per_family` in `contribution.py`) preserves
every anti-copy guarantee inside each family while stopping a generalist's
breadth on other families from crowding out a specialist on its own domain.
Across the 60-day replay with `trend, ema, flow, momentum, generalist`:

| rule | latest skill | mean HHI | mean top share | mean paid miners | top > 50% | latest split |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Global walk (Season 1) | 9.73% | 0.5837 | 62.74% | 2.60 | 38 / 50 | `generalist` 96.94%, `flow` 0.43% (burn 2.63%) |
| Per-family walk (Season 2) | 8.43% | **0.4552** | **50.97%** | **3.20** | **32 / 50** | `ema` **51.84%**, `generalist` 19.31%, `flow` **12.42%**, `trend` 0.74% (burn 15.69%) |

Per-family walk cuts mean HHI by 22% (`0.5837 → 0.4552`) and restores both
specialists (`ema` `0% → 51.84%`, `flow` `0.43% → 12.42%`) at the cost of a
modest drop in combined skill (`9.73% → 8.43%`) because weaker families like
`pool_price` must clear the gate on their own.

### Scaling beyond 440 questions (Two-Tier Architecture)

Subtensor's ~500-byte commitment limit bounds a single on-chain sheet to 440
questions (currently 16 subnets × 5 families × 5 rungs = 400 questions, already
covering 58.5% of daily Finney emission and 38.4% of total subnet pool TAO).
Scaling to all 140+ subnets and commissioned question families follows a
two-tier architecture without sacrificing trustless sealing:

- **Tier 1 (Core Top-16, live today):** Full 441-byte sheet sealed directly on
  chain via `Commitments.set_commitment` + drand timelock — zero off-chain
  storage dependency.
- **Tier 2 (Long-tail subnets & commissioned families):** Two compatible paths:
  (a) **Round sharding** across staggered 6-hour windows (e.g., 4 shards × 16
  subnets = 64 subnets on pure on-chain commitments with zero protocol changes),
  and (b) **Content-addressed sealed commitments**, where a miner seals a 68-byte
  payload (`magic + round + hotkey_pk + sha256_sheet_root + content_cid`) to
  drand on chain and publishes the encrypted blob to IPFS/Arweave before close,
  scaling to 10,000+ questions per round while preserving no-inbox, no-reveal
  guarantees.

## 5. Attacks

`taotell prove-mechanism` runs the deployed `compute_epoch` — not a model of
it — against a fixed honest population plus an attacker, on synthetic worlds
where questions in a batch share a common shock. An identity attack is compared
with the same attacker running one identity; a no-skill attack with zero. A row
over its bound fails the test suite.

| # | attack | attacker share | vs one identity | defense |
| ---: | --- | ---: | ---: | --- |
| 1 | 10 exact copies of one model | 25.2% | 1.00× | identical sheets are one sheet |
| 2 | 10 copies with 3% jitter | 23.8% | 0.94× | a copy ranks below its original and finds nothing left to explain |
| 3 | 40 copies with 3% jitter | 23.8% | 0.94× | same |
| 4 | 10 copies with 10% jitter | 3.0% | 0.12× | jitter wide enough to matter destroys the skill it copies |
| 5 | one forecast split into a noise-cancelling pair | 24.9% | 0.99× | each half must pass the gate alone; pays add up to the error removed |
| 6 | one model split across two identities by question | 3.4% | 0.14× | an abstention is the reference, so each half is half the edge |
| 7 | report 80% of the true deviation | 8.9% | 0.35× | lower skill ranks lower |
| 8 | report 50% of the true deviation | 9.0% | 0.36× | same; and the coefficient is capped at 1 |
| 9 | report 200% of the true deviation | 0% | 0× | overconfidence loses Brier skill and fails the gate |
| 10 | answer only the third of questions with the largest disagreement | 6.9% | 0.27× | skill is measured over the window's batches, not averaged over answered questions |
| 11 | 50 identities forecasting 50/50 | 0% | | worse than the reference |
| 12 | 20 identities copying the public reference | 0% | | zero deviation is a zero vector |
| 13 | 100 identities with uniform random forecasts | 0% | | negative skill |
| 14 | 100 identities = reference + 5% noise | 0% | | negative expected skill |
| 15 | 250 identities betting a random market direction per batch | 0% | | batch-clustered standard error |
| 16 | 250 identities nudging each question at random | 0% | | family-wise significance level |
| 17 | 5 late registrants with the best miner's exact sheets | 0% | | identical sheets are one sheet; the senior identity keeps it |
| 18 | 100 late registrants with the best miner's exact sheets | 0% | | same |
| 19 | 5 identities re-implementing the best miner's model, each with its own noise | 33.0% | 1.00× | none is significantly better than the incumbent; together they earn what one identity averaging them would |

Averages over three seeds, 1,000 questions in 40 batches. Chain-level attacks
— replaying a ciphertext, sealing after the close — are covered in section 3
and run live on the testnet (section 7).

## 6. What is not solved

Stated so nobody has to find it.

- **The reference is weak on purpose.** A base rate is easy to beat on the
  moving price, where knowing it is an EMA is already worth 25%. The intended
  remedy is a ratchet: each season the best published open-source miner model
  becomes the next reference, so emission keeps paying only for what is not yet
  public. The ratchet is a plan; the current reference is the base rate.
- **Winner-take-most.** Shared information is credited to whoever ranks first.
  A specialist whose knowledge a generalist also has is paid for the difference
  only, which can be nothing (see the backtest with a fifth strategy above).
- **Incumbents are sticky.** A newcomer overtakes only with a 5% skill-rate
  margin and a significant paired difference over the batches since it
  registered. `taotell oracle experiment` measures the curve over 20 seeds: a
  challenger with a strictly richer model overtakes a 60-day incumbent on 60%
  of seeds at four days (16 batches), 90% at eight days and 95% at ten days,
  and until then is paid only for what it adds. The same sheet from an old
  hotkey that sat out the first 24 batches stays below it. A re-implementation
  with its own noise, typical share 0%, still overtook on at most 2 of 20
  seeds at any tenure — realized noise that cleared the margin and the test —
  which is the other side of a statistical rule: it pays observed skill, not
  intent. Row 19 shows the size of that effect when five copies pool: they
  still collect a third of the emission for the noise they average out. The
  gate itself is still measured over the whole window with abstentions as
  zero, so a newcomer needs a few days of answers before it is eligible at all.
- **The first few days pay nobody.** 20 batches are required before any
  weight. Batches resolve every six hours, so that is about five days. A model whose skill is
  near 3.54 standard errors lands on either side of the gate by luck; fewer
  batches made that worse in design simulations.
- **Coefficients are fitted in-sample**, one pass, no cross-fitting. Each
  ranked miner can pick up about one degree of freedom of chance fit, `1/Q` of
  the reference loss — negligible at 20,000 questions, not at 500.
- **Under-reporting is punished, over-reporting only by the gate.** A miner
  that reports half its true deviation loses skill and rank. One that reports
  double fails the gate. In between, the coefficient absorbs the scale.
- **No stake at risk.** A miner cannot lose anything but its registration fee.
  The gate keeps noise out; it does not punish it.
- **One operator today.** Every miner and the validator on NetUID 674 are run
  by the author. The design does not need them to be: an independent validator
  needs only the chain. A second validator has been run from a clean checkout,
  with its own data directory and no wallet; it read the chain again and
  reproduced the operator's bundle file for file (`taotell oracle compare`,
  published at `/data/live/crosscheck.json`). The same validator on a separate
  machine is the next step.
- **Late validators need an archive node.** The public finney endpoint keeps
  about three hours of state. A validator that was down reads older anchors
  from the archive, which rate-limits bursts.
- **drand and the commitments pallet are dependencies.** If drand quicknet
  stalls, sheets do not open; if the subnet owner enables commitment burn, the
  free hotkey-signed call is unavailable.
- **On-chain metrics only.** Every question resolves from Subtensor storage.
  That is what makes resolution trustless, and it is also the limit of what the
  oracle can ask.

## 7. Evidence

Every input and output is a file in the bundle (`store.py`): canonical JSON,
sorted keys, no whitespace, no wall-clock time of the machine that wrote it.

```text
config.json                          schedule, networks, parameters
sections/<unix>.json                 data-chain state at a schedule time
rounds/<k>/round.json                open anchor, base rates, questions
rounds/<k>/sealed.json               close anchor, registry, ciphertexts
rounds/<k>/sheets.json               drand signature, opened sheets, rejections
rounds/<k>/resolution-<h>.json       resolve anchor, outcomes
epochs/<unix>.json                   scores, coefficients, weights, inputs digest
```

`taotell oracle recompute` rebuilds every derived file — questions, opened
sheets, outcomes, scores, weights — from the sections, ciphertexts and drand
signatures, and compares bytes. It needs no chain and no network.

```bash
uv run taotell oracle recompute --data <data>
```

The testnet fleet runs four reference miners and seven adversaries next to each
other, so the defences are exercised by real chain traffic:

| hotkey role | what it does | expected |
| --- | --- | --- |
| trend, ema, flow | fitted models on different features | paid for what each adds |
| momentum | a weaker trend | eligible, ranked below trend, paid nothing |
| coin | 50% on everything | fails the gate |
| reference | the public reference on everything | zero deviation, unpaid |
| noise | reference plus random noise | fails the gate |
| clone | exactly trend's sheet under a second hotkey | "duplicate of" the senior hotkey |
| jitter | trend's sheet plus ±1% noise | ranked below trend, paid nothing |
| replay | trend's ciphertext bytes, copied from chain state | rejected: sealed for a different hotkey |
| late | trend's sheet, sealed after the close block | not admitted |

### Live testnet milestone (2026-12-24, NetUID 674)

On 2026-12-24 21:00 UTC the live season crossed the 20-batch gate (21 rounds,
7,040 resolved questions, 185 admitted sheets, 20 rejected replays) and set its
first non-burn weight vector on testnet (`8733580-0006` / `8733886-0006`,
oracle skill **+10.92%**, **0% burned**):

| miner (UID) | own skill | gate | rank | live weight |
| --- | ---: | --- | ---: | ---: |
| `trend` (UID 1) | +9.11% | eligible | 1 | **75.21%** |
| `flow` (UID 3) | +9.41% | eligible | 3 | **23.24%** |
| `ema` (UID 2) | +20.61% | eligible | 2 | **1.46%** |
| `momentum` (UID 4) | +7.76% | eligible | 4 | **0.09%** |
| `jitter` (UID 9, adversary: `trend` ±1% noise) | +9.14% | eligible | 5 | **0.00%** |
| `clone` (UID 6, adversary: exact copy of `trend`) | +9.11% | duplicate of `trend` | — | **0.00%** |
| `replay` (UID 10, adversary: copied ciphertext) | — | 20/20 rejected | — | **0.00%** |
| `coin` / `noise` / `reference` / `late` | ≤ 0% / — | failed gate / not admitted | — | **0.00%** |

`jitter` happened to score +9.14% vs `trend`'s +9.11% by luck and passed the
gate, yet seniority + the 5% rank margin kept it behind `trend`, so the walk
paid it **0.00%** on real chain traffic. The clean-checkout second validator
reproduced **190/190** bundle files and identical u16 weights
(`/data/live/crosscheck.json`).

#### Following epochs (through 2026-12-25 21:00 UTC)

Thirty-four further epochs scored. The first seven paid the full emission; from
2026-12-26 21:00 UTC skill sat below the 10% full-payout line and a partial burn
began, widening to 31.08% at 2026-12-30 03:00 UTC as skill fell to 6.89%, then
moving through 31.27%, 28.84%, 28.50%, 29.27%, 30.77%, 31.71%, 32.78%, 32.83%,
33.19%, 33.91%, 33.06%, 32.98% and 32.98% while skill stayed between 6.60% and
7.15%. The
second validator had compared 462 shared files with 0 differences by
2027-01-02 09:45 UTC (`/data/live/crosscheck.json`); the latest vector was read
back from chain after its commit-reveal reveal (`Weights[674][0]` at block
8794930: `[(0, 33154), (1, 65535), (2, 80), (4, 1759)]`; earlier: block
8793189 `[(0, 33118), (1, 65535), (2, 90), (4, 1676)]`, block 8791359
`[(0, 33204), (1, 65535), (2, 110), (4, 1586)]`, block 8789523
`[(0, 34497), (1, 65535), (2, 92), (4, 1607)]`, block 8769726
`[(0, 30474), (1, 65535), (2, 59), (4, 2971)]`, block 8767996, block 8766154,
block 8764268, block 8762489, block 8762217, block 8756093, block 8743804,
block 8742111):

| epoch (UTC) | batches | questions | skill | burn | live weights (bp) | submitted u16 (first push block) |
| --- | ---: | ---: | ---: | ---: | --- | --- |
| 2026-12-25 03:00 | 21 | 7,440 | 10.70% | 0 | trend 7599, flow 2206, ema 191, momentum 4 | `{1: 49800, 2: 1252, 3: 14457, 4: 26}` (8735317) |
| 2026-12-25 09:00 | 22 | 7,840 | 10.36% | 0 | trend 7981, flow 1176, momentum 843 | `{1: 52303, 3: 7707, 4: 5525}` (8737157) |
| 2026-12-25 15:00 | 23 | 8,240 | 10.36% | 0 | trend 8091, flow 977, momentum 932 | `{1: 53024, 3: 6403, 4: 6108}` (8738902) |
| 2026-12-25 21:00 | 24 | 8,640 | 10.28% | 0 | trend 8223, momentum 931, flow 846 | `{1: 53889, 3: 5544, 4: 6101}` (8740741) |
| 2026-12-26 03:00 | 25 | 9,040 | 10.23% | 0 | trend 8237, momentum 937, flow 826 | `{1: 53981, 3: 5413, 4: 6141}` (8742572) |
| 2026-12-26 09:00 | 26 | 9,440 | 10.11% | 0 | trend 8234, momentum 937, flow 829 | `{1: 53962, 3: 5433, 4: 6141}` (8744311) |
| 2026-12-26 15:00 | 27 | 9,840 | 10.00% | 0 | trend 8299, momentum 944, flow 757 | `{1: 54387, 3: 4961, 4: 6187}` (8746155) |
| 2026-12-26 21:00 | 28 | 10,240 | 9.63% | 363 | trend 7983, momentum 951, flow 703; burn 363 | `{0: 2379, 1: 52317, 3: 4607, 4: 6232}` (8747891) |
| 2026-12-27 03:00 | 29 | 10,635 | 9.77% | 227 | trend 8125, momentum 983, flow 665; burn 227 | `{0: 1488, 1: 53247, 3: 4358, 4: 6442}` (8749718) |
| 2026-12-27 09:00 | 30 | 11,025 | 9.71% | 287 | trend 8171, momentum 982, flow 560; burn 287 | `{0: 1881, 1: 53549, 3: 3670, 4: 6436}` (8751549) |
| 2026-12-27 15:00 | 31 | 11,420 | 9.72% | 273 | trend 8241, momentum 985, flow 501; burn 273 | `{0: 1789, 1: 54007, 3: 3283, 4: 6455}` (8753287) |
| 2026-12-27 21:00 | 32 | 11,810 | 9.08% | 913 | trend 7924, momentum 882, flow 281; burn 913 | `{0: 5983, 1: 51930, 3: 1842, 4: 5780}` (8755120) |
| 2026-12-28 03:00 | 33 | 12,200 | 8.26% | 1740 | trend 7560, momentum 700; burn 1740 | `{0: 11403, 1: 49544, 4: 4587}` (8756952) |
| 2026-12-28 09:00 | 34 | 12,590 | 7.99% | 2003 | trend 7381, momentum 615, ema 1; burn 2003 | `{0: 13127, 1: 48371, 2: 7, 4: 4030}` (8758688) |
| 2026-12-28 15:00 | 35 | 12,980 | 7.39% | 2606 | trend 6918, momentum 473, ema 3; burn 2606 | `{0: 17078, 1: 45337, 2: 20, 4: 3100}` (8760529) |
| 2026-12-28 21:00 | 36 | 13,370 | 7.07% | 2923 | trend 6679, momentum 383, ema 15; burn 2923 | `{0: 19156, 1: 43771, 2: 98, 4: 2510}` (8762364) |
| 2026-12-29 03:00 | 37 | 13,765 | 6.96% | 3040 | trend 6581, momentum 366, ema 13; burn 3040 | `{0: 19923, 1: 43129, 2: 85, 4: 2399}` (8764088) |
| 2026-12-29 09:00 | 38 | 14,160 | 6.97% | 3030 | trend 6595, momentum 364, ema 11; burn 3030 | `{0: 19857, 1: 43220, 2: 72, 4: 2385}` (8765924) |
| 2026-12-29 15:00 | 39 | 14,555 | 6.93% | 3065 | trend 6566, momentum 362, ema 7; burn 3065 | `{0: 20086, 1: 43030, 2: 46, 4: 2372}` (8767765) |
| 2026-12-29 21:00 | 40 | 14,950 | 6.92% | 3077 | trend 6617, momentum 300, ema 6; burn 3077 | `{0: 20165, 1: 43365, 2: 39, 4: 1966}` (8769498) |
| 2026-12-30 03:00 | 41 | 15,345 | 6.89% | 3108 | trend 6659, momentum 226, ema 7; burn 3108 | `{0: 20368, 1: 43640, 2: 46, 4: 1481}` (8771326) |
| 2026-12-30 09:00 | 42 | 15,740 | 6.87% | 3127 | trend 6684, momentum 183, ema 6; burn 3127 | — (not pushed: validator stalled) |
| 2026-12-30 15:00 | 43 | 16,140 | 7.11% | 2884 | trend 6923, momentum 190, ema 3; burn 2884 | — (not pushed: validator stalled) |
| 2026-12-30 21:00 | 44 | 16,540 | 7.15% | 2850 | trend 6993, momentum 145, ema 12; burn 2850 | `{0: 18677, 1: 45829, 2: 79, 4: 950}` (8777556) |
| 2026-12-31 03:00 | 45 | 16,940 | 7.07% | 2927 | trend 6932, momentum 121, ema 20; burn 2927 | `{0: 19182, 1: 45429, 2: 131, 4: 793}` (8778575) |
| 2026-12-31 09:00 | 46 | 17,340 | 6.92% | 3077 | trend 6774, momentum 132, ema 17; burn 3077 | `{0: 20165, 1: 44393, 2: 111, 4: 865}` (8780318) |
| 2026-12-31 15:00 | 47 | 17,740 | 6.82% | 3171 | trend 6682, momentum 132, ema 15; burn 3171 | `{0: 20781, 1: 43790, 2: 98, 4: 865}` (8782157) |
| 2026-12-31 21:00 | 48 | 18,140 | 6.72% | 3278 | trend 6579, momentum 129, ema 14; burn 3278 | `{0: 21482, 1: 43115, 2: 92, 4: 845}` (8783889) |
| 2027-01-01 03:00 | 49 | 18,540 | 6.71% | 3283 | trend 6566, momentum 139, ema 12; burn 3283 | `{0: 21515, 1: 43030, 2: 79, 4: 911}` (8785709) |
| 2027-01-01 09:00 | 50 | 18,940 | 6.68% | 3319 | trend 6521, momentum 147, ema 13; burn 3319 | `{0: 21751, 1: 42735, 2: 85, 4: 963}` (8787551) |
| 2027-01-01 15:00 | 51 | 19,340 | 6.60% | 3391 | trend 6442, momentum 158, ema 9; burn 3391 | `{0: 22223, 1: 42218, 2: 59, 4: 1035}` (8789293) |
| 2027-01-01 21:00 | 52 | 19,740 | 6.69% | 3306 | trend 6525, momentum 158, ema 11; burn 3306 | `{0: 21666, 1: 42762, 2: 72, 4: 1035}` (8791130) |
| 2027-01-02 03:00 | 53 | 20,140 | 6.70% | 3298 | trend 6526, momentum 167, ema 9; burn 3298 | `{0: 21613, 1: 42768, 2: 59, 4: 1094}` (8792959) |
| 2027-01-02 09:00 | 54 | 20,540 | 6.70% | 3298 | trend 6519, momentum 175, ema 8; burn 3298 | `{0: 21613, 1: 42722, 2: 52, 4: 1147}` (8794700) |

`ema` was paid only in the first two post-gate epochs (1.46%, 1.91%); from
2026-12-25 09:00 it ranked fourth with coefficient 0 for six epochs, then a tiny
coefficient (0.006-0.057) returned a 0-20 bp share over the twenty-two epochs since
2026-12-28 03:00; `jitter` ranked third with coefficient 0 and `clone` stayed a
duplicate of `trend` in every epoch. `flow` was paid in every epoch through
2026-12-27 15:00 (501 bp at the end) and fell below the gate on 2026-12-28
(`skill not significant` in all twenty-two epochs since). The burn appears on chain
as weight on UID 0 (33154 of 65535 at 01-02 09:00; 33118 of 65535 at 01-02 03:00;
33204 of 65535 at 01-01 21:00; 34497 of 65535 at 01-01 15:00). Rounds 21-37 each closed with 11 sealed commitments, 10 admitted
sheets and the replayed ciphertext rejected; rounds 38 and 39 each closed with
12 sealed and 11 admitted; rounds 40 and 41 returned to 11 sealed and 10
admitted; round 45, the first after the stall, also closed with 11 sealed, 10
admitted and the replay ciphertext rejected; rounds 46 and 47 each closed with
12 sealed and 11 admitted after `ext-generalist` sealed its first sheets, and
rounds 48 and 49 each closed with 11 sealed and 10 admitted; rounds 50 and 51
closed with 12 sealed and 11 admitted again; rounds 52 and 53 returned to 11 sealed and 10 admitted; round 54 closed with 12
sealed and 11 admitted again (51 rejections across the 52 rounds that had
commitments; round 5 is the only round among them with none). Rounds
42-44 closed with 0 sealed commitments and 0 admitted sheets during the
validator stall described below.

The external miner `outside1` (UID 12, clean checkout, its own hotkey, syncing
questions from the published bundle) grew from 4 to 38 answered batches and
640 to 12,940 answers. It cleared the gate at 2026-12-27 09:00 and 15:00 UTC
(eligible, rank 5, coefficient and pay 0: ranked behind `jitter` and `ema`, and
its deviation had no correlation left with the residual after `trend`), then
fell back to `skill not significant` for twelve epochs (own skill from +4.19%
to +4.57%), and cleared the gate again at 2026-12-30 21:00 and stayed eligible
through 2027-01-02 09:00 (38 batches, own skill +5.34%, rank 5, coefficient and
pay 0).

Two more independent miners registered on 2026-12-29: UID 13 `ext-generalist`
(Windows/WSL, block 8765223) and UID 14 `ext-regime` (native Windows, block
8765330). `ext-regime` sealed and was admitted in rounds 38 and 39, the first
sheets from a third-party node, and did not seal rounds 40-54. Its answers
total 795 across 4 batches (rounds 38 and 39 at both horizons) with own skill
+15.32%, still `skill not significant` (four answered batches cannot clear the
batch-clustered test). `ext-generalist` registered on 2026-12-29 and sealed
admitted sheets in rounds 46, 47, 50, 51 and 54 (none in rounds 48-49 or 52-53);
its answers entered scoring at 2026-12-31 15:00 UTC and now total 1,280 across 6
batches (own skill +4.36%, `skill not significant`).

On 2026-12-30 the operator validator stalled from about 08:00 UTC. A historical
anchor read for a 09:00 resolution used `data.anchor`, which interpolates block
times at 12 s per block; a finney timestamp discontinuity inside the search
window made it walk backwards one block per request (about 2.5 s each at archive
pace) with no per-request timeout, and the supervisor's 600 s stale-heartbeat
rule restarted the validator before the walk could finish. The second validator
(no supervisor, `--no-weights`) kept running; its five missing cached sections
(1798621200, 1798639200, 1798642800, 1798660800, 1798664400) were copied into
the operator data directory at 23:55 UTC, the stalled process was restarted,
and the operator validator caught up in under a minute, writing the same round,
resolution and epoch files as the second validator byte-for-byte. The 09:00 and
15:00 epochs were scored offline and had no weight push of their own; the 21:00
epoch was pushed at block 8777556 (extrinsic 8777558-0008). Because round
documents for rounds 42-44 were only written after their commit windows (for
round 44, in the catch-up pass), those rounds closed with zero sealed
commitments; new commitments resumed in round 45 (opened 02:01 UTC), which
closed with 11 sealed commitments, 10 admitted sheets and the replay copy
rejected.

## 8. Parameters

| parameter | value | where |
| --- | --- | --- |
| round period, commit window | 6 h, 1 h | `rounds.Schedule` |
| reveal delay after close | 60 s | `rounds.Schedule` |
| horizons | 6 h, 24 h | `rounds.Schedule` |
| subnets per round | 16, by `SubnetTaoInEmission` | `factory.FactoryParams` |
| rungs | −2.5, −0.8, 0, +0.8, +2.5 volatility scales | `factory.RUNGS` |
| volatility lookback, minimum samples | 28 rounds, 8 | `factory.FactoryParams` |
| reference prior weight | 100 pseudo-observations | `factory.FactoryParams` |
| sheet resolution | 0.5% | `sheet.STEP_BP` |
| scoring window | 14 days | `store.config_document` |
| gate | Z² = 25/2, ≥ 20 batches, ≥ 40 answers | `contribution.Params` |
| overtaking | skill higher by 5% and paired difference at Z = 2 | `contribution.Params` |
| full payout | oracle skill ≥ 10% | `contribution.Params` |

## 9. Reproduce

```bash
uv sync --extra miner
uv run pytest -q src/taotell/oracle     # scoring, sheets, factory, engine, lab, backtest, experiments
uv run taotell prove-mechanism --compare
uv run taotell oracle backtest
uv run taotell oracle experiment         # stickiness and payout concentration (about a minute)
```
