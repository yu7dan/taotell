# Live Runbook

> [!NOTE]
> **Live product (2026-12-19 onwards):** Jump to [Oracle season (2026-12-19 onwards)](#oracle-season-2026-12-19-onwards) at the bottom of this file. The wave sections below document the retired first mechanism, which continues settling its two open legacy waves without setting weights.

The live waves run on a single host. There is no VPS: the read-only site is a
static build, and the validator plus the live miner roster are local processes.
This runbook is for the operator during 12/16-01/09.

## Live root (macOS TCC — read this first)

macOS TCC denies launchd / background processes read, write and atomic rename
under `~/Desktop`, `~/Documents` and `~/Downloads` (`PermissionError: [Errno 1]
Operation not permitted`). The repo checkout lives on Desktop, so the live wave
must run from a **non-TCC live-root** such as
`~/Library/Application Support/TaoTell/live`, holding its own copy of
`scripts/`, `.venv/` and `data/`. Retrying writes or running from a foreground
shell does not survive the next lock/logout/tccd restart; the old screen
`wave-keepalive` died this way on 12/15 04:00 CST.

```sh
# On the merged main checkout, from an interactive (TCC-authorized) shell:
scripts/migrate-live.sh plan
scripts/migrate-live.sh migrate --install   # copies code+data, uv sync, writes plist + wave.env
scripts/migrate-live.sh verify              # launchd probe: read/replace/import in live root
scripts/migrate-live.sh rollback            # stop/unload, restore old plist, keep data
```

`migrate` copies (never moves or deletes) the source `data/`: records, journal,
events, evidence, snapshots, questions, baselines and runtime state (stale pids
and locks are excluded). It stops the old source wave and quits the legacy
`screen` session `wave-keepalive`. It writes the live-root pointer
`~/.config/taotell/live-root`, so site builds pick up the live data
automatically. Details and rollback copy commands are printed by the script.

## What runs

- one validator loop: `taotell validator run --data "$LIVE_ROOT/data" --network test
  --netuid 674 --wallet-name taotell --hotkey validator --port 8091
  --dispute-seconds 7200 --poll 30`
- the miner loops in `<data>/runtime/wave-miners`, each posting to the validator:
  `taotell miner run --data "$LIVE_ROOT/data" --validator-url http://127.0.0.1:8091
  --wallet-name <wallet> --hotkey <hotkey> --seed <n> --poll 30`
- the live roster on this host has six identities (the three bootstrap keys
  `taotell/miner` seed 1, `miner2/default` seed 2, `miner3/default` seed 3 plus
  `fresh1/default` seed 4, `fresh2/default` seed 5, `fresh3/default` seed 6);
  without a persisted roster `wave-run.sh` defaults to the three bootstrap keys.

The validator reads chain questions on the chain named in the question
(`mainnet` -> `finney`, `test` -> `test`) and pushes weights on testnet 674.
Price questions are the same: their value comes from the Gate.io candle, but
their anchor block is read from the question's declared `chain_id` (`mainnet`
-> `finney`), never from the delivery network. The bootstrap miners are
bootstrap identities, clearly labelled; they are not external users.

Both loops hot-reload `<data>/questions/*.json` on every tick, so a daily
question published while they run is committed without a restart. A missed
commit/reveal window is not recovered: a late validator tick still proposes,
waits its dispute window and finalizes with zero forecasts/scores, honestly
(no synthetic forecast/score is written).

The process must stay awake. `wave-run.sh` runs the group under `caffeinate -s`
so the host does not sleep through a close or a resolution.

## Pre-flight (must finish before the next daily open at 00:05Z)

The 12/16 daily round opens **2026-12-16T00:05Z** (08:05 CST) and closes
12:00Z (20:00 CST), so the 20:00 CST checkpoint is at its close — too late to
catch 12/16. Run the pre-flight and load the launchd agent **before 00:05Z**
(e.g. 12/15 17:00Z / 12/16 01:00 CST) so the 12/16 daily and 12/17 Wave 1 are
both live. The 12/16 20:00 CST slot is the final Wave-1 check, not the first
start.

```sh
LIVE_ROOT="$(cat ~/.config/taotell/live-root)"
DATA="$LIVE_ROOT/data"
uv run pytest -q
uv run ruff check .
uv run taotell doctor --network test --data "$DATA"
uv run taotell question list --data "$DATA" | head
```

