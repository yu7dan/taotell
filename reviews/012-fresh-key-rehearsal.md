# 012 · Fresh-key dress rehearsal on testnet 674

Branch `fresh-rehearsal` from `main` (`805799c`), run on 2026-12-08 03:44–04:17Z from
`~/orca/workspaces/预测子网/taotell-product`. Nothing here touches `data/`: the whole
rehearsal lives in `data/local/fresh-dress/` (git-ignored). Chain: testnet
`wss://test.finney.opentensor.ai:443`, subnet **674**.

The goal was to meet the product the way a stranger does — brand-new wallets, funded on
testnet, registered, one question through open → commit → reveal → resolve → score →
weights — and to write down everything that did not work.

Severity used below: **P0** = the documented path cannot complete; **P1** = a documented
command succeeds but produces a broken or wrong artifact; **P2** = friction, slow, or
misleading copy that does not block.

## 1. The three fresh identities

Created by `scripts/g1/07-bootstrap-miners.py` (one coldkey + one hotkey each, keys stay in
`~/.bittensor/wallets`, only SS58s recorded). Top-up = burn × 20 = **0.01 τ** per coldkey, as
asked; the burn at the time of registration was **0.0005 τ** (500 000 rao), not the 12/6
figure.

| wallet | coldkey SS58 | hotkey SS58 | uid before → after | burn paid | balance after |
|---|---|---|---|---|---|
| fresh1 | `5EkiJNNPj3kpaAdBpwyeJ7tnq38fPxgngbBKxkCLoVKUHeWd` | `5EnrAfpbocHBh89ZxaW4S6BX5w2oaojkBfr4uiv27auSXEcU` | none → **4** | 0.0005 τ | 0.008297065 τ |
| fresh2 | `5GTgVBZL9WNrwKj2XZsng8ScZ2nd664NUqtxTbacFyC3WY1q` | `5EhNkBsMj2XeH9Mf3FzoQDVXHKYisA19gF9EvUcfocqx3X97` | none → **5** | 0.0005 τ | 0.008175502 τ |
| fresh3 | `5EbrPL5uYDaJ42FpbD82iDPeGTCcN7YFpyzgN3ADeVpp8RFJ` | `5CyYmf73CpbRq4KgjLnPQcr3PXD2nrd7ANuUuqtxtXb96jvz` | none → **6** | 0.0005 τ | 0.008024384 τ |

Transfers and registrations, from `data/local/fresh-dress/register.json` (head block 8613269):

| wallet | fund transfer | register extrinsic | after transfer | after register |
|---|---|---|---|---|
| fresh1 | `8613271-0006` | `8613275-0007` | 0.010000000 τ | 0.008297065 τ |
| fresh2 | `8613278-0006` | `8613282-0007` | 0.010000000 τ | 0.008175502 τ |
| fresh3 | `8613285-0006` | `8613289-0007` | 0.010000000 τ | 0.008024384 τ |

Funder `taotell` (coldkey `5Gmz73uKijcMgdzpnGcxrFDUgNdnCdndKsCC5vzHne6FYbps`):

| | τ |
|---|---|
| before | 1.980298181 |
| after | 1.949992559 |
| spent | **0.030305622** (0.03 top-up + 0.000305622 of shielded transfer fees) |

Each fresh coldkey then spent its own 0.0005 burn plus ~0.0012 τ of shielded extrinsic fees
(`shield_carrier_fee_rao` 113 294 + `shield_inner_fee_rao` 1 089 641 per registration), which
is why 0.01 τ in leaves ~0.0082 τ behind. Budget left in the funder: **1.95 τ** for ~90 more
registrations at today's burn.

Registered subnet now has 7 UIDs: validator 0, bootstrap miners 1–3, fresh 4–6.

## 2. Miner roster made configurable

`scripts/wave-run.sh` hard-coded `MINERS=(taotell:miner:1 miner2:default:2
miner3:default:3)`. `WAVE_MINERS` (space-separated `wallet:hotkey:seed`) now replaces that
array, is noted in the script header, and `start`, `stop` and `status` all follow the same
roster (they used to name `miner-1/2/3` literally, so a custom roster could never be
stopped). Unset, the array is byte-for-byte the old one and the component names are still
`miner-<seed>`; a malformed entry is refused with exit 2. Exercised both ways with the
`--stub-command` hook before touching testnet.

