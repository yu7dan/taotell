# Mechanism

Status: v2 · 2026-12-06 · matches `src/taotell/mechanism/` and `docs/interfaces.md`

The mechanism layer is the validator-side implementation of the contract. It
does not define a second protocol: every record is built and verified with the
primitives in `src/taotell/subnet/`.

- code: `src/taotell/mechanism/`
- shared primitives: `src/taotell/subnet/{canonical,protocol,scoring,store}.py`
- data: `data/` (questions, snapshots, baselines, signed records)
- tests: `tests/mechanism/`
- runtime dependency: Python 3.11+, `pytest` for tests, `bittensor` for sr25519

## 1. One implementation, one encoding

`mechanism.canonical` re-exports `subnet.canonical`. All hashing and signing go
through:

```text
canonical_json(x) = UTF-8, NFC-normalized strings, sorted keys,
                    no insignificant whitespace, no floats
```

The old pipe-joined commit string is gone. A commit is exactly contract §2:

```text
commit = sha256(canonical_json({
  "domain": "taotell.commit.v2",
  "chain_id": "mainnet",
  "question_id": "<id>",
  "miner_hotkey": "<ss58>",
  "probability_bp": 7200,
  "reason": "NFC UTF-8, any character including |",
  "nonce": "<32 bytes lowercase hex>"
}))
```