- `data/questions` has 30 tracked files, all schema 2: 10 daily questions
  (two per round on 9/10/14/15/16 Dec; opens 00:05Z, closes 12:00Z) and 20
  tournament questions in two waves (Wave 1 opens 2026-12-17T00:00Z, Wave 2
  opens 2026-12-24T00:00Z). New daily files appear in the live data's
  `questions/` while the loops run; do not restart the loops to load them. If
  the question-authoring step writes to the repo copy instead, copy new
  read-only files into the live root before they open:
  `scripts/migrate-live.sh sync-registry` (existing live files and all live
  records/runtime state are preserved; `migrate --force` also syncs them).
- The wallets exist and the validator hotkey is registered on 674.
- The **launchd** proxy environment is set in `~/.config/taotell/wave.env`
  (`https_proxy`/`http_proxy`/`all_proxy`); `scripts/wave-launchd.sh` sources it
  before `wave-run.sh`, because launchd starts with a minimal environment.
  bittensor needs `python-socks` for a SOCKS proxy. Re-run the probes below from
  the live venv with that env sourced (or via `launchctl`) when validating.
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

Run the live wave from the **live root**, never from the Desktop checkout. All
scripts below resolve `<data>` from `--data` or `TAOTELL_DATA_DIR`:

```sh
LIVE_ROOT="$(cat ~/.config/taotell/live-root)"
export TAOTELL_DATA_DIR="$LIVE_ROOT/data"
bash "$LIVE_ROOT/scripts/wave-run.sh" start   # testnet 674, port 8091, 7200s dispute
bash "$LIVE_ROOT/scripts/wave-run.sh" status
bash "$LIVE_ROOT/scripts/wave-run.sh" stop
bash "$LIVE_ROOT/scripts/wave-run.sh" start --data "$LIVE_ROOT/data/local/wave-dress" --port 8093 --dispute-seconds 10  # rehearsal
```

