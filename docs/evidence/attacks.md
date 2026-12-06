# G4 attack harness

Status: simulated, reproducible, 2026-12-06 · owner: mechanism

All seven checks are **simulated** (`simulated: true`). They use real signed
sr25519 records, the real scoring/resolution code, and a fixed clock, but no
live chain is modified and no wallet is used. Raw evidence is written under
`data/attacks/<check>.json`; the fixed-schema summary is
`data/attacks/results.json` for the product how-it-works page.

## Results

| check | status | simulated | raw_sha256 | evidence |
|---|---|---|---|---|
| honest | pass | true | `sha256:1178f012faf52c5aac2c1595a8afdc6750a5c1fe764204adaa8178a1085033ac` | `data/attacks/honest.json` |
| lazy | pass | true | `sha256:b711b78b9e8d7c6b41cb19b0379e3c0dcec28fcea8f8b02150d5184e6fbd8478` | `data/attacks/lazy.json` |
| copy | pass | true | `sha256:8ec17446068b3d7356167d9c8f1d26a450926cdb34712a3ad07366e9ea6a2fe5` | `data/attacks/copy.json` |
| collusion | not_implemented | true | `sha256:047ab084181d3a16cb1fb2d9fc81975b91b937624abf52b2b91bc229e3acc716` | `data/attacks/collusion.json` |
| sybil | pending_core_fix | true | `sha256:39a9abe106aff9ba917a610e5e2e52bc0b2a49f3b24f43217fc299139bd0732f` | `data/attacks/sybil.json` |
| stale | pass | true | `sha256:72a63337e4d8aaeaaa95dadabfe6b0e3ebf9041029d9a5fd9667a7208fbe05bf` | `data/attacks/stale.json` |
| noise | pass | true | `sha256:7873bc7afd551137c3d6a6567af30e796a8fec564cf6903a9e13eec71f6b2e60` | `data/attacks/noise.json` |

## What each check does

1. **honest** — three deterministic bootstrap keypairs commit and reveal
   calibrated probabilities on five synthetic questions; all 5 questions are
   resolved, finalized, scored, recorded and re-verified from signed records.
2. **lazy** — a miner commits in round 1 and never reveals. Round 1 has no
   score for it; every round-2 submission from that hotkey is excluded by the
   next-round cooldown; round 3 is clean again.
3. **copy** — a commit at `closes_at` is rejected, and copying a revealed
   forecast without one's own commit is rejected (`NoSubmission`); only the
   original miner scores.
4. **collusion** — `not_implemented`: v1 has no homogeneous-cluster discount,
   so identical probabilities from a ring are not penalized. This is reported
   honestly rather than marked pass.
5. **sybil** — ten hotkeys share one coldkey and each has five finalized
   scores. The shared coldkey cap should hold them at 2000 bp; the current
   shared `subnet.scoring` cap cannot do that when one coldkey owns every
   eligible hotkey, so the raw weight is 10000 bp and the status is
   `pending_core_fix`.
6. **stale** — reveal before `closes_at` is rejected, and commit at/after
   `closes_at` is rejected.
7. **noise** — a constant 50% forecaster has a worse total Brier score than a
   forecaster calibrated to the outcomes.

## Reproduce

```sh
PYTHONPATH=src uv run python -m taotell.mechanism.cli attacks --out data/attacks
PYTHONPATH=src uv run python -m taotell.mechanism.cli --data data/demo verify --all
uv run pytest -q tests/mechanism/test_attacks.py
```

The harness runs in a temporary data root and never writes
`data/questions` or `data/records`. `raw_sha256` is the canonical digest of
the raw payload before that field is added; `file_sha256` in
`results.json` is the digest of the written file bytes.

## Not claimed

- These are not live-chain exploit runs.
- `sybil` is not a pass until core's coldkey cap holds for a single coldkey.
- `collusion` has no implementation; the raw file records that absence.
