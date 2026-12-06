# G4 attack harness

Status: simulated, reproducible, 2026-12-06 · maintainer: mechanism workstream

All seven checks are **simulated** (`simulated: true`). They use real signed
sr25519 records, the real scoring/resolution code, and a fixed clock, but no
live chain is modified and no wallet is used. Raw evidence is written under
`data/attacks/<check>.json`; the fixed-schema summary is
`data/attacks/results.json` for the product how-it-works page.

## Results

| check | status | simulated | raw_sha256 | evidence |
|---|---|---|---|---|
| honest | pass | true | `sha256:4bce3aad67e9ceaf469b5d2574f23b2a36743977481221be3d899ce2ecab2393` | `data/attacks/honest.json` |
| lazy | pass | true | `sha256:162a7642d5c8332638eb2f3aa3fbbf9f6adaae721252d79e0ba229d30e0173d5` | `data/attacks/lazy.json` |
| copy | pass | true | `sha256:c5a0b163c1e0ec439724dcd464d27f25776f20b1826d5355905755702f2810b5` | `data/attacks/copy.json` |
| collusion | not_implemented | true | `sha256:047ab084181d3a16cb1fb2d9fc81975b91b937624abf52b2b91bc229e3acc716` | `data/attacks/collusion.json` |
| sybil | pass | true | `sha256:49fcdf448985db17abd7bdb24d6e7b111312255ec89e04a715fb4ccb7449e1c6` | `data/attacks/sybil.json` |
| stale | pass | true | `sha256:26ec2d4dc23738ce402bdd3304d54ed32a9a107729b34eeed0df76380e7475de` | `data/attacks/stale.json` |
| noise | pass | true | `sha256:30087a33955a320ba08b7059d5a82d02cc7cc90874179f28d3d664dd64e7f293` | `data/attacks/noise.json` |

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
   scores. The shared hard coldkey cap holds the group at 2000 bp, so the
   status is `pass` (raw: 200 bp per hotkey, 2000 bp for the coldkey).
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
- `collusion` has no implementation; the raw file records that absence.
