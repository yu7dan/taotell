# P0 runtime/data fix (2026-12-16)

Branch: `yu7dan/taotell-p0-runtime-data` from `c70afb3` (not merged into `main`).

## Root cause

1. **Why all 7 runtime processes stopped (12/14T20:00Z / 12/15 04:00 CST).**
   macOS TCC blocks launchd / background processes from reading, writing or
   atomically replacing files under `~/Desktop`, `~/Documents` and
   `~/Downloads`. The live repo is on Desktop (`~/Desktop/预测子网`). When the
   user session locked / tccd restarted, the background runner lost the
   interactive shell's Desktop authorization:
   - `.tmp` creation still succeeded (new file), but `os.replace(tmp, existing)`
     failed with `PermissionError: [Errno 1] Operation not permitted` — exactly
     the last line of `validator.log` and `miner-*.log`;
   - a launchd probe run via `launchctl submit` reproduced the same EPERM for
     reading/replacing existing Desktop files and even importing from a Desktop
     cwd; files created there carry `com.apple.macl` / `com.apple.provenance`;
   - the old `screen -dmS wave-keepalive` daemon (from 12/9, script
     `/tmp/wave-keepalive.sh` already deleted) lost Desktop TCC too and has been
     logging `bash: scripts/wave-run.sh: Operation not permitted` every 5 min
     since 04:00 CST. No host reboot was needed for the failure (uptime 9 days).
   - A launchd process can read/write/replace freely under
     `~/Library/Application Support/...`, so the durable fix is a non-TCC
     **live-root**, not retrying `os.replace` or relying on a foreground start.

2. **Why 12/14 had 0 forecasts despite miners running.**
   `RuntimeValidator.tick()` called `reload_questions()`, but
   `RuntimeMiner.tick()` never did; miners only loaded `data/questions/*.json`
   in `__post_init__`. A daily question published after the miner started was
   invisible until a process restart. Separately, validator HTTP intake looked
   up `runtime.services[question_id]` without reloading, so even a restarted
   miner could get 404 until the validator's next tick.

3. **Why counts conflicted.**
   `views.track_record()["settled_questions"]` counted only settled questions
   that had at least one scored forecast (4), while `status.counts.settled` and
   `health.data.settled` counted all finalized resolutions (6, including two
   zero-forecast 12/14 daily rounds). `scores.json` reused the ambiguous name
   `settled_questions` for the 4 and `_cumulative` emitted 4 points for 6
   settled questions.

4. **Why 12/14 zero-score settlements polluted `verify` / `wave-status`.**
   The evidence join (`mechanism.records.record_question`) required a scores
   artifact, and `verify` required score records for every finalized question,
   even when zero miners had revealed (truthful zero-score settlement). The
   resulting `evidence_errors` made health stale/red.

## Changes