## 3. The full cycle

```bash
WAVE_MINERS="fresh1:default:1 fresh2:default:2 fresh3:default:3" \
  scripts/wave-dress.sh --data data/local/fresh-dress --port 8095 --wait 1200 --reset
```

Ten schema-2 chain questions (thresholds 2…11, staggered anchors), one validator, three
fresh miners. Artifacts kept in `data/local/fresh-dress/`: `questions/`, `records/`,
`runtime/logs/{validator,miner-1,miner-2,miner-3}.log`, `runtime/validator.json`,
`verify.json`, `verify.err`, `status.txt`/`status.json`, and the harness stdout as
`wave-dress.out.txt`.

### Timeline (UTC, from the logs)

| time | event | source |
|---|---|---|
| 03:51:44 | questions open (`opens_at` of all ten) | `questions/*.json` |
| 03:51:54 | supervisor start, four components up | `runtime/logs/supervisor.log` |
| **03:51:59.973** | **first commit** (fresh1) | `records/…/commit` |
| 03:52:02.080 | last of the 30 commits (fresh3) | `records/…/commit` |
| 03:54:24 | close (`closes_at`) | `questions/*.json` |
| 03:54:25.285 | first reveal (fresh1) | `records/…/reveal` |
| 03:55:24 | reveal window ends; 30/30 revealed | `questions/*.json` |
| 03:56:32.425 | first resolutions proposed (2 of 10) at block 8613324 (03:56:24) | `records/…/resolution` |
| 03:57:23.858 | first 2 questions finalized, 6 scores written | `runtime/logs/validator.log` |
| 04:00:11.224 | remaining 8 finalized, 30 scores, **weight vector pushed** | `runtime/validator.json` |
| 04:01:03.239 | weight extrinsic `8613345-0006` recorded in block 8613343 | `runtime/weights.json` |
| 04:01:06 | `taotell verify --all` → 10/10, `ok: true`; harness stops the group | `verify.json`, `supervisor.log` |

Weight vector: UIDs 4/5/6, equal 2000 bp each (u16 13107), `reveal_round` 34633350 —
the equal-weight fallback, because every fresh miner has zero stake. Resolution at the
anchor read `SubnetworkN[674] = 7`, so thresholds 2–7 settled **YES** and 8–11 settled
**NO**, all ten from the same pinned value.

Harness result: `finalized 10, scored 30, open 0, total 10`, `errors []`,
`evidence_errors []`, `verify n_questions=10 ok=true`.

## 4. The documented path, walked as a stranger

**Quickstart.** `README.md` block verbatim in a clean shell (`env -i`, no inherited
`TAOTELL_*`):

```
uv sync                       → Resolved 42 packages; Checked 41
uv run taotell --version      → taotell 0.1.0
uv run taotell doctor --network test → ok: true, bittensor 11.3.8, python 3.12.16, data: 20 questions
uv run pytest -q              → 529 passed, 3 skipped in 111.52s
```

All four run as written. Output saved in `/tmp/quickstart.out` during the run.

**One question, commit and reveal by hand.** Started the documented validator line on a
second port against the finished store:

```
uv run taotell validator run --data data/local/fresh-dress --network test --netuid 674 \
  --wallet-name taotell --hotkey validator --port 8096 --dispute-seconds 10 --poll 5
```

and used the command the site's question page prints (`--wallet-name / --hotkey`, the form
the CLI documents) with `fresh1`, adding only `--data data/local/fresh-dress`:

```
uv run taotell miner commit --question fresh-dress-manual-20261208 \
  --wallet-name fresh1 --hotkey default --probability-bp 7200 \
  --reason "Seven UIDs are registered and the count only grows; 0.72." \
  --data data/local/fresh-dress
  → ok, submission_id 591f1385a0df86424cd19b24eb421609, nonce 9fa2c813…b9c2

uv run taotell miner reveal --question fresh-dress-manual-20261208 \
  --wallet-name fresh1 --hotkey default --submission-id 591f1385a0df86424cd19b24eb421609 \
  --probability-bp 7200 --reason "…" --nonce 9fa2c813…b9c2 --data data/local/fresh-dress
  → ok, reveal record sha256:06507a77…
```

