# G4 attack harness

Status: simulated, reproducible, regenerated 2026-12-19 · maintainer: mechanism workstream

All seven checks are **simulated** (`simulated: true`). They use real signed
sr25519 records or the shared fixed-point scoring math, and a fixed clock, but
no live chain is modified and no wallet is used. Raw evidence is written under
`data/attacks/<check>.json`; the fixed-schema summary is
`data/attacks/results.json` for the product how-it-works page.

## Results

| check | status | simulated | raw_sha256 | evidence |
|---|---|---|---|---|
| honest | pass | true | `sha256:4023af7d249967c19030367427ae69ae56c967511ed45ca86e84d67e45ae999b` | `data/attacks/honest.json` |
| lazy | pass | true | `sha256:271b4989ebb1984f397766a8a7fec0bf674ee71308212d43fca10fff788524f8` | `data/attacks/lazy.json` |
| copy | pass | true | `sha256:1271189eb95f6cf564cbe06029a3cb4c8e7908dba178fdc02e3da40bb8af8a92` | `data/attacks/copy.json` |
| collusion | pass | true | `sha256:20bab8ab34b77db72aca798ae23a9e1465d1d8706dda7838f4ee3fd7e7434df1` | `data/attacks/collusion.json` |
| sybil | pass | true | `sha256:7a60a5b5b56934a82a4b06da08bc9ce9e74745005d751e480cf9539445493a7c` | `data/attacks/sybil.json` |
| stale | pass | true | `sha256:2f486b49937620043bd2d12b61ebc16cf16437becef4b3d1cd18743caff86712` | `data/attacks/stale.json` |
| noise | pass | true | `sha256:be54932a6cbde891fe9b943131e34c6a775185a5081ea7385541e2b5407b2000` | `data/attacks/noise.json` |

## What each check does

1. **honest** — three deterministic bootstrap keypairs commit and reveal
   calibrated probabilities on five synthetic questions; all 5 questions are
   resolved, finalized, scored, recorded and re-verified from signed records.
2. **lazy** — a miner commits in round 1 and never reveals. Round 1 has no
   score for it; every round-2 submission from that hotkey is excluded by the
   next-round cooldown; round 3 is clean again. The same eligibility rule is
   wired into `ValidatorService.ensure_scores()` on the live runtime path.
3. **copy** — a commit at `closes_at` is rejected, and copying a revealed
   forecast without one's own commit is rejected (`NoSubmission`); only the
   original miner scores.
4. **collusion** — exact-vector clone cluster: three miners with identical
   per-question score vectors are grouped; the cluster's combined raw weight is
   scaled down to its strongest member's raw weight, so clones hold far less
   than linear stake would give them. Statistical near-clone correlation is
   explicitly **not** implemented.
5. **sybil** — one 100 TAO coldkey versus the same 100 TAO split across ten
   coldkeys with identical forecasts. Linear stake is Sybil-neutral (no
   `isqrt` amplification) and the clone cluster is capped, so the split earns
   no more than the single coldkey.
6. **stale** — reveal before `closes_at` is rejected, and commit at/after
   `closes_at` is rejected.
7. **noise** — a constant 50% forecaster (score 7500 bp) earns **zero weight**
   and is `not_ranked`; the calibrated forecaster earns weight.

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
- Collusion covers exact identical score vectors only; statistical near-clone
  detection is not implemented.
