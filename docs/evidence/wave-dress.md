> Historical note (2026-12-19): the weight rows below were produced under
> the earlier 5000 bp + `isqrt(stake)` + 2000 bp coldkey-cap rule. Current rule:
> strict >7500 bp floor, linear stake, exact-vector clone cap, UID 0 burn.

# Wave dress rehearsal (synthetic, testnet 674)

Status: **rehearsal, not wave evidence.** The ten questions below are synthetic
and were generated for this run; they are not the official twenty questions, and
nothing here is a claim about the live waves. The purpose was to prove that the
operations kit (`scripts/wave-run.sh` + `scripts/wave-status.sh`) drives a real
validator and three miners end to end, and to expose runtime bugs before 12/17.

- Host: the single development host (macOS), tested 2026-12-06 11:26–11:36Z
- Chain: testnet `wss://test.finney.opentensor.ai:443`, subnet **674**
- Identities: validator `5GYZ…john` (UID 0), miners `5CXV…WdfN` (UID 1),
  `5HNJ…DxXG` (UID 2), `5CPt…Ua8` (UID 3) — bootstrap identities, clearly labelled
- Data root: `data/local/wave-dress` (rehearsal only; **not** committed, **not**
  `data/` used by the live waves)

## Command

```bash
scripts/wave-dress.sh --data data/local/wave-dress --port 8093 --wait 900
```

The script writes ten schema-2 chain questions on 674 (thresholds 2..11,
staggered anchors over ~6 minutes), starts the real supervisor
(`wave-run.sh start --data … --port 8093 --dispute-seconds 10 --poll 5`), waits
for the scores, stops the group, and runs the independent verifier.

## Result

```
questions       10/10 finalized
scores          30            (3 bootstrap miners x 10 questions)
verifier        taotell verify --all --data data/local/wave-dress
                n_questions=10, ok=true
heartbeat       {"finalized": 10, "open": 0, "pending": 0, "scored": 30, "total": 10}
errors          []   (runtime errors and evidence-join errors both empty)
weight push     extrinsic 8601220-0007
                block 8601217
                reveal_round 34585830
                vector 2000/2000/2000 bp (u16 13107 each) — equal-weight fallback,
                see the stake note below
```

Anchors and per-question outcomes (all on testnet 674, `SubnetworkN`):

| threshold | observed UIDs | outcome |
|---|---|---|
| >= 2 | 4 | 1 |
| >= 3 | 4 | 1 |
| >= 4 | 4 | 1 |
| >= 5 | 4 | 0 |
| >= 6 | 4 | 0 |
| >= 7 | 4 | 0 |
| >= 8 | 4 | 0 |
| >= 9 | 4 | 0 |
| >= 10 | 4 | 0 |
| >= 11 | 4 | 0 |

`scripts/wave-status.sh` on the same data root reports `scored=10`, exit 0, and
exits 1 with `--max-age 1` (stale heartbeat), which is the cron/launchd signal.

## UID1 stake (so a bootstrap miner without stake can earn weight)

Before the rehearsal UID 1 (`5CXV…WdfN`) had `alpha_stake_rao = 0`; under
`raw_weight = (decayed_score_bp - 5000) * isqrt(alpha_stake_tao)` it was absent
from stake-weighted vectors (as observed in G2).

| attempt | result |
|---|---|
| 0.5 TAO, default 5% tolerance | rejected: `Slippage is too high` (tx `8601111-0009`) |
| 0.5 TAO, 50% tolerance | rejected: `Slippage is too high` (tx `8601115-0006`) |
| 0.09 TAO | rejected: `Slippage is too high` (tx `8601119-0005`) |
| 0.05 TAO | rejected: `Slippage is too high` (tx `8601122-0007`) |
| **0.02 TAO** | **success** (tx `8601125-0006`), alpha_stake 0 → **9,700,356,685 rao** |

The 674 AMM pool is thin (`SubnetTAO ≈ 1.98 TAO`, `SubnetAlphaIn ≈ 968 alpha`),
so the chain's price-impact limit rejects anything above roughly 0.02 TAO; the
0.02 TAO buy is the smallest amount that yields a non-zero
`isqrt(alpha_stake_tao)` (9.7 alpha → `isqrt(9) = 3`). Rewards to UID1 are
therefore possible in stake-weighted vectors; the dress run itself pushed the
equal-weight fallback because all three miners scored below the 5000 decayed
threshold, which masks stake.

Projected vector with the same code at a reference decayed score of 9000
(computed offline with the live metagraph, **no weights pushed**):

```
weights_bp  {5CX…WdfN: 2000, 5HNJ…DxXG: 2000, 5CPt…Ua8: 2000}
u16         {5CXV…: 13107, 5HNJ…: 13107, 5CPt…: 13107}
```

The per-coldkey cap (2000 bp) binds with three miner coldkeys, so the vector sums
to 6000; UID1 is present, which is the point of the stake.

## Two runtime bugs the rehearsal exposed (fixed)

1. **Snapshots collided when several questions resolved in the same block.**
   The snapshot path was `snapshots/<chain>/<block>.json`, so a later question's
   capture overwrote an earlier one and the validator died with
   `ValueError: snapshot sha256 does not match the recorded reference`. The wave
   resolves eight mainnet questions at 00:00Z, so this would have broken 12/24.
   Snapshots are now `snapshots/<chain>/<block>-<question_id>.json`; each
   resolution records its own path and the verifier reads that path. Regression
   test: two questions resolving on the same block keep separate snapshots and
   both score.
2. **One websocket per read.** Each chain port call opened a new connection, so a
   tick resolving ten questions made dozens of handshakes and could take
   minutes. The port now reuses one connection inside a tick and drops it before
   the next `asyncio.run` (a websocket cannot cross event loops); each read is
   wrapped in a 45 s timeout with reset and backoff on retryable errors.

## Scope note

What is proven here is the operations kit and the chain-resolution path on a
synthetic batch: supervisor idempotence, heartbeat/status reporting, 10/10
finalization, 30 scores, verifier agreement, and the same-block/connection
fixes. It is **not** evidence about the official twenty questions, the mainnet
chain questions, price settlements, or the live wave calendar; those are covered
by the wave runbook and will be recorded separately during the waves.