- **TCC / live-root**
  - `scripts/migrate-live.sh`: `plan`, `migrate [--force] [--install]`,
    `sync-registry`, `verify`, `rollback`.
    - copies runtime code (`src/`, `scripts/`, `deploy/`, `pyproject.toml`,
      `uv.lock`, `LICENSE`, `NOTICE`, `README.md`) into a live-root outside
      TCC (default `~/Library/Application Support/TaoTell/live`), builds a fresh
      `.venv` with `uv sync`;
    - copies `data/` with `rsync -a` and verifies byte/count equality for
      `records`, `journal.jsonl`, `events.jsonl`, `evidence`, `snapshots`,
      `questions`, `baselines`, `runtime/miners`, `runtime/wave-miners`,
      `runtime/validator.json`, `runtime/weights.json`; excludes/skips stale
      `pids`, `.wave.lock`, `*.tmp`; never modifies the source `data/`;
    - `--force` stops a running live-root wave (refuses if stop fails), pauses
      the launchd agent during refresh, preserves live records/journal/runtime
      state, and syncs new read-only `questions`/`baselines` with
      `--ignore-existing`; reloads the agent afterwards;
    - `sync-registry` copies newly published questions/baselines without
      touching live records/runtime (for daily question authoring);
    - renders the plist from the template to the live-root path, updates
      `TAOTELL_DATA_DIR` in `~/.config/taotell/wave.env` (other proxy vars
      preserved; existing env file gets its `TAOTELL_DATA_DIR` replaced),
      writes `~/.config/taotell/live-root` pointer, backs up an existing
      LaunchAgent, restores it if bootstrap fails, and `rollback` stops/unloads,
      restores the backup plist, removes the pointer, and keeps live data;
    - stops the legacy source wave / `wave-keepalive` screen (unless
      `--skip-legacy-stop`), and `verify` runs a real `launchctl submit` probe
      (read / create / `os.replace` / live venv import) plus `plutil -lint`.
  - `scripts/wave-launchd.sh`: new launchd entry point; sources optional
    `~/.config/taotell/wave.env` (proxy + data dir) then execs `wave-run.sh`.
  - `scripts/wave-run.sh`: default data honors `TAOTELL_DATA_DIR`; warns on
    TCC-protected paths (resolves relative/symlinked paths); starts `caffeinate`
    through `session_exec.py`/`setsid` so it survives the one-shot launchd job
    exit (verified under launchd: PPID 1, own PGID; `stop` kills it).
  - `scripts/deploy-vercel.sh`: sources `wave.env` / follows the live-root
    pointer, prints the data dir used, runs `npm test` (check-build + unit tests)
    after the fresh `npm run build` and before upload.
  - `site/scripts/export-data.mjs`, `scripts/build_site.py`,
    `src/taotell/api/paths.py` + `taotell build-site`: unified default data
    resolver `TAOTELL_DATA_DIR` → live-root pointer / Application Support live
    data → repo `data/`.
  - `scripts/wave-status.sh`: default data honors `TAOTELL_DATA_DIR`.
  - `deploy/launchd/com.taotell.wave.plist.template`: runs
    `wave-launchd.sh`, documents non-TCC requirement, sets `TAOTELL_DATA_DIR`
    and `TAOTELL_WAVE_ENV`.
  - `docs/runbook.md`, `deploy/vercel.md`, `site/README.md`, `README.md`: updated
    live-root migration/rollback/deploy commands, 30-question/6-miner roster,
    48 (8 chain × 6) + 12 (2 price × 6) = 60 Wave-1 score expectation, proxy env,
    preflight timing before 12/16 00:05Z, counts semantics, legacy screen cleanup.

- **Hot reload / commit-reveal**
  - `RuntimeMiner.tick()` reloads `data/questions/*.json` every tick.
    `RuntimeValidator` HTTP `/commit`, `/reveal`, `/records` reload on an
    unknown question id. New questions are committed/revealed without restart;
    repeated ticks do not duplicate records; question files are never written.
  - Miner persists `nonce`/`submission_id` BEFORE the commit HTTP call, and
    persists `commit_id`/`reveal_id` immediately after each successful call.
    Duplicate retries reuse the same `submission_id` (validator returns the
    existing record), so a crash cannot double-commit or lose the nonce.
  - `scripts/wave-dress.sh` derives expected scores as `10 × roster size`
    (30 for default 3, 60 for the live 6-miner roster).

- **Write durability / loop survival**
  - `subnet/runtime.py::_write_json` uses a unique `mkstemp` temp file, fsyncs
    the file (and best-effort directory), cleans the temp on failure, and wraps
    `PermissionError` in `RuntimeStorageError` naming the TCC remedy.
  - Validator/miner `run_forever` never exits on a tick/storage exception; a
    heartbeat write failure is reported in `errors`; a pre-commit state write
    failure aborts that commit before any HTTP call; weights write failures are
    reported per tick.
  - `subnet/store.py`: unique temp + fsync; `RecordStore.append` heals a record
    file written without its journal line instead of returning early and
    leaving a permanent orphan; append remains idempotent.