Both run as printed. `uv run taotell miner status --hotkey 5Enr…SXEcU --data …` also works
(forecasts with commit/reveal timestamps and a calibration table).

**The second half of that walk failed.** The question created with the documented
`taotell question add` never resolved: the validator cannot load it (P1-1). I repeated the
exercise with a question file written the way the harness writes it (plain JSON, no
`sha256`); that one went open → commit (04:10:59) → close (04:12:13) → reveal (04:12:23) →
resolved (proposed 04:13:48, finalized 04:14:04.667) → scored (04:14:05.667), i.e. the
manual CLI records are accepted, resolved and scored exactly like the loop's.

**Verification.** Harness store as the harness left it:

```
uv run taotell verify --all --data data/local/fresh-dress
→ n_questions 10, n_failed 0, n_pending 0, ok: true        (verify.json)
```

Same command after the two manual questions (`verify-manual.json`, exit 1):

```
→ n_questions 12, n_failed 1, n_pending 0, ok: false
   failed: fresh-dress-manual-20261208
           resolution_present: "no resolution"; scores_present: "no scores"
```

The 11 resolvable questions pass every check (journal, question document, commit/reveal
signatures, unrevealed commits, resolution present, scores present, record domain, evidence
join); the single failure is the `question add` artifact from P1-1.

## 5. Does the site tell the truth about this store?

Built the export and the site against the rehearsal store (no deploy):

```bash
uv run taotell build-site --data data/local/fresh-dress --out build-fresh --format json
cd site && TAOTELL_DATA_DIR=../data/local/fresh-dress TAOTELL_BUILD_DIR=../build-fresh npm run build
```

Export: 12 questions, 11 settled, 148 records, 3 miners. `site/out` was rebuilt from `data/`
afterwards, and `build-fresh/` was copied to `data/local/fresh-dress/build-site/` before
deletion. Rendered text kept in `data/local/fresh-dress/build-site/pages.txt`.

One settled question, `dress-netuid674-uids-2-20261208` (rule `>= 2 UIDs`, threshold 2):

| store record | value | what the page shows |
|---|---|---|
| resolution `outcome` | 1 | "≥ 2 UIDs … counts as YES", outcome YES |
| resolution `observed` | 7 | text: "7"; rule and window frozen as written |
| anchor block / hash | 8613324 / `0x461f0c90…` | same block hash |
| fresh3 0.57 / 0.52 / 0.60 reveals | brier 0.1849 / 0.2304 / 0.1600 | 57.0 % 0.1849, 52.0 % 0.2304, 60.0 % 0.1600 |
| consensus mean of the three | 0.5633 (median 0.57, IQR 0.08) | same |
| settled at | 03:57:23.858Z | timeline "Scored 03:57Z" |

`/track-record` for the same store:

| store | page |
|---|---|
| 11 finalized questions | "Settled questions 11" ✔ |
| 31 revealed forecasts (11 × 3, minus none) | "Scored forecasts **62** one score per revealed forecast" ✘ (2× — see P1-2) |
| per-miner questions: 11 / 10 / 10 | leaderboard `n`: **22 / 20 / 20** ✘ (2×) |
| mean Brier per miner 0.2549 / 0.3081 / 0.3085 | 0.2549 / 0.3081 / 0.3085 ✔ (the duplicates are identical, so the means survive) |
| mean Brier for that question 0.1918 | 0.1918 ✔ |

So: every price, every outcome and every hash agrees with the store. The counts do not —
the page claims twice as many scored forecasts as there were forecasts, and shows each
miner twice on the question page, because a score record is written once with
`weight_bp = 0` and reissued once with the real weight after the weight vector is computed
(append-only, `supersedes`). On a product whose only asset is "the numbers are the
records", printing 62 for 31 is the most damaging thing in this report after P0-1.

## 6. Every bug and friction, ranked

