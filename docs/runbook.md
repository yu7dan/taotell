# Live Wave Runbook

The live waves run on a single host. There is no VPS: the read-only site is a
static build, and the validator plus three bootstrap miners are local
processes. This runbook is for the operator during 12/17-01/09.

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
Price questions are the same: their value comes from the Gate.io candle, but
their anchor block is read from the question's declared `chain_id` (`mainnet`
-> `finney`), never from the delivery network. The three miners are bootstrap
identities, clearly labelled; they are not external users.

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
- **Mainnet RPC works from this host.** Price questions are registered and
  scored on testnet 674, but their settlement anchor is a `mainnet` block, so
  the validator needs mainnet access on 12/25 and 01/01. Probe the same read the
  runtime uses:

  ```sh
  uv run python - <<'PY'
  import asyncio
  from taotell.subnet.runtime import SubnetChainPort

  async def main():
      port = SubnetChainPort("finney")
      try:
          head = await port.head()
          print({k: head.get(k) for k in ("chain_id", "block_number", "block_hash", "timestamp")})
      finally:
          await port.close()

  asyncio.run(main())
  PY
  ```

  Expect `chain_id: 'finney'` (the endpoint name for the question's declared
  `mainnet`) and a current block number. A failure here is the failure the price
  settlement will report; fix access before the settlement window.
- **Gate.io works from this host.** The other 12/25 dependency is the venue
  candle. Probe the same call the runtime makes, against a known-closed candle:

  ```sh
  uv run python - <<'PY'
  from taotell.mechanism.gate import daily_close

  for pair in ("TAO_USDT", "BTC_USDT"):
      candle = daily_close(pair, "2026-12-04")
      print(pair, candle.close, "window_closed=", candle.window_closed)
  PY
  ```

  Expect a close and `window_closed=True` for both pairs. **Re-probe Gate.io and
  mainnet on 12/24 before 00:05Z** and again right after 00:05Z with the actual
  candle date (`2026-12-24`): the 12/16 probe proves the network path, not the
  12/24 candle. A venue outage at settlement is a real risk, and the two failure
  modes are different (see Incidents): a half candle waits, an empty candle
  becomes VOID.

## Start and stop

`scripts/wave-run.sh` owns the process group (one validator + three miners).
It is idempotent: a repeated `start` never stacks a second process, so a cron or
launchd watchdog can call it freely.

```sh
scripts/wave-run.sh start          # defaults: data, testnet 674, port 8091, 7200s dispute
scripts/wave-run.sh status
scripts/wave-run.sh stop
scripts/wave-run.sh start --data data/local/wave-dress --port 8093 --dispute-seconds 10  # rehearsal
```

PIDs are in `data/runtime/pids/`, logs in `data/runtime/logs/` (validator,
miner-1/2/3, supervisor). On macOS each loop runs under `caffeinate -s` so the
host does not sleep through a close; pass `--no-caffeinate` to disable.

`WAVE_MINERS="wallet:hotkey:seed …"` replaces the default three miners. `start`
writes the roster it used to `data/runtime/wave-miners` (the `runtime/miners/`
directory next to it belongs to the miner loops), and `stop`/`status` read it
when `WAVE_MINERS` is unset — and `stop` also reaps every component the pid
directory records — so running `stop` in a shell without the variable still
stops the whole wave instead of leaving the extra miners behind.

Manual equivalent (one process each), if the supervisor is not used:

```sh
caffeinate -s uv run taotell validator run --data data --network test \
  --netuid 674 --wallet-name taotell --hotkey validator \
  --port 8091 --dispute-seconds 7200 --poll 30
uv run taotell miner run --data data --validator-url http://127.0.0.1:8091 \
  --wallet-name taotell --hotkey miner --seed 1 --poll 30
uv run taotell miner run --data data --validator-url http://127.0.0.1:8091 \
  --wallet-name miner2 --hotkey default --seed 2 --poll 30
uv run taotell miner run --data data --validator-url http://127.0.0.1:8091 \
  --wallet-name miner3 --hotkey default --seed 3 --poll 30
```

### Keeping it alive (macOS)

`deploy/launchd/com.taotell.wave.plist.template` runs `wave-run.sh start` at
load and every 300s; because `start` is idempotent, the interval is a watchdog,
not a duplicate launcher.

```sh
ROOT=$(pwd)
sed "s|__ROOT__|$ROOT|g" deploy/launchd/com.taotell.wave.plist.template \
  > ~/Library/LaunchAgents/com.taotell.wave.plist
launchctl load -w ~/Library/LaunchAgents/com.taotell.wave.plist
launchctl print gui/$(id -u)/com.taotell.wave | head
```

Unload the agent (or run `wave-run.sh stop`) before a manual restart. If the
host reboots, `RunAtLoad` restarts the group; state files resume (a missed
commit or reveal window cannot be recovered).

## Health check

```sh
scripts/wave-status.sh                 # human summary; exit 1 when unhealthy
scripts/wave-status.sh --json          # same data, machine readable
scripts/wave-status.sh --chain         # also reads Weights[674] + pending commits
scripts/wave-status.sh --chain --network test   # network for the chain read (default test)
```

