# Interface Contract v1

Status: P0 freeze draft · 2026-12-06

All times are UTC, RFC3339 with `Z`. All amounts are TAO with 9 decimals. All hashes are `sha256:<hex>`.

## 1. Question

```json
{
  "id": "sn42-miners-450-20261213",
  "title": "Will CADmind reach 450 registered miners by 2026-12-13?",
  "category": "subnet-growth",
  "opens_at": "2026-12-07T00:00:00Z",
  "closes_at": "2026-12-12T23:59:00Z",
  "resolves_at": "2026-12-13T00:00:00Z",
  "resolution_source": "daily-scan",
  "resolution_rule": {
    "kind": "chain_field",
    "netuid": 42,
    "field": "registered_miners",
    "op": ">=",
    "threshold": 450
  },
  "edge_cases": "450 counts as YES; subnet deregistration is VOID",
  "void_rule": "exclude",
  "status": "open"
}
```

Rule kinds:

- `chain_field`: `{netuid, field, op, threshold}`; `op ∈ {">=", "<=", ">", "<", "=="}`
- `price_close`: `{exchange, pair, date, op, threshold}`; `date` is the UTC date of the daily candle open time

State machine: `draft → open → locked → resolving → resolved | void → archived`

Invariants:

- After `open`, no field except `status` may change.
- `id` is globally unique; format `{topic}-{slug}-{resolve_date}`.

## 2. Submission

```json
{
  "question_id": "sn42-miners-450-20261213",
  "miner_hotkey": "5F3a...",
  "commit": "sha256:...",
  "committed_at": "2026-12-10T12:00:00Z",
  "commit_block": 8597000,
  "stake_snapshot_block": 8597000,
  "stake": 12.5,
  "probability": null,
  "reason": null,
  "reason_hash": null,
  "nonce": null,
  "revealed_at": null,
  "valid": true
}
```

Commit calculation:

```text
sha256(question_id + "|" + miner_hotkey + "|" + probability + "|" + reason + "|" + nonce)
```

Invariants:

- After commit, `commit`, `committed_at`, and `commit_block` cannot change.
- Reveal only fills `probability`, `reason`, `reason_hash`, `nonce`, and `revealed_at`.
- No reveal within 30 minutes after close → `valid=false`.
- Probability is 0.00–1.00 with two decimals.

## 3. Resolution

```json
{
  "question_id": "sn42-miners-450-20261213",
  "resolved_at": "2026-12-13T00:05:00Z",
  "source": {
    "kind": "snapshot",
    "path": "data/snapshots/2026-12-13.json",
    "sha256": "sha256:...",
    "captured_at": "2026-12-13T00:00:12Z"
  },
  "observed": 461,
  "outcome": 1,
  "void": false,
  "note": null,
  "supersedes": null
}
```

Invariants:

- Append-only; corrections use a new record with `supersedes`.
- `outcome` is 0 or 1; when `void=true`, `outcome=null`.
- A snapshot must include `sha256` and `captured_at`.

## 4. Score

```json
{
  "question_id": "sn42-miners-450-20261213",
  "miner_hotkey": "5F3a...",
  "probability": 0.72,
  "outcome": 1,
  "brier": 0.0784,
  "score": 0.9216,
  "stake": 12.5,
  "weight": 0.031,
  "computed_at": "2026-12-13T00:10:00Z"
}
```

Formulas:

```text
brier = (probability - outcome)^2
score = 1 - brier
```

The `weight` aggregation formula (stake weighting, caps, time decay) is defined by mechanism design; the interface only requires reproducibility.

Invariants:

- Every `Score` can be recomputed from `Submission + Resolution`.
- A `void=true` question produces no Score.

## 5. CLI

```text
taotell question add --file questions/q1.json
taotell question list
taotell question show <id>

taotell miner run --wallet <name> --hotkey <name> --netuid <n>
taotell miner submit --question <id> --probability 0.72 --reason "..." --nonce <hex>

taotell validator run --wallet <name> --hotkey <name> --netuid <n>

taotell resolve --question <id> --snapshot <path>
taotell score --question <id>
taotell verify --question <id>

taotell serve --port 8080
```

## 6. API

Public read-only:

```text
GET /questions
GET /questions/:id
GET /questions/:id/consensus
GET /questions/:id/records
GET /miners/:hotkey
GET /miners/:hotkey/calibration
GET /health
```

### Deferred (v2, not in v1)

v1 is CLI + read-only API. The web does not submit, connect a wallet, or sign. A hosted-miner entry point is post-v1 work.

```text
POST /forecasts   Authorization: Bearer <hosted-miner-key>
```

Response:

```json
{
  "ok": true,
  "question_id": "...",
  "commit": "sha256:...",
  "committed_at": "..."
}
```

## 7. Storage

```text
data/
  questions/<id>.json
  snapshots/<YYYY-MM-DD>.json
  submissions/<question_id>/<hotkey>.json
  resolutions/<question_id>.json
  scores/<question_id>.json
  journal.jsonl
```

## 8. Global invariants

1. Every artifact carries a `sha256`; anyone can recompute it.
2. All storage timestamps are UTC; presentation may localize.
3. A question is immutable after `open`; settlements are append-only.
4. Every Score recomputes from Submission + Resolution.
5. No `valid=true` reveal, no Score.
6. Any VOID produces no score and does not count toward the minimum question count.
