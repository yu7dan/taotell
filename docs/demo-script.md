# 2-Minute Demo Script

Principle: write the shots first, then the code. Every shot has a "must be true" check; if it cannot be true, do not shoot it.

Narration: English for the submission. A Chinese-subtitled cut for the owner is a separate file and is not stored in this repo.

## 0:00–0:08 · Opening

**Screen**: Board, first screen. One line at the top, ten questions below.

**Voiceover**:
"This is a prediction subnet on Bittensor. Every question gets a probability, and every result is settled in public against on-chain data."

**Must be true**: the first screen shows the positioning, at least six questions, the close time, and the consensus probability without scrolling.

## 0:08–0:20 · Board

**Screen**: slow scroll, stop at Q1.

**Voiceover**:
"Ten questions today: subnet miner counts, earnings concentration, validator counts, emissions, and two price questions. Every question has a fixed close time and a fixed settlement source."

**Must be true**: all ten are real questions, not placeholders; categories and close times are correct.

## 0:20–0:35 · Question detail

**Screen**: open Q1. Title, large probability, four rules.

**Voiceover**:
"Open a question. The rules are frozen at creation: source, close time, edge cases, and what counts as void. The title is just a title; the rules are the contract."

**Must be true**: the four rules exist and read the same fields as the settler.

## 0:35–0:50 · Consensus and distribution

**Screen**: forecast histogram; hover over 0.72; participant list.

**Voiceover**:
"Forty-one miners have submitted. The consensus is not the mean; it is the stake-weighted median. Dispersion is published next to it so one large holder cannot drag the consensus."

**Must be true**: the distribution comes from real submissions; the weighted median and dispersion are computed, not hardcoded.

## 0:50–1:05 · Miner submission

**Screen**: the miner terminal runs the submit command (probability 0.72 + reason hash), then the commit appears on the web. v1 does not demo web submission and does not mention a hosted entry.

**Voiceover**:
"Miners do not click a web form. They run the miner program, which submits the probability and the reason hash through the protocol. Before close only the hash is public; after close it is revealed, so copying does not work."

**Must be true**: submission goes through the miner → validator protocol; the web is read-only; the commit hash is auditable in the chain/database; no reveal means invalid.

## 1:05–1:20 · Settlement and score

**Screen**: switch to a settled question. Outcome YES, Brier 0.0784, score 0.9216, leaderboard change.

**Voiceover**:
"When the question closes, the chain snapshot is published and every miner is scored by Brier. Being right is not a perfect score; 0.72 beats 0.99 because calibration matters more than confidence."

**Must be true**: at least one question actually went open → close → settle → score; the score can be recomputed.

## 1:20–1:35 · Track record

**Screen**: Track record page. Calibration curve, Brier trend, hit rate by category, miner leaderboard.

**Voiceover**:
"This is the subnet's track record: calibration, Brier over time, hit rate by category. Readers do not have to trust a model; they can read the history."

**Must be true**: the curve comes from real history; at least five questions have settled.

## 1:35–1:50 · Mechanism and attack evidence

**Screen**: How it works page. Four-step diagram + seven attack results.

**Voiceover**:
"The mechanism is not just a claim. Before launch we ran seven attacks: lazy, copy, collusion, sybil, stale, noise, and an honest baseline. This is the result table."

**Must be true**: all seven attacks have reproducible tests and results; failures are disclosed.

## 1:50–2:00 · Close

**Screen**: NetUID and runtime status; last frame is the Board.

**Voiceover**:
"The subnet is live on Bittensor testnet; the NetUID is here. This is not one model claiming accuracy. It is a group of miners competing under public scoring."

**Must be true**: the NetUID exists; the validator and at least one miner are running.

## If time is short, cut

1. Q10 price question (keep Q9)
2. Category hit rates (keep calibration and Brier)
3. Miner leaderboard (keep consensus and distribution)

Never cut: the four rules, commit-reveal, real settlement, calibration curve, seven attacks, NetUID.