It reports the heartbeat age (`last_poll_at`), per-question lifecycle counts
(scheduled/open/locked/resolving/finalized/scored/void/price_waiting), runtime
and evidence-join errors, the last weight push (`data/runtime/weights.json`:
extrinsic, block, reveal round) and each miner's last commit/reveal. A stale
heartbeat (older than `--max-age`, default 180s) or a non-empty `errors` list
exits non-zero, so cron/launchd can alert on it.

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

## Wave checkpoints (CST = UTC+8)

| When (CST) | When (UTC) | Do |
|---|---|---|
| 12/16 20:00 | 12/16 12:00 | Pre-flight (above): tests, ruff, doctor, 20 questions, wallets, proxy, balance |
| **12/17 08:00** | 12/17 00:00 | Wave 1 opens. `scripts/wave-run.sh start`; confirm `scripts/wave-status.sh` shows 10 `open` (wave 1) and 10 `scheduled` (wave 2) |
| 12/23 20:00 | 12/23 12:00 | Wave 1 close. `wave-status.sh` must show 10 `locked`; watch commits stop, then 10 `resolving` |
| 12/23 23:00 | 12/23 15:00 | Reveals land; `wave-status.sh` shows reveal counts per miner, no errors |
| **12/24 08:00** | 12/24 00:00 | Wave 2 opens. `wave-status.sh` shows the second 10 `open`; miners commit only after `opens_at` |
| 12/24 10:00 | 12/24 02:00 | Wave 1 chain questions finalized (2h dispute). Expect 10 `finalized`/`scored`; run `uv run taotell verify --all --data data`; check `data/runtime/weights.json` and `wave-status.sh --chain` |
| 12/25 10:05 | 12/25 02:05 | Wave 1 price questions finalized (candle 12/24 close + 2h). Price settlements go through `price_waiting` -> finalized; verify again |
| 12/30 20:00 | 12/30 12:00 | Wave 2 close; 12/31 02:00Z chain finalize; 12/31 10:00 CST verify |
| 01/01 10:05 | 01/01 02:05 | Wave 2 price questions finalized (candle 12/31 close + 2h); final verify and site rebuild |
| 01/12 23:59 | 01/12 15:59 | HackQuest submission deadline (CST); freeze code, no functional edits after this |

Per-checkpoint commands:

```sh
scripts/wave-status.sh --max-age 180          # exit non-zero = act
scripts/wave-status.sh --chain                # weights row / pending commit
uv run taotell verify --all --data data       # n_questions=20, ok=true after each settlement
uv run taotell score --data data --question <id>   # only if a question is missing scores
uv run taotell resolve --data data --question <id> --snapshot <path>  # only for a manual redo
```

Never run a second validator against `data/`: two writers would race the journal
(the store serialises appends, but two loops would both try to resolve and push
weights).

## Incidents

- Host slept or rebooted: restart the loops; state files resume. A missed
  commit window cannot be recovered; a missed reveal is a no-score.
- RPC rate limit: the runtime retries with backoff; do not run a second
  validator against the same store.
- **Gate.io half candle** (`window_closed=false` at settlement): the runtime
  marks the question `price_waiting: candle_not_closed` and re-checks on every
  poll. Finalization slips past the 02:05Z calendar entry until Gate.io marks the
  12/24 candle closed. A half candle is not a VOID: do not restart the loops,
  edit the store or clear the question; wait for the venue and watch
  `price_waiting` clear.
- **Gate.io empty candle** (`daily_close` raises "has no daily candle"): this is
  terminal, not a retry. When the question declares the
  `exchange_candle_missing` void condition the runtime proposes a VOID
  resolution on the first tick after 00:05Z and it finalizes after the 2h dispute
  window at ~02:05Z; no scores or weights are written for that question. The
  regime is `void`/exclude, so the correct action is to record the VOID reason
  and move on — restarting cannot recover a candle the venue never published,
  and a later correction is a `supersedes` resolution, not a retry.
- **Gate.io unreachable** (HTTP/network error, timeout): a generic runtime error
  that is retried on the next tick; it is not converted to VOID. Check the proxy
  and the pre-flight probe.
- Price candle still open or missing: the runtime waits and retries; a missing
  candle with a declared VOID condition becomes VOID, not a crash.
- `price anchor unavailable on mainnet`: the declared-chain RPC could not give
  an anchor block (unreachable, rate limited, or the endpoint answered with a
  different chain id). Settlement for that price question stops and the error
  appears in `wave-status`/the runtime report; there is deliberately no fallback
  to the delivery chain and no relabelled record. Fix mainnet access and the
  next tick retries.
- Stale pid file or PID reuse: `wave-run.sh stop` verifies the recorded pid's
  start time and command line before signalling; on a mismatch it refuses to
  kill, removes the stale file and exits 1. Run `start` again.
- Two supervisors at once: `start`/`stop` take an atomic mkdir lock
  (`data/runtime/.wave.lock`, holding `pid|lstart`); the second one exits 1
  instead of double-running. A live holder always wins, however old the lock is
  (a stop can hold it for ~40s); a lock is reclaimed only when the holder pid is
  gone — or the pid was reused, detected via `lstart` — and the lock is older
  than the 30s grace.
- Components run in their own process group (a small `setsid` wrapper, since
  macOS has no `setsid(1)`); `stop` signals the group, waits once for all four
  groups (30s), then sends KILL to survivors and waits once more (10s). A stub
  with a background child (`sleep & wait`) leaves nothing behind.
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