- **Catch-up settlement / evidence**
  - `mechanism/records.py::record_question` builds an honest empty score view
    (`n_scores: 0`, `scores: []`) for a finalized zero-revealed or VOID question
    without creating any score file or Score record; revealed-but-unscored still
    raises `has no scores; run score first`.
  - `mechanism/verify.py`: finalized with 0 revealed submissions (or VOID) has
    `scores_present` ok with detail `0 revealed`; revealed-but-unscored,
    missing resolution, missing evidence, missing snapshot still fail.
  - Existing runtime already proposes past-due questions at their historical
    anchor and finalizes after the dispute window; new tests cover a validator
    that was down past both resolve and window: propose → wait dispute window →
    finalize with 0 forecasts/scores, then evidence join + verify passes.

- **Counts contract (`settled` vs `scored_questions` vs `scores`)**
  - `views.board.counts`: `settled` = finalized resolutions (incl. zero-forecast
    / VOID); new `scored_questions` = settled questions with ≥1 scored forecast;
    `forecasts` unchanged.
  - `views.track_record`: `settled_questions` = len(dataset.settled()) (6);
    new `scored_questions` = len(per_question) (4); `per_question`,
    `cumulative`, `categories`, `leaderboard` remain scored-only.
  - `scores.json`: `settled_questions: 6`, `scored_questions: 4`, `scores: 24`,
    `per_question`/`cumulative` length 4. No fake zero-forecast score rows.
  - `status.json`: `counts.settled=6`, `counts.scored_questions=4`,
    `scoreboard.settled_questions=6`, `scoreboard.scored_questions=4`,
    `scoreboard.scores=24`.
  - `health.json`: `data.settled=6`, `data.scored_questions=4`.
  - `site/scripts/check-build.mjs`: asserts
    `scores.settled_questions == status.counts.settled == health.data.settled`,
    `scores.scored_questions == per_question.length == cumulative.length ==
    status.counts.scored_questions == health.data.scored_questions`,
    `/track-record` `data-settled`/`data-scored`/`data-scores`, and title/count
    agreement.
  - `site/lib/types.ts`, board stat detail, track-record copy/stats/empty state,
    question page + legacy `render.py` timeline/score empty state: zero-score
    settled question shows "Settled (no scored forecasts)"/"No scored
    forecasts", never "pending score"/"run taotell score".
  - `views.timeline`: finalized zero-score step is
    `Settled (no scored forecasts)` = done; pending only before finalization.

## Tests / verification

- `uv run pytest -q`: **555 passed, 2 skipped** (was 536 passed / 3 failed /
  2 skipped on main with live untracked store).
- `uv run ruff check .`: clean.
- Site with read-only live data
  (`TAOTELL_DATA_DIR=/Users/bingjie758/Desktop/预测子网/data`,
  source `data/` not modified):
  - `npm run build`: 30 questions, settled=6, records=84, sample settlement
    present; health `questions=30 records=84 settled=6 scored_questions=4
    miners=6`.
  - `npm --prefix site test` (check-build + 39 unit tests): pass.
  - `(cd site && npx tsc --noEmit)`: pass.
  - build/scores.json: `settled_questions=6, scored_questions=4, scores=24,
    per_question=4, cumulative=4`; status counts `settled=6,
    scored_questions=4, forecasts=24`.
- New/updated tests:
  - miner hot-load new question while running: commit + reveal without restart,
    no duplicate records, official question bytes unchanged; validator HTTP
    reload path.
  - validator catch-up after downtime: 2 missed daily questions propose then
    finalize with 0 commits/reveals/scores, evidence `n_scores=0`, `verify`
    passes; late miner tick fabricates nothing.
  - zero-forecast settlement counts as `settled=2` / `scored_questions=1` /
    scores=3 in status/scores/health/track_record; revealed-but-unscored still
    fails `record_question` and `verify`.
  - `_write_json` unique temp cleanup + TCC hint on EPERM; miner tick reports
    state-write failure without committing; validator tick survives heartbeat
    write failure; `RecordStore.append` heals missing journal line.
  - `migrate-live.sh`: refuses Desktop live-root; real temp-live-root migration
    preserves records/journal/events/evidence/snapshots/questions/baselines/
    wave-miners/runtime-miners/validator/weights bytes, excludes pids/locks/tmp,
    renders plist/env/pointer, backs up/restores old plist, `--force` stops live
    wave, preserves live records, syncs new questions/baselines and reloads
    launchd, `sync-registry`, rollback restores old plist and keeps live data;
    `TAOTELL_DATA_DIR` default for wave-status; default data resolver
    env→pointer→fallback + `taotell build-site` pointer.
  - caffeinate started via `session_exec` is its own process-group leader and is
    killed by `wave-run.sh stop`.
  - tests that used the live repo `data/` now copy tracked questions into a
    temp store (`test_status` 30-question assertion kept, `test_runtime_store`
    pre-resolution test isolated).
