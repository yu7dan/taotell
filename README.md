# TaoTell

A prediction subnet on Bittensor: miners submit probabilistic forecasts, validators score them against delayed ground truth, and weights and emissions reward calibration. The web board is a window into the subnet.

## Status

P1 · NetUID validation in progress (started 2026-12-06)

## What it is

- A Track 1 subnet: forecasts are the digital commodity; miner, validator, weights, and emissions are the core.
- A public board and API: questions, consensus probabilities, settlements, and track record.
- A miner entry point: CLI only. The web is read-only in v1.
- A reproducible evidence system: every question, submission, and score has a record and a hash.

## What it is not

- Not a betting platform. No user funds, no outcome tokens.
- No self-built wallet, staking, or trading. Use Bittensor primitives.
- Not a market dashboard, chat app, or TUI.
- No browser wallet connect, no browser signing, no hosted miner in v1.

## Layout

```text
docs/            product, plan, cluster, interfaces, questions, demo script
src/taotell/
  subnet/        miner, validator, protocol, chain I/O
  mechanism/     questions, commit-reveal, Brier, settlement, records
  api/           read-only API
web/             board
wireframes/      wireframes
tests/           tests
scripts/         dev and ops scripts
deploy/          deployment
data/            questions, snapshots, submissions, settlements, scores
reviews/         independent review reports
```

## Docs

- [Product](docs/product.md)
- [Plan](docs/plan.md)
- [Cluster](docs/cluster.md)
- [Interfaces](docs/interfaces.md)
- [Questions](docs/questions.md)
- [Demo script](docs/demo-script.md)
- [Decisions](docs/decisions.md)

## Quickstart

```bash
uv venv && source .venv/bin/activate
uv pip install -e .           # bittensor 11.3.8 + python-socks (SOCKS proxy support)
uv run pytest src/taotell/subnet/tests   # protocol, scoring, end-to-end records

# read-only: current testnet head, wallet balance, registration costs
uv run python scripts/g1/01-connect.py --network test --wallet-name taotell --hotkey validator
```

`python-socks[asyncio]` is a hard dependency here: bittensor connects through
`websockets`, and a SOCKS system proxy (Clash and friends) fails with
`connecting through a SOCKS proxy requires python-socks` without it.

## Development

Specs are frozen in `docs/interfaces.md` (contract v2). The subnet runtime lives
in `src/taotell/subnet/`; G1 evidence and its re-runnable scripts are in
`docs/evidence/g1.md` and `scripts/g1/`.
