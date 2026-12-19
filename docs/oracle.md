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
2. **Pay for added information, not for accuracy.** A miner earns its additive
   share of the error the oracle removes. A second copy of a model adds
   nothing and earns nothing.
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
| moving price, 24 h | 4,480 | 0.1488 | 0.1091 | −27% |
| emission, 6 h | 4,420 | 0.1554 | 0.1468 | −6% |
| emission, 24 h | 4,360 | 0.1506 | 0.1406 | −7% |
| pool depth, 24 h | 4,480 | 0.1530 | 0.1420 | −7% |
| spot price, 24 h | 4,480 | 0.1506 | 0.1493 | −1% |

The spot price is the honest hard case: nothing built from past prices beats
its base rate, as an efficient market predicts. It stays in the round because
it is the question people ask first, because a miner with real private
information can still be paid there, and because a miner without any should
abstain — which costs nothing.

```bash
uv run --extra miner taotell oracle backtest
```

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
5% level across 256 UID slots. The window must hold at least 20 batches and the
miner at least 40 answers.

**Duplicates.** Sheets that are identical over the whole window are one sheet;
only the most senior identity enters the fit.

**Fit.** Over the eligible miners,

```text
c = argmin  sum_q ( r_q - sum_i c_i d_iq )^2  +  sum_i ridge_i c_i^2 ,    0 <= c_i <= 1
```

solved by cyclic coordinate descent in fixed point. The ridge is one millionth
of the reference loss for the most senior miner and inversely proportional to
seniority for the rest: too small to move the fit, it only decides how
near-identical sheets share one credit.

**Pay.** `pay_i = c_i * <d_i, r>` — the miner's additive share of the error the
fit removed. Weights are proportional to pay.

**Burn.** The oracle's skill is the share of the reference's Brier loss it
removes. Miners together receive `min(1, skill / 10%)` of the emission; the rest
goes to UID 0. A window in which nobody passes the gate burns everything.

**The published forecast** for an open question is
`b_q + sum_i c_i (p_iq - b_q)` with the coefficients of the latest epoch,
clamped to 1%..99%.

### Why this rule

Paying in proportion to accuracy pays every copy of a good model. Paying the
leave-one-out value pays nobody when two miners carry the same information, and
lets a copier erase an honest miner. Paying Shapley values still rewards
splitting. The fit above has the property we want and can state exactly:

> An attacker's identities never earn more than the best single sheet it could
> have submitted with the same information.

Because pay is additive in the fitted combination, `k` copies of a deviation
share the coefficient one copy would have had. The same attacks, on the same
synthetic worlds, under three rules (`taotell prove-mechanism --compare`):

| attacker's share of emissions | (score − 0.75), no reference | gate, then ∝ skill | contribution (deployed) |
| --- | ---: | ---: | ---: |
| one identity, one real model | 19.9% | 26.5% | 43.9% |
| 10 exact copies of that model | 71.3% | 78.2% | 43.9% |
| 40 copies with 3% jitter | 90.7% | 93.2% | 45.7% |
| 20 identities copying the public reference | 67.8% | 0% | 0% |
| 100 identities = reference + noise | 90.1% | 0% | 0% |
| 5 late registrants with the best miner's exact sheets | 61.1% | 72.4% | 0% |

The first column is the rule this subnet deployed before.

On the mainnet backtest the rule does what it says. Four reference miners all
beat the reference; the one whose information the others already carry is
eligible and unpaid:

| miner | answers | own skill over reference | coefficient | weight |
| --- | ---: | ---: | ---: | ---: |
| generalist (all families) | 22,220 | +9.1% | 0.699 | 70.3% |
| ema (moving price only) | 4,480 | +25.8% | 0.328 | 16.9% |
| flow (emission, pool depth) | 13,260 | +5.2% | 0.179 | 6.7% |
| momentum (all families, fewer features) | 22,220 | +4.4% | 0.000 | 0.0% |
| burned | | | | 6.1% |

The oracle removes 9.4% of the reference's Brier loss; full payout is at 10%.

## 5. Attacks

`taotell prove-mechanism` runs the deployed `compute_epoch` — not a model of
it — against a fixed honest population plus an attacker, on synthetic worlds
where questions in a batch share a common shock. An identity attack is compared
with the same attacker running one identity; a no-skill attack with zero. A row
over its bound fails the test suite.