- Manual launchd probes:
  - `launchctl submit` job in `~/Library/Application Support/TaoTell-test-*`:
    read/create/`os.replace`/live venv import all OK; `migrate-live.sh verify`
    prints `verify OK`.
  - `launchctl submit` job running `wave-run.sh start`: after the bash job
    exits, caffeinate is alive with PPID 1 and its own PGID; `wave-run.sh stop`
    kills it and leaves no pid files.
  - No live runtime restarted, no main workspace `data/` file modified or
    deleted; generated `build/`/`site/out` in this worktree are gitignored.

## Merge / operator commands (after merging this branch into main)

Run from an interactive/TCC-authorized shell in the merged main checkout
(before **12/16 00:05Z = 08:05 CST** so the 12/16 daily round is caught):

```sh
cd "/Users/bingjie758/Desktop/预测子网"
git status --short                 # untracked live data stays untouched
scripts/migrate-live.sh plan
scripts/migrate-live.sh migrate --install
scripts/migrate-live.sh verify
# Ensure proxy vars are present (migrate captures the shell's proxy env if set;
# otherwise edit the file):
$EDITOR ~/.config/taotell/wave.env
# If you edited wave.env after install:
launchctl kickstart -k gui/$(id -u)/com.taotell.wave
LIVE_ROOT="$(cat ~/.config/taotell/live-root)"
TAOTELL_DATA_DIR="$LIVE_ROOT/data" scripts/wave-status.sh --max-age 180
TAOTELL_DATA_DIR="$LIVE_ROOT/data" scripts/wave-status.sh --json
screen -ls | grep wave-keepalive || echo "legacy keepalive gone"
```

What to expect after start (validator/miners 6):

- Heartbeat `$LIVE_ROOT/data/runtime/validator.json` fresh, `ok=true`,
  `questions.total=30`; all 6 `miners/<hotkey>.json` updating every 30s.
- 12/15 daily questions (`sn674-emission-295p2-20261215`,
  `sn674-validators-7-20261215`, resolves 15:00Z) were missed: first tick
  proposes at the historical anchor, after the 7200s dispute window they
  finalize with 0 forecasts/0 scores; the evidence join records `n_scores: 0`.
  12/14 zero-score settlements get their missing evidence join recreated on the
  first tick. `uv run taotell verify --all --data "$LIVE_ROOT/data"` should reach
  `ok=true`, `n_failed=0`; `wave-status.sh` should show no `evidence_errors`.
- 12/16 daily questions are already in the copied `questions/` (opens
  2026-12-16T00:05Z, closes 12:00Z, reveal ends 13:00Z, resolves 15:00Z):
  miners hot-load and commit at/after 00:05Z without any restart (6 miners ×
  2 questions = 12 commits), reveal after 12:00Z, resolve 15:00Z, finalize
  ~17:00Z. 12/17 00:00Z Wave 1 opens 10 questions; 6 miners commit all 10.
- If new daily questions/baselines are written to the repo `data/` after
  migration, sync them before their open without restarting the wave:
  `scripts/migrate-live.sh sync-registry` (miners/validator hot-reload on the
  next tick). Alternatively write new daily question files directly into
  `$LIVE_ROOT/data/questions/`.
- Site rebuild/deploy (daily 08:20 or after settlements):
  `scripts/deploy-vercel.sh` now sources `~/.config/taotell/wave.env` / follows
  the live-root pointer, builds from `$LIVE_ROOT/data`, runs `npm test`
  (check-build + unit tests) on the fresh build before uploading. Verify
  `build/api/health.json` shows the live `settled`/`scored_questions`/`records`
  and a current `updated_at`; 12/16 commits are in the live record count, and
  become public consensus after reveal 12:00Z.

