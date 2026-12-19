# Interface Contract v2

Status: P0 fix draft, addresses review blockers S1–S8 / C1–C5 · 2026-12-06

Amended 2026-12-07: §1 makes `chain_id` a frozen record-domain field and the
four price questions declare it; §7 and §11 say the same thing in one sentence.
This defines a value that was previously missing for venue questions; it does
not change any signed preimage, and the cross-network replay rule is unchanged.

All times are UTC, RFC3339 with `Z`. No floating point is stored. All integers are fixed point:

- probability: basis points, `0..10000`
- TAO: RAO, `1e9` per TAO
- shares: parts per `1e9`
- price: `1e8` per unit

Display layers may format; storage and hashing use the fixed-point values.

## 0. Types and canonical encoding

- Hash: `sha256:<hex>`
- Hotkey: SS58 string
- `canonical_json(x)`: UTF-8, NFC-normalized strings, keys sorted, no insignificant whitespace, no floats. This is the only encoding used for hashing and signing.
- `Signature`: `{ "scheme": "sr25519", "signer_hotkey": "...", "signature_hex": "...", "payload_sha256": "sha256:..." }`
- `payload_sha256 = sha256(canonical_json(body without signature))`; `signature_hex` is the sr25519 signature over those 32 bytes.
- `BlockRef`: `{ "chain_id": "test", "block_number": 9658945, "block_hash": "0x..." }`

## 1. Question

```json
{
  "id": "sn42-uids-450-20261213",
  "schema": 2,
  "title": "Will CADmind reach 450 registered UIDs at 2026-12-13T00:00:00Z?",
  "category": "subnet-growth",
  "chain_id": "test",
  "opens_at": "2026-12-07T00:00:00Z",
  "closes_at": "2026-12-12T12:00:00Z",
  "reveal_ends_at": "2026-12-12T18:00:00Z",
  "resolves_at": "2026-12-13T00:00:00Z",
  "resolution_source": {
    "kind": "chain",
    "chain_id": "test",
    "pallet": "SubtensorModule",
    "item": "SubnetworkN",
    "netuid": 42
  },
  "resolution_anchor": {
    "kind": "block_time",
    "chain_id": "test",
    "at": "2026-12-13T00:00:00Z",
    "selection": "first_block_at_or_after"
  },
  "resolution_rule": {
    "kind": "threshold",
    "unit": "uids",
    "op": ">=",
    "threshold": 450
  },
  "void_conditions": [
    { "kind": "netuid_missing", "netuid": 42, "at": "anchor" }
  ],
  "status": "draft"
}
```

Rule kinds:

- `threshold` with `unit ∈ {uids, rao, bp, price_e8}` and `op ∈ {">=", "<=", ">", "<"}`; `==` is not allowed.
- `formula` with `name` and `args`; the named formula must exist in `docs/mechanism.md` with a worked example.

Source kinds:

- `chain`: `{chain_id, pallet, item, netuid}`; the item must be a real Subtensor storage function.
- `exchange`: `{exchange, pair, interval, candle_open, field, must_be_closed}`.

### `chain_id` is the record domain

The optional top-level `chain_id` names the **network this question's signed records belong to** — the value inside every Commit, Reveal, Resolution and Score payload (§2, §7). It is not the observation source: the source is fixed by `resolution_source`, which either names a chain storage item or an exchange candle, and `chain_id` never names a venue.

- A chain question may omit it, in which case it must equal `resolution_source.chain_id`. If both are present they must match.
- An exchange question must declare it, because its source has no chain of its own. The thirty-question registry (twenty tournament plus ten daily) declares `"chain_id": "mainnet"` on its four price questions; the value says which network the record belongs to, while `resolution_source` says the value came from Gate.io.
- It is a frozen field like every other question field. The four price questions received it while they were still `draft`, before `open`; from `open` on, no field except `status` changes (Invariants below). Adding it later would be a new question, not an edit.

Anchor:

- Chain: `first_block_at_or_after` a UTC timestamp; the resolution record must include `block_number` and `block_hash`.
- Exchange: the candle whose `open_time` equals `candle_open`, and `must_be_closed=true`.

Invariants:

- `closes_at < reveal_ends_at < resolves_at`.
- If the outcome can be observed before `reveal_ends_at`, the question is invalid.
- After `open`, no field except `status` changes.
- `void_conditions` are structured predicates, not prose.

