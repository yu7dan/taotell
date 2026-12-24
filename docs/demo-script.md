> [!WARNING]
> **LEGACY (First Mechanism — Superseded on 2026-12-19).** This script describes the retired hand-written wave tournament. The live subnet is the chain-native probability oracle documented in [README.md](../README.md) and [docs/oracle.md](oracle.md).

# 2-Minute Demo Script

Principle: write the shots first, then the code. Every shot has a "must be true" check; if it cannot be true, do not shoot it.

Status: target script, not a claim about the current build. The seven attack
checks have raw results in `data/attacks/` (seven pass, including the minimal
exact-vector clone-cluster collusion cap); the numbers shown on screen must be the real ones in
`data/attacks/results.json`, and any check without a raw result must be shown
as `not run`.

Narration: English for the submission. A Chinese-subtitled cut is a separate file and is not stored in this repo.

## 0:00–0:08 · Opening

**Screen**: Board, first screen. One line at the top, twenty questions below.

**Voiceover**:
"This is a prediction subnet on Bittensor. Every question gets a probability, and every result is settled in public against a named data source: a pinned chain block or a named exchange candle."

**Must be true**: the first screen shows the positioning, at least six questions, the close time, and the consensus probability without scrolling.

## 0:08–0:20 · Board

**Screen**: slow scroll, stop at Q1.

**Voiceover**:
"Twenty questions across two waves: registered UIDs, earnings concentration, validator permits, emissions, and price questions. Every question has a fixed close time and a fixed settlement source."

**Must be true**: all twenty are real questions, not placeholders; categories and close times are correct.

## 0:20–0:35 · Question detail

**Screen**: open Q1. Title, large probability, five rules.

**Voiceover**:
"Open a question. The rules are frozen at creation: source, close time, edge cases, and what counts as void. The title is just a title; the rules are the contract."

**Must be true**: the five rules exist and read the same fields as the settler.

## 0:35–0:50 · Consensus and distribution

**Screen**: forecast histogram; hover over 0.72; participant list.

**Voiceover**:
"Three bootstrap miners have submitted. The consensus is not the mean; it is the median, stake-weighted once five miners hold at least 1 TAO. With three bootstrap miners today the page says the median is unweighted. Dispersion is published next to it so one large holder cannot drag the consensus. The label says bootstrap, not external users."

**Must be true**: the distribution comes from real submissions; the weighted median and dispersion are computed, not hardcoded.

## 0:50–1:05 · Miner submission

**Screen**: the miner terminal runs the submit command (probability 0.72 + reason hash), then the commit appears on the web. v1 does not demo web submission and does not mention a hosted entry.

**Voiceover**:
"Miners do not click a web form. They run the miner program, which submits the probability and the reason hash through the protocol. Before close only the hash is public; after close it is revealed, so copying does not work."

**Must be true**: submission goes through the miner → validator protocol; the web is read-only; the commit hash is auditable in the validator log and, when anchored, by a chain tx; no reveal means invalid.

## 1:05–1:20 · Settlement and score

**Screen**: switch to a settled question. Outcome YES, the real Brier and score, leaderboard change.

**Voiceover**:
"When the question closes, the pinned snapshot is published and every miner is scored by Brier. 0.72 scores well because it was calibrated. A confident 0.99 scores better only when it is right, and much worse when it is wrong."

**Must be true**: at least one question actually went open → close → reveal → settle → score; the score can be recomputed. Show both a right and a wrong 0.99 if the board has one.

## 1:20–1:35 · Track record

**Screen**: Track record page. Calibration curve, Brier trend, hit rate by category, miner leaderboard.

**Voiceover**:
"This is the subnet's track record: calibration, Brier over time, hit rate by category. Readers do not have to trust a model; they can read the history."

**Must be true**: the curve comes from real history; at least twenty questions have settled by the 01/09 shoot.

## 1:35–1:50 · Mechanism and attack evidence

**Screen**: How it works page. Four-step diagram + seven attack results.

**Voiceover**:
"The mechanism is not just a claim. We ran seven simulated attack checks: lazy, copy, collusion, sybil, stale, noise, and an honest baseline. All seven pass; collusion is a minimal exact-vector clone-cluster cap whose boundary is disclosed. Every check carries its raw result and the simulated label."

**Must be true**: all seven checks have a harness and raw results; simulated checks say simulated; failures are disclosed.

## 1:50–2:00 · Close

**Screen**: NetUID and runtime status; last frame is the Board.

**Voiceover**:
"The subnet is live on Bittensor testnet; the NetUID is here. This is not one model claiming accuracy. It is a group of miners competing under public scoring."

**Must be true**: the NetUID exists; the validator and three bootstrap miners are running.

## If time is short, cut

1. Q10 price question (keep Q9)
2. Category hit rates (keep calibration and Brier)
3. Miner leaderboard (keep consensus and distribution)

Never cut: the settlement rules, commit-reveal, real settlement, calibration curve, seven attack checks (live or simulated), NetUID.
