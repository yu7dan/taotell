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
| honest | pass | true | `sha256:8d960d1970cb0ebdcdbb07ffe9a00e461f838fbdfb238f50309758a9b45efd01` | `data/attacks/honest.json` |
| lazy | pass | true | `sha256:58ef7cdb06f0837950712f729b6c1afc17a66a40ee2b5f5656b4b1d391a3625c` | `data/attacks/lazy.json` |
| copy | pass | true | `sha256:4704e32eeef0e534dcf396e7327c0dc2bff3238a3c38ddf8a4ca67df92df0232` | `data/attacks/copy.json` |
| collusion | not_implemented | true | `sha256:047ab084181d3a16cb1fb2d9fc81975b91b937624abf52b2b91bc229e3acc716` | `data/attacks/collusion.json` |
| sybil | pending_core_fix | true | `sha256:39a9abe106aff9ba917a610e5e2e52bc0b2a49f3b24f43217fc299139bd0732f` | `data/attacks/sybil.json` |
| stale | pass | true | `sha256:977da366600e34b2121c672b7bafa59bbbcbf92b703c18f3ad2fb380bd09acaa` | `data/attacks/stale.json` |
| noise | pass | true | `sha256:1abc8116b05b43c4b556d66dedb9baf5056be0a20932a713e0e84f55abd833d6` | `data/attacks/noise.json` |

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