### P0-1 — `wave-run.sh` cannot start (and cannot stop) a wave from a non-ASCII path; it leaks four processes instead

- Hit at 03:50:06Z with `WAVE_MINERS="fresh1:default:1 fresh2:default:2 fresh3:default:3"
  scripts/wave-dress.sh --data data/local/fresh-dress --port 8095 --wait 1200 --reset`.
- Symptom: ten questions written, then `validator failed to start`, `miner-1/2/3 failed to
  start`, `supervisor failed to start; stopping and aborting`, exit 1 — while all four
  processes were alive and polling. `wave-run.sh stop` could not reap them (start had
  deleted their pid files), so I had to `kill` pids 68280/68310/68329/68351 by hand.
- Cause: `pid_identity` requires the marker `--data <path>` to be a substring of
  `ps -ww -p <pid> -o command=`. When stdout is not a tty (a script, cron, launchd),
  macOS ps rewrites every byte outside printable ASCII as `M-x`/`M^X`, so
  `/…/预测子网/…` arrives as `M-iM-"M^DM-fM-5M^KM-eM--M^PM-gM-=M^Q` and never matches. This
  checkout lives under `预测子网`, and `wave-dress.sh` always passes the absolute path
  resolved by `guard_data_path`, so the documented rehearsal could never start here.
- Fixed on this branch in `scripts/wave-run.sh`: `marker_matches` keeps the exact compare
  for ASCII and falls back to collapsing each escaped byte (ps side) and each non-ASCII
  byte (marker side) to one placeholder; `start_component` now keeps the pid file and says
  so when the pid it launched is alive but unverified, so `stop` can still reach it.
  Re-tested: real start → status → stop of all four components on the same store exits 0
  and leaves zero processes.

### P1-1 — `taotell question add` writes a question the validator refuses to load

- `uv run taotell question add --file /tmp/fresh-dress-manual-q.json --data
  data/local/fresh-dress` → `ok: true`, and the file carries a `sha256` field.
- The validator then reports, every tick, forever:
  `QuestionSchemaError: question: unknown keys ['sha256']` for that question, and its
  `total` never includes it. Commit and reveal for it succeed (the mechanism CLI unseals),
  so signed records sit in the store with no resolution, and `taotell verify --all` fails
  permanently on `resolution_present` / `scores_present`.
- Cause: `Store.save_question` seals questions (`src/taotell/mechanism/store.py`), while
  `load_questions` in `src/taotell/subnet/runtime.py` passes the file straight to
  `check_question` without `unseal`. The 20 official questions in `data/questions/` carry no
  `sha256`, so the documented authoring command cannot have produced them.
- Not fixed here (a code change, not copy): fix is to unseal in `load_questions` the way
  `mechanism.store.read_artifact` and the API's `_question_document` already do.

### P1-2 — the site doubles every score

- `uv run taotell build-site … && npm run build` on the rehearsal store: `/track-record`
  says "Scored forecasts 62 one score per revealed forecast"; the store has 31 revealed
  forecasts. Leaderboard `n` is 22/20/20 instead of 11/10/10. The question page lists each
  miner twice and prints "Scores 6 scored" for a 3-miner question.
- Cause: `ValidatorService._write_scores` (`src/taotell/subnet/validator.py`) appends a
  score with `weight_bp = 0`, then `_sync_score_weights` reissues the same score with the
  real weight and a `supersedes` pointer; `views.track_record` and the question payload
  (`src/taotell/api/views.py`) then count every record. Fix: filter revisions that are named
  in another record's `supersedes` (or label them as revisions) in the API layer.

### P2-1 — a chain-resolution tick costs 50–170 s

- Heartbeat gaps 03:56:32 → 03:57:23 (8 proposals, 51 s) and 03:57:23 → 04:00:11 (8
  finalizations + 30 scores + weight push, 168 s). `SubnetChainPort.block_at_or_after`
  binary-searches up to `search_window_blocks = 30_000` with one `block_info` round-trip per
  step per question, then `capture` reads the snapshot — ~20 s per question on testnet.
  Fine for ten questions in a 1200 s budget; a twenty-question wave would spend minutes in
  one tick. Owning file: `src/taotell/subnet/runtime.py`.