`mechanism.store` writes question files as plain schema-2 documents (the digest
of a saved question is recorded beside it — in the operator log at creation and
in the signed evidence join's `question_sha256` once it settles) and writes
sealed snapshot/baseline documents; it delegates signed records to
`subnet.store.RecordStore`. The hand-written journal hash chain was
removed; `data/journal.jsonl` is now the contracted record journal, and
`data/events.jsonl` is a non-evidence operator log.

## 2. Signed records

| record | signer | shape |
|---|---|---|
| Commit | miner hotkey | contract §2 flat object |
| Reveal | miner hotkey | contract §3 flat object |
| Resolution | operator/validator hotkey | contract §5, plus one attestation |
| Score | operator/validator hotkey | contract §6 |

Every record carries `chain_id` (resolution/commit) or binds it through the
commit preimage, and a `signature` block:

```json
{ "scheme": "sr25519", "signer_hotkey": "5...", "signature_hex": "0x...",
  "payload_sha256": "sha256:..." }
```

- `id = sha256(canonical_json(record without id and signature))`
- the signature covers the canonical body **including** `id`
- `submission_id` is a miner-chosen 32-hex handle, stable across versions
- corrections append a new record with `supersedes`; nothing is mutated

`verify` re-checks every signature and the record journal. Rewriting an artifact
in `data/` is detected; it is no longer enough to recompute a self-made hash.

### Commit/reveal pairing

A reveal is valid only for the commit it names and only if all of these hold:

- the same `submission_id`, `question_id` and `miner_hotkey`;
- the same `version` (when the reveal carries one) and the same `schema`;
- the reveal recomputes `commit` from `probability_bp`, `reason` and `nonce`;
- the commit is the latest version before `closes_at`.

Consequently a schema-1 reveal cannot score a schema-2 commit, and a reveal
that matches an older commit version is ignored rather than paired with the
newest one.

## 3. Question lifecycle

```text
draft -> open -> locked -> resolving -> resolved | void -> archived
```

A question is immutable except for `status` from `open` onward. The v2 schema
(`questions_v2.check_question`) enforces:

- `opens_at < closes_at < reveal_ends_at < resolves_at`
- the outcome is unobservable before `reveal_ends_at`
- fixed-point units only: `uids`, `rao`, `bp`, `price_e8`
- `==` is rejected; missing data is VOID through structured predicates
- chain anchors are `first_block_at_or_after` a UTC time
- exchange anchors are a closed daily candle (`candle_close`)

A commit is accepted before `closes_at`. A reveal is accepted in
`[closes_at, reveal_ends_at)`; an early reveal before `closes_at` is rejected,
because it would let other miners copy the answer before the commit window
closes. A committed-but-unrevealed submission scores nothing.

### Next-round cooldown (precise definition)

Questions are grouped into rounds by identical `closes_at`.

1. For each question in a round, take the latest Commit per hotkey with
   `created_at < closes_at`.
2. If that hotkey has no Reveal with
   `closes_at <= reveal.created_at < reveal_ends_at`, it missed the round.
3. Every submission from that hotkey in the **next round** — the smallest
   `closes_at` strictly greater than the missed round — is `eligible=false`.
   It is excluded from consensus and produces no Score.
4. The round after the next round is clean again.

Example: round 1 closes at 22:00 and round 2 at 22:20. Alice commits in round 1
and never reveals; her round-2 submissions are ineligible and score nothing.
She commits and reveals normally in round 3 (22:40), so round 3 counts. The
audit object on the score view is
`{round, previous_round, cooldown: true, reason: "missed_reveal",
question_id, submission_id}`, recomputed from the signed records.

## 4. Resolution finality

A resolution starts as `proposed`:

```json
{ "status": "proposed", "proposed_at": "...",
  "dispute_window_ends_at": "...", "finalized_at": null }
```

- chain: pins `chain_id`, `block_number`, `block_hash` from the settled block;
- exchange: pins `kind=candle_close`, exchange, pair, candle open time, and
  `must_be_closed=true`;
- `source_snapshot` pins the file sha256 and a hash of the normalized selector
  state.

`finalize` promotes it to `finalized` only after the dispute window (default 24
hours, configurable). `score` refuses to run before that point. A correction
after finalization is a new resolution with `supersedes` and a new score set;
already-set weights are corrected at the next tempo.

## 5. Settlement metrics

All values are integers at one pinned block. Floats are never stored.

| selector | storage item | unit | rule |
|---|---|---|---|
| registered UIDs | `SubnetworkN[netuid]` | `uids` | exact count |
| validators | `ValidatorPermit[netuid]` | `uids` | count of `true` |
| emission sum | `Emission[netuid]` | `rao` | exact sum |
| top-1 earning | `Emission[netuid]` | `bp` | `max / sum`, half up |
| price close | Gate.io daily candle | `price_e8` | half up |

**Frozen concentration metric.** `top1_of_earning = max(Emission) / sum(Emission)`
over `Emission` only. The `Incentive` vector is never used for a question
baseline: at block 9659007 netuid 34 is 0.457122 under Emission and 0.850014
under Incentive, which flips Q4. Question baselines are recomputed from the same
pinned block as the selector (`sn34-top1-emission-5000-20261224`: 4571 bp).
The baseline artifact is pinned at block 9659014 (sha256
`5a5d3576…22bcf4`), recaptured through
`wss://archive.chain.opentensor.ai:443` because the default entrypoint prunes
that state. Q2 is netuid 58 at 600 UIDs: baseline 546, cap 1,024.

## 6. Scoring and weights

Integer Brier, round half up:

```text
brier_bp = ((probability_bp - outcome * 10000)^2 + 5000) / 10000
score_bp = 10000 - brier_bp
```

`mechanism.scoring` re-exports `subnet.scoring`; there is no second Brier
implementation. Per-question rows carry `probability_bp`, `outcome`,
`brier_bp`, `score_bp`, `stake_rao`, `weight_bp`, and the `resolution_id`.

Validator weights are the frozen contract §6 formula:

```text
eligible      = questions_finalized >= 5 and decayed_score_bp >= 5000
decayed_score = sum(score_bp * 2^(-age_days/14)) / sum(2^(-age_days/14))
raw_weight    = (decayed_score_bp - 5000) * isqrt(min(stake_rao, 10_000 TAO) / 1e9)
weight_bp     = normalize(raw_weight to 10000), coldkey cap 2000 bp
u16           = round(weight_bp * 65535 / 10000)
```

Coldkeys are resolved from the metagraph at the anchor block; they are not a
record field. Fewer than five finalized questions means `not_ranked`, not zero.

### Consensus view

`mechanism.aggregate.consensus` returns integer `bp` statistics for the board:
`n, median_bp, mean_bp, p25_bp, p75_bp, stake_mode, cap_tao,
total_stake_rao`.

- `MIN_MEANINGFUL_STAKE_RAO = 1 TAO` (`1_000_000_000` rao). A stake below it
  is dust and counts as zero, both for the eligibility count and for the
  weighted calculation. The floor matches the cap floor, so no sub-TAO stake
  can buy a weighted voice.
- `nonzero_stake_n < 5` (miners with `stake_rao >= MIN_MEANINGFUL_STAKE_RAO`):
  unweighted median/mean/percentiles, `stake_mode = "unweighted"`,
  `cap_tao = null`. This includes the all-zero-stake case and a five-key round
  where only one key is funded.
- otherwise stake-weighted, with each miner capped at
  `max(1 TAO, 3 * median(meaningful stakes))`; dust is weighted as zero and
  `cap_tao` is a decimal string.
- rows with `eligible=false` are removed before any statistic.

A single whale therefore cannot drag the median at MVP size: three miners with
stakes 1, 1 and 10,000 TAO are unweighted, and five miners where four have zero
stake and one has 10,000 TAO are also unweighted. Four 1-RAO keys plus one
10,000-TAO whale are still unweighted because 1 RAO is dust. Weighted mode
starts only when at least five miners carry at least 1 TAO each.

## 7. Data layout: official vs demo

`data/questions/` is the official registry and contains exactly twenty schema-2
files (wave 1: ten, wave 2: ten). Live smoke runs and signed demos write under
`data/demo/` with the same
relative layout (`questions/`, `records/`, `resolutions/`, `scores/`,
`snapshots/`, `journal.jsonl`). Product/API defaults read only
`data/questions`; the demo build reads `data/demo`. Derived evidence joins live
in `data/evidence/` (and `data/demo/evidence/`), never inside `data/records/`:
the shared `RecordStore.verify` treats any unjournaled file under `records/` as
an orphan.

```sh
PYTHONPATH=src uv run python -m taotell.mechanism.cli --data data/demo verify --all
```

Moving demo data does not rewrite sealed contents; the verifier resolves a
recorded snapshot path against the active data root's `snapshots/` directory
when the original path is not present.

## 8. CLI

```sh
PYTHONPATH=src uv run python -m taotell.mechanism.cli questions-v2 \
  --dir data/questions --baseline data/baselines/mainnet/9659014.json

PYTHONPATH=src uv run python -m taotell.mechanism.cli commit   --question <id> --keypair-uri //Alice \
  --probability-bp 7200 --reason "..." --nonce <64 hex>
PYTHONPATH=src uv run python -m taotell.mechanism.cli reveal   --question <id> --keypair-uri //Alice \
  --submission-id <32 hex> --probability-bp 7200 --reason "..." --nonce <64 hex>
PYTHONPATH=src uv run python -m taotell.mechanism.cli resolve  --question <id> --snapshot <file> \
  --operator-uri //Dave --dispute-window-hours 24
PYTHONPATH=src uv run python -m taotell.mechanism.cli finalize --question <id> --operator-uri //Dave
PYTHONPATH=src uv run python -m taotell.mechanism.cli score    --question <id> --operator-uri //Dave \
  --stakes stakes.json
PYTHONPATH=src uv run python -m taotell.mechanism.cli record   --question <id>
PYTHONPATH=src uv run python -m taotell.mechanism.cli verify   --question <id>

# live signed demo: writes data/demo, not the official registry
PYTHONPATH=src uv run python -m taotell.mechanism.cli --data data loop \
  --netuid 58 --field registered_miners --op '>=' --threshold 500
```

Every command prints one JSON object. The operator keys are sr25519 URIs; no
write path accepts unsigned input.