## 2. Commit

```json
{
  "type": "commit",
  "schema": 2,
  "id": "sha256:...",
  "question_id": "sn42-uids-450-20261213",
  "submission_id": "sha256:...",
  "version": 1,
  "replaces_id": null,
  "miner_hotkey": "5F3a...",
  "commit": "sha256:...",
  "chain_id": "test",
  "tx_hash": null,
  "anchor": "validator_log",
  "created_at": "2026-12-10T12:00:00Z",
  "signature": {
    "scheme": "sr25519",
    "signer_hotkey": "5F3a...",
    "signature_hex": "0x...",
    "payload_sha256": "sha256:..."
  }
}
```

Commit preimage (`canonical_json`):

```json
{
  "domain": "taotell.commit.v2",
  "chain_id": "test",
  "question_id": "sn42-uids-450-20261213",
  "miner_hotkey": "5F3a...",
  "probability_bp": 7200,
  "reason": "NFC-normalized UTF-8, may contain any character including |",
  "nonce": "32 random bytes, lowercase hex"
}
```

`commit = sha256(canonical_json(preimage))`.

Two ids, different jobs:

- `submission_id` is a 32-hex-char random value chosen by the miner on the first
  commit for a question. It never changes across versions and is echoed by the
  reveal. It is an opaque handle, not a hash of content.
- `id` is the record hash: `sha256(canonical_json(body without id and signature))`.
  The signature covers the canonical body *including* `id`.
- `commit` is the preimage hash above. A same-version record with a different
  `submission_id` is a different submission.

Versioning:

- Each commit is a new immutable record with `version = max + 1`.
- `replaces_id` points to the previous version.
- The latest version with `created_at < closes_at` is the one that can be revealed and scored.
- Duplicate requests with the same `submission_id` are idempotent; a different `submission_id` is a new version.
- `tx_hash` is optional; `anchor ∈ {validator_log, chain}`. If `anchor=chain`, `tx_hash` is required. The demo may claim on-chain anchoring only when `tx_hash` exists.

## 3. Reveal

```json
{
  "type": "reveal",
  "schema": 2,
  "id": "sha256:...",
  "question_id": "sn42-uids-450-20261213",
  "submission_id": "sha256:...",
  "miner_hotkey": "5F3a...",
  "probability_bp": 7200,
  "reason": "...",
  "nonce": "...",
  "created_at": "2026-12-12T12:30:00Z",
  "signature": {
    "scheme": "sr25519",
    "signer_hotkey": "5F3a...",
    "signature_hex": "0x...",
    "payload_sha256": "sha256:..."
  }
}
```

Validator checks:

1. `commit == sha256(canonical_json(preimage))`
2. signature valid for `miner_hotkey`
3. `created_at < reveal_ends_at`
4. `question_id` matches and the commit is the latest version before close

If no valid reveal by `reveal_ends_at`, the submission is `invalid`, produces no score, and triggers the one-round cooldown defined in `docs/mechanism.md`: the hotkey is ineligible for every question in the next round, where a round is the set of questions sharing the next strictly later `closes_at`.

## 4. Record shape

Records are flat typed objects (the Commit, Reveal, Resolution, Score shapes in
§2, §3, §5, §6), not wrappers with a nested `payload`. Every record has:

```json
{
  "type": "commit | reveal | resolution | score",
  "schema": 2,
  "id": "sha256:...",
  "created_at": "...",
  "signature": { "scheme": "sr25519", "signer_hotkey": "...", "signature_hex": "0x...", "payload_sha256": "sha256:..." }
}
```

`id = sha256(canonical_json(record without id and signature))`; the signature
covers that same body plus `id`. Corrections are new records with a top-level
`supersedes`; nothing is mutated.

## 5. Resolution

```json
{
  "type": "resolution",
  "schema": 2,
  "id": "sha256:...",
  "question_id": "sn42-uids-450-20261213",
  "anchor": {
    "chain_id": "test",
    "block_number": 9658945,
    "block_hash": "0x..."
  },
  "source_snapshot": {
    "path": "data/snapshots/test/9658945.json",
    "sha256": "sha256:...",
    "state_hash": "sha256:..."
  },
  "observed": { "raw": "414", "value": 414 },
  "outcome": 1,
  "void": false,
  "status": "proposed",
  "proposed_at": "2026-12-13T00:05:00Z",
  "dispute_window_ends_at": "2026-12-14T00:05:00Z",
  "finalized_at": null,
  "supersedes": null,
  "attestations": [
    {
      "scheme": "sr25519",
      "validator_hotkey": "5G...",
      "signature_hex": "0x...",
      "payload_sha256": "sha256:..."
    }
  ]
}
```