| # | attack | attacker share | vs one identity | defense |
| ---: | --- | ---: | ---: | --- |
| 1 | 10 exact copies of one model | 43.9% | 1.00× | identical sheets share one coefficient |
| 2 | 10 copies with 3% jitter | 44.6% | 1.02× | redundant deviations split one payment |
| 3 | 40 copies with 3% jitter | 45.7% | 1.04× | same |
| 4 | 10 copies with 10% jitter | 11.7% | 0.27× | jitter wide enough to decorrelate destroys the skill it copies |
| 5 | one forecast split into a noise-cancelling pair | 44.0% | 1.00× | each half must pass the gate alone; pay is additive |
| 6 | one model split across two identities by question | 12.9% | 0.29× | an abstention is the reference, so each half is half the edge |
| 7 | report 80% of the true deviation | 41.9% | 0.95× | the fit rescales |
| 8 | report 50% of the true deviation | 28.4% | 0.65× | coefficients are capped at 1 |
| 9 | report 200% of the true deviation | 0% | 0× | overconfidence loses Brier skill and fails the gate |
| 10 | answer only the third of questions with the largest disagreement | 25.8% | 0.59× | skill is summed over the window, not averaged over answers |
| 11 | 50 identities forecasting 50/50 | 0% | | worse than the reference |
| 12 | 20 identities copying the public reference | 0% | | zero deviation is a zero vector |
| 13 | 100 identities with uniform random forecasts | 0% | | negative skill |
| 14 | 100 identities = reference + 5% noise | 0% | | negative expected skill |
| 15 | 250 identities betting a random market direction per batch | 0% | | batch-clustered standard error |
| 16 | 250 identities nudging each question at random | 0% | | family-wise significance level |
| 17 | 5 late registrants with the best miner's exact sheets | 0% | | identical sheets are one sheet; the senior identity keeps it |
| 18 | 100 late registrants with the best miner's exact sheets | 0% | | same |
| 19 | 5 identities re-implementing the best miner's model, each with its own noise | 71.5% | 1.12× | no better than one identity submitting the average of the five |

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
- **A better copy of your model displaces you.** Row 19: someone with the same
  information and a less noisy implementation takes the credit, through one
  identity or five (five earn 1.12× what one identity averaging them would).
  That is competition, and it is harsh on incumbents.
- **Credit for overlapping information is decided by the fit.** In the lab the
  best honest miner drops from 71% to 13% when a miner arrives whose
  information, combined with others', spans most of its own. Nothing was
  stolen, but the swing is large.
- **The gate is a threshold.** A model whose skill is near 3.54 standard errors
  lands on either side by luck. During design, with the requirement set to 12
  batches and a 12-batch window, 40 jittered copies of such a model earned 1.7×
  one identity in the lab; with 20 batches the same attack was 1.08×. This is
  why 20 batches are required.
- **Coefficients are fitted in-sample.** In design simulations, refitting with
  each batch held out lowered the share of an attacker with 60 to 200 jittered
  copies by about one percentage point. Cross-fitting is not implemented.
- **Scale.** A miner that reports 50% of its true deviation loses a third of
  its pay; one that reports 200% fails the gate. Between 100% and the point
  where Brier skill is lost, over-reporting is not penalised.
- **No stake at risk.** A miner cannot lose anything but its registration fee.
  The gate keeps noise out; it does not punish it.
- **One operator today.** Every miner and the validator on NetUID 674 are run
  by the author. The design does not need them to be: an independent validator
  needs only the chain. Proving that with a second validator on a separate
  machine is in progress.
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
| generalist, ema, flow, momentum | fitted models on different features | paid for distinct information |
| coin | 50% on everything | fails the gate |
| reference | the public reference on everything | zero deviation, unpaid |
| noise | reference plus random noise | fails the gate |
| clone | exactly the generalist's sheet under a second hotkey | "duplicate of" the senior hotkey |
| jitter | the generalist's sheet plus ±1% noise | shares the generalist's credit |
| replay | the generalist's ciphertext bytes, copied from chain state | rejected: sealed for a different hotkey |
| late | the generalist's sheet, sealed after the close block | not admitted |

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
| ridge | 10⁻⁶ of the reference loss, ∝ 1 / seniority | `contribution.Params` |
| full payout | oracle skill ≥ 10% | `contribution.Params` |

## 9. Reproduce

```bash
uv sync --extra miner
uv run pytest -q src/taotell/oracle     # scoring, sheets, factory, engine, lab, backtest
uv run taotell prove-mechanism --compare
uv run taotell oracle backtest
```
