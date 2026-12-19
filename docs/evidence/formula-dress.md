# Mainnet formula dress rehearsal (synthetic, testnet 674 scoring)

> Historical note (2026-12-19): this rehearsal was produced under the earlier
> weight rule (5000 bp floor, `isqrt(stake)`, and a 2000 bp per-coldkey cap).
> The current rule is a strict >7500 bp floor with linear uncapped stake,
> exact-vector clone-cluster cap and UID 0 burn routing; see
> `docs/mechanism.md` §6. The signed records and reported u16 row are unchanged.
> The phrases "5000 eligibility floor" and "2000 bp each" below refer to that
> historical run.

Status: **synthetic rehearsal, not wave evidence.** These five questions were
generated for this run and are not part of the official registry. The goal was
to exercise the mainnet formula path end to end before 12/24, when sixteen
official questions resolve on mainnet: the per-question chain port (mainnet ->
finney), the snapshot adapter for `ValidatorPermit` / `Emission` / `Incentive`
formulas, same-block snapshot isolation, and scoring with the testnet 674
identity.

- Date: 2026-12-06 12:54–13:04Z
- Data root: `data/local/formula-dress` (rehearsal only, not committed)
- Questions: `chain_id=mainnet`, resolved on finney
- Scoring identity: testnet 674 metagraph (validator `5GYZ…john` UID 0,
  miners `5CXV…WdfN` UID 1, `5HNJ…DxXg` UID 2, `5CPt…Ua8` UID 3)
- Dispute window: 60s, poll 5s

## Command

```bash
scripts/formula-dress.sh --data data/local/formula-dress --port 8096 --wait 900
```

The script writes five schema-2 questions (open now-10s, close +60s, reveals
+120s, resolve +180s/+181s), starts the real supervisor (`wave-run.sh start
--dispute-seconds 60 --poll 5`), waits for five finalized questions and fifteen
scores, stops the group and runs the verifier. The first validator tick was
stopped by the operator after it ran long (~40s for five mainnet captures:
each question reads subnet metadata, the metagraph and three storage vectors at
its anchor); the run was resumed with `wave-run.sh start` on the same append-only
store and finished normally. No records were edited or backdated.

The script refuses to reuse a non-empty data directory unless `--reset` is
passed (the rehearsal directory from this run still exists, so a rerun needs
`--reset`); it only accepts paths under `data/local/`, and `--prepare-only`
writes the questions without starting the supervisor.

## Result

```
questions       5/5 finalized
scores          15 (3 bootstrap miners x 5 questions)
anchors         all five on finney block 9663140 (same block)
snapshots       five distinct files <block>-<question_id>.json, each carrying
                the raw Incentive/Emission/ValidatorPermit queries
verifier        uv run taotell verify --all --data data/local/formula-dress
                n_questions=5, ok=true
store.verify    {"ok": true, "problems": [], "journal_lines": 70,
                 "journal_head": "sha256:e635dfe846d7f6f424e6f7ba56cc860256070d44394978368024c3ec37165dca"}
runtime errors  [] (runtime and evidence-join errors both empty)
```

| question | formula / kind | netuid | threshold | observed | outcome |
|---|---|---|---|---|---|
| `fd-mainnet64-permit-20-20261206` | `validator_permit_true_count` | 64 | >= 20 | 20 permits | 1 |
| `fd-mainnet18-emission-sum-20261206` | `emission_sum_rao` | 18 | >= 1,476,000,000,000 rao | 1,476,008,231,665 rao | 1 |
| `fd-mainnet42-emission-top1-20261206` | `emission_top1_share_bp` | 42 | >= 2500 bp | 2332 bp | 0 |
| `fd-mainnet18-incentive-top1-20261206` | `incentive_top1_share_bp` | 18 | >= 5500 bp | 6102 bp | 1 |
| `fd-mainnet42-uids-20261206` | `SubnetworkN` threshold | 42 | >= 450 uids | 414 uids | 0 |

The observed values match a direct finney read at the same time (validator
permits 20, emission sum 1476.008 TAO, emission top-1 share 23.32 %, incentive
top-1 share 61.02 %, 414 registered UIDs), so the formulas recompute from the
recorded snapshots rather than trusting the caller.

Scores (brier/score basis points, identical for the 674 scoring identity across
questions):

| question | miner range (score_bp) | note |
|---|---|---|
| permit count | 9804–9900 | all three predicted >= 20 correctly |
| emission sum | 9775–9879 | predicted >= 1476 TAO correctly |
| emission top-1 share | 1719–2775 | predicted high, observed 2332 < 2500 (wrong side) |
| incentive top-1 share | 9831–9856 | predicted >= 55 % correctly |
| SubnetworkN | 2256–2604 | predicted >= 450, observed 414 (wrong side) |

Per-miner mean score over the five questions: 6800, 6994, 6696 bp — all above
the 5000 eligibility floor (historical rule; current floor is >7500), each with five finalized questions.

## Weights

All five questions reached the weight gate: three miners eligible, decayed score
above 5000, and the aggregate vector is the same equal-weight vector that is
already revealed on testnet 674:

```
{"5CPt…Ua8": 13107, "5CX…WdfN": 13107, "5HNJ…DxXg": 13107}   (historical u16, 2000 bp each under the old cap)
```

The runtime skipped the push with `reason: already revealed on chain`: the live
`Weights[674][0]` row read at block 8601662 is
`{1: 0.3333333333333333, 2: 0.3333333333333333, 3: 0.3333333333333333}`, which is
exactly this vector (equal-weight fallback because the three miners' decayed
scores are close and the per-coldkey cap binds). That row came from the earlier
dress push `8601220-0007` (block 8601217, reveal round 34585830), which had
already revealed. So this run proves the gate and the vector but pushed no new
transaction — nothing to duplicate.

## What this does not prove

This is a rehearsal on **synthetic** questions; it does not prove the official
mainnet questions, the 12/24 calendar, price settlements, or the live wave.
Those remain covered by the wave runbook and will be recorded during the waves.
The rehearsal did not surface formula or data-fetch bugs; the only surprise was
the duration of the first tick, which is the cost of five mainnet captures in one
pass and is bounded by the per-read timeout.