An attestation signs `canonical_json({...resolution without id, signature,
attestations, "attestations": []})`. A price question's value is the exchange
candle, pinned in `source_snapshot`; its anchor block is read from the
question's declared `chain_id` (§1) so the capture is timestamped on the network
the record belongs to, not on the scoring subnet. The mechanism resolver records
the candle anchor when it settles a stored snapshot:

```json
{ "kind": "candle_close", "exchange": "gateio", "pair": "TAO_USDT",
  "candle_open": "2026-12-24T00:00:00Z", "must_be_closed": true }
```

The live runtime proposes the same question with `anchor.chain_id` equal to the
declared `chain_id` (for example `mainnet`, read over `finney`) and the candle
pinned in the snapshot; settlement therefore needs RPC access to the declared
chain, not only to the delivery subnet.

States: `proposed → finalized | disputed → finalized | void`.

- Scores are written only after `finalized`.
- Weights are set only after `finalized`.
- A correction after finalization creates a new resolution with `supersedes` and a new score set; already-set weights are corrected in the next tempo.
- `void=true` requires `outcome=null` and a `void_reason` matching a `void_conditions` predicate.

## 6. Score and weight

```json
{
  "type": "score",
  "schema": 2,
  "id": "sha256:...",
  "question_id": "...",
  "chain_id": "mainnet",
  "miner_hotkey": "5F3a...",
  "probability_bp": 7200,
  "outcome": 1,
  "brier_bp": 784,
  "score_bp": 9216,
  "stake_rao": "12500000000",
  "weight_bp": 310,
  "computed_at": "...",
  "resolution_id": "sha256:...",
  "signature": { "scheme": "sr25519", "signer_hotkey": "5G...", "signature_hex": "0x...", "payload_sha256": "sha256:..." }
}
```

Formulas (integer, round half up):

```text
brier_bp  = ((probability_bp - outcome * 10000)^2 + 5000) / 10000
score_bp  = 10000 - brier_bp
```

Weight rule (contract §6, revised 2026-12-19; `docs/mechanism.md` must match):

```text
no_information_score_bp = 7500
eligible      = (questions_finalized >= 5) and (decayed_score_bp > 7500)
decayed_score = sum(score_bp * 2^(-age_days/14)) / sum(2^(-age_days/14))
raw_weight    = (decayed_score_bp - 7500) * (stake_rao // 1e9)
cluster_cap   = identical score vectors: combined raw <= strongest member raw
weight_bp     = normalize(raw_weight to sum 10000)
burn_bp       = 10000 - sum(weight_bp) -> UID 0 burn target
```

- `age_days` uses the finalized time, not the submission time.
- The floor is strict: 50/50 (score 7500 bp) and any worse forecast earn zero weight. The old 5000 bp floor and `isqrt(stake)` factor are superseded.
- Stake is linear with no per-hotkey or per-coldkey cap: any identity-based cap can be evaded by splitting above it. The old per-coldkey 2000 bp cap and the intermediate per-hotkey 10,000 TAO cap are removed; splitting with the same total stake and skill cannot increase total raw weight.
- Miners with exactly identical per-question score vectors are grouped; the cluster's combined raw weight is scaled down to at most its strongest member's raw weight. Statistical near-clone correlation is not implemented.
- Unallocated weight (for example when no miner clears the strict floor) is assigned to UID 0, the validator's burn target (`burn_hotkey`); with burn routing the vector sums to 10000 bp.
- The coldkey for each hotkey is resolved from the metagraph at the anchor block; it is not carried in the record.
- A missing coldkey mapping is an error: the validator refuses to score. It never falls back to the hotkey as a synthetic coldkey.
- Miners with fewer than 5 finalized questions are `not_ranked`, not zero-scored.
- Weights aggregate every finalized question in the store. A validator that reads only the current question cannot produce a five-question aggregate and must not set weights.
- On-chain weight: `u16 = round(weight_bp * 65535 / 10000)`.

## 7. Trust model

