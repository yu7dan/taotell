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
| honest | pass | true | `sha256:a4ba878d80dd208e63a88c5b727e91d15a654f930381677bda9ca4d91041c731` | `data/attacks/honest.json` |
| lazy | pass | true | `sha256:b968516e41dc4293e5d2962ce34540a0a2b094462066e7b21ab6cd8d88494e36` | `data/attacks/lazy.json` |
| copy | pass | true | `sha256:69c8e32168746028b33d4e3a0a73a217766a32d7a847417c18d182b05317e40c` | `data/attacks/copy.json` |
| collusion | not_implemented | true | `sha256:047ab084181d3a16cb1fb2d9fc81975b91b937624abf52b2b91bc229e3acc716` | `data/attacks/collusion.json` |
| sybil | pending_core_fix | true | `sha256:39a9abe106aff9ba917a610e5e2e52bc0b2a49f3b24f43217fc299139bd0732f` | `data/attacks/sybil.json` |
| stale | pass | true | `sha256:f5f2efd6c98328f7d089261da56905d7b41744bc2d067ce3778dcbdae5180409` | `data/attacks/stale.json` |
| noise | pass | true | `sha256:e2fbe276d55c9f875266fbf5d5e94a808c831c8a1c55653ad8b6abb7dbe8e016` | `data/attacks/noise.json` |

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
