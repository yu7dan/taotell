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

## Development

P0 contains docs and directory skeletons only. Code, dependencies, and commands are added by the core, mechanism, and product workstreams after P0 freeze.