Rollback (if anything goes wrong):

```sh
cd "/Users/bingjie758/Desktop/预测子网"
scripts/migrate-live.sh rollback
# stops/unloads live wave, restores the backed-up LaunchAgent, removes the
# ~/.config/taotell/live-root pointer, keeps $LIVE_ROOT/data for inspection.
# To copy post-migration live records back interactively:
#   rsync -a --exclude runtime/ "$LIVE_ROOT/data/" "data/"
```

## Remaining risks

- **Timing**: must migrate/start before 12/16 00:05Z (08:05 CST). Starting at
  the old 12/16 20:00 CST preflight is after the 12/16 daily close; that round
  would settle honestly with 0 forecasts. 12/15 rounds are already missed and
  will settle with 0 forecasts (no fake data).
- **Proxy env in launchd**: if the shell running `migrate` has no proxy vars,
  `~/.config/taotell/wave.env` gets a commented template; fill in
  `https_proxy`/`all_proxy` and kickstart before preflight. Probe chain/Gate.io
  from the live venv with the env sourced.
- **Daily 08:20 automation / launchd**: data resolution is fixed for any
  checkout via `TAOTELL_DATA_DIR`/live-root pointer, but if that job itself runs
  as a launchd/cron process reading the Desktop repo, TCC will deny reading
  the repo code/`node_modules`. Run it from an interactive/TCC-authorized shell
  (or point the job at a non-TCC checkout/live root); this task did not install
  or alter the live LaunchAgent or run the migration on the main workspace.
- **Question authoring into repo vs live root**: new daily question files must
  land in `$LIVE_ROOT/data/questions/` (or run `scripts/migrate-live.sh
  sync-registry` before open). Existing 12/16 questions are already copied.
- **Legacy screen keepalive**: still running until `migrate --install` quits it;
  verify `pgrep -fl wave-keepalive` is empty after migration to avoid a second
  runner.
- **Live data copy**: migration copies rather than moves; repo `data/` remains
  an old snapshot. Site builds resolve live data via pointer/env; if someone
  deletes the pointer or sets `TAOTELL_DATA_DIR` to repo `data/`, they will
  render stale data.
- **Empty-arg `taotell build-site` on live root**: the G1 sample settlement is
  still resolved from repo `docs/evidence/g1/data` by `scripts/build_site.py`
  (the path used by `npm run build`); direct `taotell build-site --data
  "$LIVE_ROOT/data"` without `--sample` finds no sample next to live data
  (`sample_settlement=false`). Use `--sample docs/evidence/g1/data` if needed.

## Addendum: omp final-review P1 fixes (second commit series)

- **P1-1 concurrent hot reload** (`src/taotell/subnet/runtime.py`):
  `RuntimeValidator.reload_questions` now serializes under `_questions_lock`,
  builds complete local `questions`/`services`/`question_errors` dicts and swaps
  them atomically; `snapshot()`, `services_snapshot()` and
  `questions_snapshot()` give tick, heartbeat, weights, `_propose` and the
  ThreadingHTTPServer stable snapshots that are never mutated in place. HTTP
  intake reloads an unknown id only when
  `data/questions/<id>.json` exists (path-traversal shaped ids rejected), so
  arbitrary unknown ids return 404 without rescanning. Test:
  `test_concurrent_question_reload_http_intake_tick_no_404_no_lost_questions`
  races a publisher thread, three HTTP commit threads and a tick thread over 12
  new questions: no 404/RuntimeError, all 12 questions present with exactly one
  commit each, and an unknown-id POST does not call reload until its file exists.
- **P1-2 finalized score recovery** (`src/taotell/subnet/validator.py`,
  `runtime.py`): `_write_scores` delegates to idempotent
  `ValidatorService.ensure_scores`; it skips `(miner, resolution)` rows already
  written, appends only missing score records, and re-syncs weights. When
  `_advance_question` sees an already-finalized resolution it calls
  `ensure_scores` before returning, so a finalized record whose scoring failed
  is healed on the next tick. Test:
  `test_finalized_score_write_failure_recovers_next_tick_without_duplicates`
  fails `_write_scores` once after finalization, verifies next tick writes
  exactly one score, `verify_all` is green, and a third tick does not duplicate.
