# Mechanism (workstream B)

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

`mechanism.store` writes sealed question/snapshot documents and delegates signed
records to `subnet.store.RecordStore`. The hand-written journal hash chain was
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
`[closes_at, reveal_ends_at)`. A committed-but-unrevealed submission scores
nothing and triggers the one-question cooldown in contract §3.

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

## 7. CLI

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
```

Every command prints one JSON object. The operator keys are sr25519 URIs; no
write path accepts unsigned input.
