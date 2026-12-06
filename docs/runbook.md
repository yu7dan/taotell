# Live Wave Runbook

The live waves run on the single host. There is no VPS: the read-only site is a
static build, and the validator plus three bootstrap miners are local
processes. This runbook is for the operator (root) during 12/17-01/09.

## What runs

- one validator loop: `taotell validator run --data data --network test
  --netuid 674 --wallet-name taotell --hotkey validator --port 8091
  --dispute-seconds 7200 --poll 30`
- three miner loops, each posting to the validator:
  `taotell miner run --data data --validator-url http://127.0.0.1:8091
  --wallet-name <wallet> --hotkey <hotkey> --seed <n> --poll 30`
- wallet/hotkey pairs: `taotell/miner` (seed 1), `miner2/default` (seed 2),
  `miner3/default` (seed 3)

The validator reads chain questions on the chain named in the question
(`mainnet` -> `finney`, `test` -> `test`) and pushes weights on testnet 674.
The three miners are bootstrap identities, clearly labelled; they are not
external users.

The process must stay awake. Wrap the group in `caffeinate -s` (or a launchd
agent with KeepAlive) so the host does not sleep through a close or a
resolution.

## Pre-flight (12/16)

```sh
uv run pytest -q
uv run ruff check .
uv run taotell doctor --network test
uv run taotell question list --data data | head
```

- `data/questions` has exactly 20 files, all schema 2, wave 1 opens
  2026-12-17T00:00Z, wave 2 opens 2026-12-24T00:00Z.
- The three wallets exist and the validator hotkey is registered on 674.
- The proxy environment is set for the process (`https_proxy`/`all_proxy`);
  bittensor needs `python-socks` for a SOCKS proxy.
- Testnet balance is enough for weight fees (the current wallet has ~2 TAO).

## Start and stop

Start the validator first, then the miners. Each loop is append-only and
idempotent: a restart does not duplicate a score, a commit or a weight
transaction.

```sh
# terminal 1
caffeinate -s uv run taotell validator run --data data --network test \
  --netuid 674 --wallet-name taotell --hotkey validator \
  --port 8091 --dispute-seconds 7200 --poll 30

# terminals 2-4 (or a supervisor script)
uv run taotell miner run --data data --validator-url http://127.0.0.1:8091 \
  --wallet-name taotell --hotkey miner --seed 1 --poll 30
uv run taotell miner run --data data --validator-url http://127.0.0.1:8091 \
  --wallet-name miner2 --hotkey default --seed 2 --poll 30
uv run taotell miner run --data data --validator-url http://127.0.0.1:8091 \
  --wallet-name miner3 --hotkey default --seed 3 --poll 30
```

Logs belong under `data/runtime/logs/`; heartbeats and miner state are under
`data/runtime/`.

## Daily check (09:00 Asia/Shanghai)

```sh
cat data/runtime/validator.json            # ok, head, finalized, errors
cat data/runtime/weights.json              # last push, extrinsic, u16
cat data/runtime/miners/*.json             # per-miner committed/revealed
uv run taotell verify --all --data data    # must be ok=true
```

Also read the on-chain row (`Weights[674]`) and the timelocked commit state; a
pending commit is normal until its drand round, but the runtime must not
re-commit while it is pending.

## Settlement calendar

| Event | Wave 1 (UTC) | Wave 2 (UTC) |
|---|---|---|
| close | 2026-12-23T12:00Z | 2026-12-30T12:00Z |
| reveal ends | 2026-12-23T18:00Z | 2026-12-30T18:00Z |
| chain questions resolve | 2026-12-24T00:00Z | 2026-12-31T00:00Z |
| chain questions finalized (2h dispute) | 2026-12-24T02:00Z | 2026-12-31T02:00Z |
| price questions resolve | 2026-12-25T00:05Z | 2027-01-01T00:05Z |
| price questions finalized | 2026-12-25T02:05Z | 2027-01-01T02:05Z |

After each settlement: rebuild the site **without** `--now` so lifecycle status
follows the clock, run the static-API checks, and redeploy the static build.
The committed `web/` is a pinned snapshot, not a live view.

## Incidents

- Host slept or rebooted: restart the loops; state files resume. A missed
  commit window cannot be recovered; a missed reveal is a no-score.
- RPC rate limit: the runtime retries with backoff; do not run a second
  validator against the same store.
- Price candle still open or missing: the runtime waits and retries; a missing
  candle with a declared VOID condition becomes VOID, not a crash.
- Weight commit pending: leave it; a new commit would reset the reveal. The
  runtime skips while pending.
- NetUID deregistered or the subnet unreachable: stop and re-evaluate; do not
  register a replacement without recording the new NetUID in docs and evidence.

## Evidence to keep

- `data/records/<question>/` (signed commits, reveals, resolutions, scores)
- `data/snapshots/<chain>/` and `data/snapshots/<chain>/price/`
- `data/journal.jsonl` and `data/runtime/weights.json`
- `taotell verify --all --data data` output after each settlement
- `docs/evidence/g1.md` and `docs/evidence/g2.md` for the pre-wave chain runs