- Miner commit and reveal are signed by the miner hotkey over `canonical_json` of the payload.
- Validator attestations are signed by the validator hotkey; a resolution needs at least one attestation in v1.
- `chain_id` is inside every signed payload to prevent cross-network replay. For a question whose source is off-chain, the question itself declares that domain (§1); it is not derived from the venue name.
- v1 is operator-validator authoritative: independent validators can reproduce scores from records, but the operator's attestation is the one used for weights. This limitation is stated in the mechanism page; it is not presented as a fully decentralized validator set.
- `set_weights` is called after `resolution.finalized`; the tx hash is recorded in `docs/evidence/weights/<question_id>.json`.

## 8. CLI

```text
taotell question add --file questions/q1.json
taotell question list
taotell question show <id>

taotell miner run --wallet <name> --hotkey <name> --netuid <n>
taotell miner commit --question <id> --probability-bp 7200 --reason "..." --nonce <hex>
taotell miner reveal --question <id> --submission-id <id>
taotell miner status --hotkey <hotkey>

taotell validator run --wallet <name> --hotkey <name> --netuid <n>
taotell validator attest --question <id> --resolution <id>

taotell resolve --question <id> --anchor <block|time>
taotell score --question <id>
taotell verify --question <id>

taotell serve --port 8080
```

## 9. API

Public read-only:

```text
GET /questions?status=open&limit=50&cursor=...
GET /questions/:id
GET /questions/:id/consensus
GET /questions/:id/records?limit=50&cursor=...
GET /miners/:hotkey
GET /miners/:hotkey/calibration
GET /health
```

Response envelope:

```json
{ "ok": true, "data": {}, "updated_at": "2026-12-13T00:10:00Z", "next_cursor": null }
```

Error envelope:

```json
{
  "ok": false,
  "error": {
    "code": "question_closed",
    "message": "question is closed",
    "details": { "question_id": "..." }
  }
}
```

Codes and HTTP status:

| code | HTTP |
|---|---|
| `invalid_question` | 400 |
| `question_closed` | 409 |
| `already_committed` | 409 |
| `not_revealed` | 409 |
| `not_found` | 404 |
| `rate_limited` | 429 |
| `internal` | 500 |

Pagination: `limit` max 100; `cursor` is opaque; `next_cursor` is null on the last page. `updated_at` is the newest record time.

### Forecast transport (v1): signed records, not transactions

There is no forecast extrinsic and no write endpoint. Commit and Reveal are
canonical signed JSON records (`canonical_json`, sr25519 over the payload hash,
then stored append-only).

- **Path A (CLI)**: `taotell miner commit` and `taotell miner reveal` write the
  signed records. This route always works.
- **Path B (browser, M3)**: `/mine` builds the same record, shows the decoded
  payload and both chain hashes, has the Polkadot.js extension sign it with the
  **hotkey** (the coldkey never enters the page), and exports a signed receipt
  file. The miner submits it with `taotell miner submit --file receipt.json`.

The board stays read-only and this API stays GET-only. There is no custody, no
server-side signing, and nothing is stored server-side by the console.

### Deferred (post-v1)

A hosted-miner entry, and an operator-run signature-only ingest endpoint so a
receipt can be posted instead of handed to the CLI.

```text
POST /forecasts   Authorization: Bearer <hosted-miner-key>
```

## 10. Storage

```text
data/
  questions/<id>.json
  records/<question_id>/<record_id>.json
  resolutions/<question_id>/<resolution_id>.json
  scores/<question_id>/<miner_hotkey>.json
  snapshots/<chain_id>/<block_number>.json
  journal.jsonl
```

`journal.jsonl` is append-only; each line includes the previous line hash, forming a hash chain.

## 11. Global invariants

1. `closes_at < reveal_ends_at < resolves_at`; the outcome must be unobservable at reveal time.
2. Chain resolutions pin `chain_id`, `block_number`, `block_hash`; price resolutions pin exchange, pair, candle open time, and `must_be_closed=true`. Every record carries the question's frozen `chain_id` (§1) as its record domain, including price resolutions.
3. No floats in storage; all values are fixed point.
4. Every record is signed and content-addressed.
5. Scores are written only after a resolution is `finalized`.
6. Corrections use `supersedes`; nothing is mutated.
7. No valid reveal, no score; a committed-but-unrevealed submission triggers the one-round cooldown (all questions in the next round).
8. `void_conditions` are structured predicates with a defined source.
