# TaoTell — Pitch

## One line

TaoTell is a prediction subnet on Bittensor: miners submit one probability per
question, validators score the forecasts against delayed ground truth, and
weights and emissions reward calibration. The board is the public track record.

## The problem

Subnets already emit measurable structure: registered UIDs, validator permits,
emission concentration, incentive shares, and the prices of the assets around
them. Readers can see today's number, but there is no public, scored record of
who predicted the next one well. Dashboards show state; they do not create an
incentive to be calibrated.

## The commodity

A forecast is the commodity. Each question is one probability on a fixed
metric, a fixed source and a fixed expiry:

- chain questions pin a block at or after a UTC time and read one Subtensor
  item (SubnetworkN, ValidatorPermit, Emission, Incentive);
- price questions use a named exchange daily candle that must already be
  closed;
- every question carries structured VOID conditions, so a missing subnet or
  exchange outage is settled as VOID, not guessed.

## The mechanism

- Commit before close, reveal during the reveal window. Before close only the
  hash is public, so copying does not work.
- Score by Brier: `1 - Brier` is the question score, computed against the
  pinned snapshot or candle.
- Consensus is the median of revealed forecasts, with the mean, p25/p75 and
  IQR published next to it. It is stake-weighted only when at least five
  miners hold at least 1 TAO; otherwise it is unweighted.
- Weights are eligible after five finalized questions and require strictly
  better-than-chance skill: a 50/50 forecast (score 7500 bp) and anything worse
  earn zero weight. Raw weight is `max(0, (decayed score - 7500 bp) x linear
  stake)` with no per-hotkey or per-coldkey stake cap, exact-vector clone
  clusters share a cap equal to their strongest member, and any unallocated
  weight is burned to UID 0. Linear uncapped stake replaces the old
  `sqrt(stake)` and cap rules so splitting a wallet across hotkeys or coldkeys
  cannot increase weight.
- The contract default dispute window is 24 hours. The tournament waves use an
  explicit 2-hour window so a 12/24 chain question finalizes by 02:00Z.
- A committed-but-unrevealed submission scores nothing and cools the hotkey
  out of the next round.

## What is live

- Public Bittensor testnet **NetUID 674**; validator UID 0; three clearly
  labelled bootstrap miners (UID 1-3) with independent coldkeys.
- G1 evidence: registration, `Weights[674]` at block 8597956, one settled
  question with a real snapshot and a verified attestation.
- G2 evidence: a multi-question runtime run on testnet with three miners,
  finalized scores and a non-zero on-chain weight row.
- Twenty tournament questions in two waves: wave 1 opens 2026-12-17, wave 2
  opens 2026-12-24. Sixteen chain questions and four price questions, all with
  a pinned baseline at mainnet block 9659014.
- A ten-question daily series on testnet netuid 674: four questions opened
  2026-12-09 and 2026-12-10, six more on 2026-12-14, 15 and 16, each closing at
  12:00Z and resolving at 15:00Z the same day.
- A read-only board and API: board, question detail, consensus, records,
  miner view and calibration. The site is a static build; no wallet connect,
  no write endpoint.

## Evidence, not claims

Every commit, reveal, resolution and score is a signed record with a hash in an
append-only journal. `taotell verify --all` recomputes a question from its
pinned snapshot and checks the signatures; the G1 evidence and a clean
multi-question runtime store both verify today.

Seven attack classes were run as a simulated harness with raw results:
honest, lazy, copy, collusion, sybil, stale and noise all pass. Collusion is a
minimal exact-vector clone-cluster cap (statistical near-clone detection is not
claimed), noise asserts zero weight for 50/50, and sybil asserts that splitting
a coldkey across ten wallets cannot increase weight. Synthetic checks are
labelled simulated; no failed or unimplemented check is presented as a pass.

## Who it is for

- **Miners**: a CLI to commit and reveal forecasts; a calibration record that
  compounds across questions.
- **Validators**: one loop that resolves, scores, and pushes weights with a
  restart-safe record store.
- **Readers**: a board and API that show the forecasts and the outcomes
  without asking anyone to trust a model.
- **Question authors**: a fixed schema with a source, anchor, rule, window and
  VOID conditions, so a new question is auditable before it opens.

## Go to market

The hackathon MVP is the 20-question, three-miner testnet run plus the
reproducible evidence. The next steps are a 40-question pipeline, external
miners, a calibration leaderboard sliced by category, and API consumers who
want a public forecast track record rather than another dashboard.

## Limits we state plainly

- The three miners are bootstrap identities, not external users.
- Collusion defense is a minimal exact-vector clone-cluster cap only; statistical near-clone detection is not implemented and is disclosed.
- v1 is operator-validator authoritative; independent validators can reproduce
  the records, but the operator attestation is the one used for weights.
- The site is a static snapshot; the live Python API is optional.
- There are no user funds, no order book, no outcome tokens, and no self-built
  wallet or staking.