`wave-run.sh` owns the process group (one validator + the roster's miners). It
is idempotent: a repeated `start` never stacks a second process, so the launchd
watchdog can call it freely. PIDs are in `<data>/runtime/pids/`, logs in
`<data>/runtime/logs/` (validator, miner-<seed>, supervisor). On macOS each
loop runs under `caffeinate -s` so the host does not sleep through a close;
pass `--no-caffeinate` to disable. Running `wave-run.sh` against a path under
`~/Desktop` prints a TCC warning: that start may work interactively but the
launchd watchdog will fail with EPERM after a lock/logout (as on 12/15).

`WAVE_MINERS="wallet:hotkey:seed …"` replaces the default three miners. `start`
writes the roster it used to `<data>/runtime/wave-miners` (the `runtime/miners/`
directory next to it belongs to the miner loops), and `stop`/`status` read it
when `WAVE_MINERS` is unset — and `stop` also reaps every component the pid
directory records — so running `stop` in a shell without the variable still
stops the whole wave instead of leaving the extra miners behind. The live host
currently persists six identities (the three bootstrap plus fresh1-3).

### Keeping it alive (macOS launchd)

`deploy/launchd/com.taotell.wave.plist.template` runs
`<live-root>/scripts/wave-launchd.sh start` at load and every 300s. Because
`start` is idempotent, the interval is a watchdog, not a duplicate launcher.
`wave-launchd.sh` sources `~/.config/taotell/wave.env` first (proxy variables
and `TAOTELL_DATA_DIR`); launchd's own environment is minimal, which is why the
old plist without a proxy failed chain calls.

```sh
# Preferred: prepare live root, plist, env file, backup old agent and load it.
scripts/migrate-live.sh migrate --install
scripts/migrate-live.sh verify
launchctl print gui/$(id -u)/com.taotell.wave | head
tail -n 20 /tmp/taotell-wave.err.log
```

Manual replacement is only safe when `__ROOT__` is the non-TCC live root (see
the template header). Unload the agent (or run `wave-run.sh stop`) before a
manual restart. If the host reboots or the session locks, `RunAtLoad` restarts
the group from the live root; state files resume (a missed commit or reveal
window cannot be recovered).

Cleanup of the old keepalive (why 12/14→12/15 died silently): a screen session
named `wave-keepalive` from 12/9 kept calling the Desktop checkout every 5
minutes after its `/tmp/wave-keepalive.sh` was deleted; after the 12/15 04:00
CST lock/tccd restart it logged `Operation not permitted` forever. `migrate`
quits it; to check manually:

```sh
screen -ls | grep wave-keepalive
screen -S wave-keepalive -X quit
pgrep -fl wave-keepalive || true
```

## Health check

```sh
LIVE_ROOT="$(cat ~/.config/taotell/live-root)"
export TAOTELL_DATA_DIR="$LIVE_ROOT/data"
scripts/wave-status.sh                 # human summary; exit 1 when unhealthy
scripts/wave-status.sh --json          # same data, machine readable
scripts/wave-status.sh --chain         # also reads Weights[674] + pending commits
scripts/wave-status.sh --chain --network test   # network for the chain read (default test)
```

It reports the heartbeat age (`last_poll_at`), per-question lifecycle counts
(scheduled/open/locked/resolving/finalized/scored/void/price_waiting), runtime
and evidence-join errors, the last weight push (`<data>/runtime/weights.json`:
extrinsic, block, reveal round) and each miner's last commit/reveal. A stale
heartbeat (older than `--max-age`, default 180s) or a non-empty `errors` list
exits non-zero, so cron/launchd can alert on it.

## Daily check (09:00 Asia/Shanghai)

```sh
LIVE_ROOT="$(cat ~/.config/taotell/live-root)"
DATA="$LIVE_ROOT/data"
cat "$DATA/runtime/validator.json"            # ok, head, finalized, errors
cat "$DATA/runtime/weights.json"              # last push, extrinsic, u16
cat "$DATA/runtime/miners"/*.json             # per-miner committed/revealed
uv run taotell verify --all --data "$DATA"    # must be ok=true
uv run taotell doctor --network test --data "$DATA"
```

Also read the on-chain row (`Weights[674]`) and the timelocked commit state; a
pending commit is normal until its drand round, but the runtime must not
re-commit while it is pending.

### Daily site rebuild / deploy must read the live data

After migration the repo `data/` is an old copy; the live store is under
`$LIVE_ROOT/data`. `scripts/migrate-live.sh` writes
`~/.config/taotell/live-root` and `~/.config/taotell/wave.env` (with
`TAOTELL_DATA_DIR`), and all three export paths follow it:

- `scripts/deploy-vercel.sh` sources `~/.config/taotell/wave.env` and falls back
  to the live-root pointer, prints `building ... with data <path>`, and exports
  `TAOTELL_DATA_DIR` to `npm run build`.
- `site/scripts/export-data.mjs` defaults to `TAOTELL_DATA_DIR`, then the
  live-root pointer / `~/Library/Application Support/TaoTell/live/data`, then
  repo `data/`.
- `scripts/build_site.py` and `taotell build-site` do the same pointer fallback.

```sh
LIVE_ROOT="$(cat ~/.config/taotell/live-root)"
TAOTELL_DATA_DIR="$LIVE_ROOT/data" scripts/deploy-vercel.sh
# or, if the deploy job cannot source the env file:
TAOTELL_DATA_DIR="$LIVE_ROOT/data" npm --prefix site run build
TAOTELL_DATA_DIR="$LIVE_ROOT/data" npm --prefix site test
```

Before deploying, check `build/api/health.json` shows the live `${DATA}` counts
(`settled`, `scored_questions`, `records`) and an `updated_at` from the current
build — never the stale repo copy. If the 08:20 rebuild runs as a launchd/cron
job, it must launch from the live root (or source `wave.env`) for the same TCC
reason; an interactive/TCC-authorized shell in the repo works.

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
Use the live data dir (`TAOTELL_DATA_DIR="$LIVE_ROOT/data"` or the pointer — see
"Daily site rebuild / deploy"). The committed `web/` is a pinned snapshot, not
a live view.

## Wave checkpoints (CST = UTC+8)

| When (CST) | When (UTC) | Do |
|---|---|---|
| 12/16 01:00 | 12/15 17:00 | **Migrate + pre-flight before the 12/16 daily open**: `migrate-live.sh migrate --install`, `verify`, tests, ruff, doctor on live data, 30 questions, wallets, proxy probes. Do not wait until 20:00 CST. |
| **12/16 08:05** | 12/16 00:05 | 12/16 daily opens (closes 12:00Z). Confirm `wave-status.sh` shows both 12/16 questions `open` and miners commit without a restart. |
| 12/16 20:00 | 12/16 12:00 | 12/16 daily closes; final Wave-1 pre-flight check (balance, proxy, 30 questions). |
| **12/17 08:00** | 12/17 00:00 | Wave 1 opens. Confirm `wave-status.sh` shows 10 `open` (wave 1) and 10 `scheduled` (wave 2); 6 miners commit all 10. |
| 12/23 20:00 | 12/23 12:00 | Wave 1 close. `wave-status.sh` must show 10 `locked`; watch commits stop, then 10 `resolving` |
| 12/23 23:00 | 12/23 15:00 | Reveals land; `wave-status.sh` shows reveal counts per miner, no errors |
| **12/24 08:00** | 12/24 00:00 | Wave 2 opens. `wave-status.sh` shows the second 10 `open`; miners commit only after `opens_at` |
| 12/24 10:00 | 12/24 02:00 | Wave 1 chain questions finalized (2h dispute): **8 chain questions × 6 miners = 48 scores** (the 2 price questions resolve on 12/25). Run `uv run taotell verify --all --data "$DATA"`; check `$DATA/runtime/weights.json` and `wave-status.sh --chain` |
| 12/25 10:05 | 12/25 02:05 | Wave 1 price questions finalized (candle 12/24 close + 2h): +12 scores = 60 total for Wave 1. Price settlements go through `price_waiting` -> finalized; verify and rebuild/deploy with live data |
| 12/30 20:00 | 12/30 12:00 | Wave 2 close; 12/31 02:00Z chain finalize (8 × 6 = 48 scores); 12/31 10:00 CST verify |
| 01/01 10:05 | 01/01 02:05 | Wave 2 price questions finalized (candle 12/31 close + 2h; +12 scores); final verify and site rebuild with live data |
| 01/19 23:59 | 01/19 15:59 | HackQuest submission deadline (UTC+8); freeze code, no functional edits after this |

Per-checkpoint commands:

```sh
LIVE_ROOT="$(cat ~/.config/taotell/live-root)"
DATA="$LIVE_ROOT/data"
TAOTELL_DATA_DIR="$DATA" scripts/wave-status.sh --max-age 180   # exit non-zero = act
TAOTELL_DATA_DIR="$DATA" scripts/wave-status.sh --chain        # weights row / pending commit
uv run taotell verify --all --data "$DATA"                     # n_questions=30; ok=true after each settlement
uv run taotell score --data "$DATA" --question <id>             # only if a question is missing scores
uv run taotell resolve --data "$DATA" --question <id> --snapshot <path>  # only for a manual redo
```

Never run a second validator against `$DATA`: two writers would race the journal
(the store serialises appends, but two loops would both try to resolve and push
weights). Also confirm the old Desktop runner is gone (`screen -ls`,
`pgrep -fl wave-keepalive`) before starting the live-root wave.

## Incidents

- **macOS TCC / `PermissionError: [Errno 1] Operation not permitted` on
  `validator.json.tmp -> validator.json` or `miners/<hotkey>.json`**: the runner
  is reading/writing under `~/Desktop`/`~/Documents`/`~/Downloads` from
  launchd/screen/cron. A foreground start masks it until the next lock/logout or
  tccd restart (this stopped all 7 processes on 12/15 04:00 CST). Do not retry
  the write; migrate to the live root (`scripts/migrate-live.sh migrate
  --install`), verify with `scripts/migrate-live.sh verify`, and clean up the
  old `wave-keepalive` screen. Runtime writes now use unique temp files + fsync
  and report a TCC hint, and the loops stay alive and surface the error in the
  heartbeat/status instead of exiting silently.
- **Legacy screen `wave-keepalive`**: `/tmp/wave-keepalive.sh` was deleted but
  its daemon survived and looped `wave-run.sh` every 5 min; stop it with
  `screen -S wave-keepalive -X quit` before starting the live-root wave so two
  runners cannot write the same/old data.
- **Finalized with zero forecasts**: a daily round whose commit/reveal window
  passed while the validator was down is still proposed at the historical
  anchor and finalized after the dispute window; it has 0 commits/0 scores and
  the evidence join records `n_scores: 0` truthfully. `verify` accepts zero
  revealed submissions with no score records, still fails revealed-but-unscored
  or missing-evidence cases, and scores.json counts it in `settled_questions`
  but not in `scored_questions`/`per_question`/`cumulative`.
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

- `$LIVE_ROOT/data/records/<question>/` (signed commits, reveals, resolutions, scores)
- `$LIVE_ROOT/data/snapshots/<chain>/` and `$LIVE_ROOT/data/snapshots/<chain>/price/`
- `$LIVE_ROOT/data/journal.jsonl`, `$LIVE_ROOT/data/events.jsonl` and `$LIVE_ROOT/data/runtime/weights.json`
- `$LIVE_ROOT/data/evidence/<question>.json` (including truthful `n_scores: 0` joins)
- `uv run taotell verify --all --data "$LIVE_ROOT/data"` output after each settlement
- `docs/evidence/g1.md` and `docs/evidence/g2.md` for the pre-wave chain runs

## Oracle season (2026-12-19 onwards)

The chain-native oracle in `src/taotell/oracle/` is the live product; the wave
runtime above keeps resolving its old questions and no longer sets weights
(`TAOTELL_SET_WEIGHTS=off` in `~/.config/taotell/wave.env`).

- **Data and fleet.** `TT_DATA="$HOME/Library/Application Support/TaoTell/oracle-s1"`
  holds the bundle (`oracle/`), logs (`logs/`), pid files (`run/`) and
  `fleet.tsv`. Season genesis is 2026-12-19T20:00Z; rounds open every 6 hours,
  close one hour later, and resolve 6 h and 24 h after close. An epoch is
  written at every resolve time (03, 09, 15, 21 UTC).
- **Process owner.** launchd `com.taotell.oracle` runs
  `scripts/oracle-run.sh supervise`, which starts whatever is missing every
  ten seconds, restarts a validator whose heartbeat is stale, and logs
  `taotell oracle health` failures once a minute. Before a manual
  `scripts/oracle-run.sh stop|start`, unload the agent
  (`launchctl bootout gui/$(id -u)/com.taotell.oracle`), or the supervisor
  will treat the stopped workers as dead and restart them.
- **Checks.** `taotell oracle health --data "$TT_DATA"` (exit 1 names what is
  missing), `taotell oracle status --data "$TT_DATA"`, and
  `taotell oracle recompute --data "$TT_DATA"` for the offline byte check.
- **Second validator.** A clean checkout with its own data directory
  (`~/Library/Application Support/TaoTell/oracle-s2`, run with `--no-weights`)
  reads the chain again; `taotell oracle compare --data "$TT_DATA" --other
  <other>` names every differing file, and `scripts/portal-publish.sh` puts the
  result at `/data/live/crosscheck.json`. A validator on a second host is the
  next step when a VPS is available.
- **Miners on another machine.** `taotell oracle miner --data <dir>
  --bundle-url https://taotell-site.vercel.app/data/live/bundle.tar.gz
  --wallet-name <w> --hotkey <h> --mode plugin:<file.py>` syncs the published
  bundle and seals one sheet per round. The testnet fleet in `fleet.tsv`
  shares `$TT_DATA` instead.
- **Site data.** launchd `com.taotell.portal-refresh` runs
  `scripts/portal-publish.sh --data` at minutes 5, 25 and 45, exporting
  `$TT_DATA` (plus the replay and the second-validator crosscheck) to
  `https://taotell-site.vercel.app`.
- **Weights.** The oracle validator sets weights from the latest epoch
  (`validator/weights.json`); before any epoch scores it burns the whole vector
  to UID 0. On chain, check `SubtensorModule.Weights[674][0]` and
  `LastUpdate[674][0]` on testnet; `taotell oracle status` prints
  `validator/weights.json`. NetUID 674 has commit-reveal weights enabled
  (`SubtensorModule.CommitRevealWeightsEnabled[674] = true`), so a push lands
  as a `TimelockedWeightsCommitted` extrinsic and the storage changes only at
  its drand reveal round, about 15-20 minutes later: the first scored epoch was
  committed at block 8733580 (`8733580-0006`, reveal round 35114955 =
  2026-12-24 21:37:09 UTC) and `Weights[674][0]` then read
  `[(1, 65535), (2, 1272), (3, 20250), (4, 78)]` — the pallet max-upscales the
  largest weight to 65535, keeping the ratios. `weights.json` records the push
  at commit time; read the storage after the reveal round to confirm.