### P2-2 — the harness assumes exactly three miners

- `scripts/wave-dress.sh` waits for `scored >= 30` (3 miners × 10 questions), so with any
  other `WAVE_MINERS` count the loop always runs to `--wait` and then stops. Owning file:
  `scripts/wave-dress.sh`.

### P2-3 — README's miner block only showed the dev-URI form (fixed)

- It printed `--keypair-uri <sr25519-uri>` and a `--nonce <nonce>` on the commit, while the
  docs describe `--keypair-uri` as a development URI and the CLI prints the nonce itself.
  A stranger with a wallet could not follow it. Rewritten on this branch to
  `--wallet-name <wallet-name> --hotkey <hotkey>` plus "prints submission_id and nonce: keep
  both", which is exactly what worked in §4.

### P2-4 — the question page prints `--hotkey miner` and no `--data`

- `site/app/(site)/questions/[id]/page.tsx` renders `miner_entry` from
  `src/taotell/api/views.py`: it printed the literal bootstrap hotkey name `miner` beside a
  `<wallet-name>` placeholder, so `fresh1`'s hotkey (`default`) fails as printed. Fixed on
  this branch (`--hotkey <hotkey>`). Still printed without `--data`, so following the page
  verbatim commits into `./data` — the official store, not the store the page was built
  from. That needs a design decision (does the page print the operator's store path?); I
  added `--data data/local/fresh-dress` by hand and recorded it.

### P2-5 — authoring a question is hand-written JSON with a strict id rule

- The first `question add` attempt was refused: `question.id: must look like
  <topic>-<slug>-<YYYYMMDD>; question.id: date suffix must equal the UTC date of
  resolves_at`. There is no template or example file, and the seal bug (P1-1) is invisible
  until the validator ignores the question. Owning file:
  `src/taotell/mechanism/questions_v2.py`.

### P2-6 — `doctor --network test` does not probe the network

- Output: `"probe": "not probed (doctor is offline-safe; use \`taotell doctor --probe\` in a
  later release)"`, but `--probe` is not a flag. The Quickstart cannot tell a stranger
  whether testnet is reachable before they spend a registration. Owning file:
  `src/taotell/cli.py`.

### P2-7 — a question that closed without a resolution is "Awaiting" forever

- The site built from this store shows `fresh-dress-manual-20261208` as `awaiting`, whose
  window closed at 04:06:58 with a commit and a reveal on record. Nothing ever moves it to
  "overdue/unresolved", so P1-1's damage stays invisible on the board. Owning files:
  `src/taotell/api/views.py`, `src/taotell/api/dataset.py` (`display_status`).

## 7. What a stranger can and cannot do today

A stranger can, today, clone the repository and go all the way: `uv sync`, `doctor`,
`pytest` (529 green), create two wallets, fund them from a funder, register on testnet 674
at a 0.0005 τ burn, write ten forecasts against a question, keep the commit/reveal windows,
watch a validator read the chain at the pinned anchor, settle, score against ground truth and
push a real weight vector on chain — all of it verifiable with `taotell verify --all` and all
of it cheap (0.03 τ funded three miners for the whole rehearsal). What they cannot do is
reach the public board with a `taotell miner commit`: that command writes a signed record
into *their* store, and only the `miner run` loop (or the operator accepting a receipt) puts
a forecast where the world can see it — the docs say the board is read-only but never say
plainly "the CLI commit is local; run the miner loop or send the receipt to the operator".
They also cannot author a question with the documented `taotell question add` and have it
resolved at all (P1-1), cannot trust the counters on `/track-record` (2× the forecasts that
exist, P1-2), and cannot count on the operations kit working at all if their checkout lives
under a directory whose name is not ASCII (P0-1 — fixed on this branch, but the class of bug
is worth remembering). The mechanism itself held up: 32 signed commits, 32 reveals, 22
resolution records, 62 score records (31 scores, each reissued once with its weight) and one
weight extrinsic, and an independent verifier that says the journal is intact — the failures
in this rehearsal are in the seams around it, where the copy, the operator commands and the
display meet the store.