- **P1-4 migration stop safety** (`scripts/migrate-live.sh`):
  `stop_legacy_runner` no longer swallows source `wave-run.sh stop` failure
  with `|| true`; it aborts before copying. Added `assert_no_live_wave_pids`:
  any recorded pid that is still alive blocks initial `migrate` and `--force`
  refresh (source and live-root respectively); legacy `wave-keepalive` screen or
  `/tmp/wave-keepalive.sh` still running also aborts. Tests:
  `test_migrate_live_refuses_running_source_or_live_wave` covers source stop
  failure, source pid left alive, --force live-root stop failure, --force live
  pid left alive, and successful migration/refresh when stopped cleanly.
- **P2 copy** (`site/app/(site)/track-record/page.tsx`,
  `src/taotell/api/render.py`): captions/empty states now say scored questions
  where they describe score rows/cumulative tables, keeping settled vs scored
  wording consistent.

## Addendum 2: omp delta review P1-2b + P2 (third commit series)

- **P1-2b narrow score recovery** (`src/taotell/subnet/validator.py`):
  `ValidatorService.ensure_scores(resolution, sync_weights=False)` now checks
  the already-written `(miner, resolution_id)` score rows against
  `revealed_submissions` first. A healthy finalized question (every revealed
  submission already has a score row) returns `[]` before loading the
  snapshot/metagraph and before calling `weights()` or `_sync_score_weights()`.
  Only when missing score rows are actually written (or a fresh finalize calls
  `_write_scores(..., sync_weights=True)`) does it recompute weights and sync
  `weight_bp`, so `_advance_question`'s per-tick recovery no longer does O(N²)
  weight recomputation or appends time-decay weight corrections every tick.
  Regression test extended:
  `test_finalized_score_write_failure_recovers_next_tick_without_duplicates`
  asserts the recovery tick syncs once, a direct `ensure_scores` on the healthy
  question calls no `weights()`, a further tick adds no score record and no
  `_sync_score_weights()` call.
- **P2 tick snapshots** (`src/taotell/subnet/runtime.py`):
  `_tick_body` passes its tick `questions`/`services` snapshot into
  `_advance_question` → `_propose` (question registry lookup) and into
  `_push_weights`, so weights use the same services snapshot whose
  `scoring_identity` was set at tick start instead of a fresh mid-tick snapshot.
  Direct unit-test calls to `_push_weights(now, head)` still default to a snapshot.
- Verification: `uv run ruff check .` clean; offline full suite
  `uv run pytest -q --ignore=tests/mechanism/test_live_gate.py`:
  **553 passed, 2 skipped**; full `uv run pytest -q` had only
  `tests/mechanism/test_live_gate.py` network failures (Gate.io SSL EOF on this
  host; rerun left 2-3 live-network failures, unrelated to these changes);
  `npm --prefix site test` (check-build + 39 tests) and `npx tsc --noEmit` pass.

## Addendum 3: host live-root test isolation

- `tests/product/test_cli.py` gets an autouse fixture that clears
  `TAOTELL_DATA_DIR` and stubs `taotell.api.paths.live_root_candidates` to an
  empty list, so delegated-command tests asserting the default `--data data`
  argument do not depend on this host's `~/.config/taotell/live-root`. The
  production resolver behavior remains covered by `test_export_json.py`
  (`test_default_data_dir_env_then_live_root_pointer_then_fallback` and
  `test_cli_build_site_default_follows_live_root_pointer`).
- Verified on a host with the live-root pointer present:
  `HTTPS_PROXY=http://127.0.0.1:7897 HTTP_PROXY=http://127.0.0.1:7897
  NO_PROXY=127.0.0.1,localhost uv run pytest -q` -> **558 passed, 2 skipped**;
  `npm --prefix site test` (check-build + 39 tests) and `npx tsc --noEmit` pass.
