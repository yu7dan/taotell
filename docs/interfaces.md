# 接口契约 v1

状态：P0 冻结草案 · 2026-12-06

所有时间都是 UTC，RFC3339，带 `Z`。所有金额单位是 TAO，保留 9 位小数。所有哈希是 `sha256:<hex>`。

## 1. Question

```json
{
  "id": "sn42-miners-450-20261213",
  "title": "CADmind 的注册矿工数会在 12/13 达到 450 吗？",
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
  "edge_cases": "等于 450 算 YES；子网注销算 VOID",
  "void_rule": "exclude",
  "status": "open"
}
```

规则类型：

- `chain_field`：`{netuid, field, op, threshold}`；`op ∈ {">=", "<=", ">", "<", "=="}`
- `price_close`：`{exchange, pair, date, op, threshold}`；`date` 是日线 open time 的 UTC 日期

状态机：`draft → open → locked → resolving → resolved | void → archived`

不变量：

- `open` 之后，除 `status` 外任何字段不可改。
- `id` 全局唯一，格式 `{topic}-{slug}-{resolve_date}`。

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

commit 计算：

```text
sha256(question_id + "|" + miner_hotkey + "|" + probability + "|" + reason + "|" + nonce)
```

不变量：

- commit 后 `commit`、`committed_at`、`commit_block` 不可改。
- reveal 只填 `probability`、`reason`、`reason_hash`、`nonce`、`revealed_at`。
- 截止后 30 分钟未 reveal → `valid=false`。
- 概率是 0.00–1.00 的两位小数。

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

不变量：

- 只增不改；更正用新记录 + `supersedes`。
- `outcome` 只能是 0、1；`void=true` 时 `outcome=null`。
- 快照必须带 `sha256` 和 `captured_at`。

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

公式：

```text
brier = (probability - outcome)^2
score = 1 - brier
```

`weight` 的聚合公式由机制设计决定（stake 加权、上限、时间衰减）；接口只要求可复算。

不变量：

- 任意 `Score` 都能从 `Submission + Resolution` 重算。
- `void=true` 的题不产生 Score。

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

公开只读：

```text
GET /questions
GET /questions/:id
GET /questions/:id/consensus
GET /questions/:id/records
GET /miners/:hotkey
GET /miners/:hotkey/calibration
GET /health
```

### Deferred（v2，不在 v1）

v1 只做 CLI + 只读 API；网页不提交、不连钱包、不签名。托管矿工入口等 v1 交付后再做。

```text
POST /forecasts   Authorization: Bearer <hosted-miner-key>
```

返回：

```json
{
  "ok": true,
  "question_id": "...",
  "commit": "sha256:...",
  "committed_at": "..."
}
```

## 7. 存储

```text
data/
  questions/<id>.json
  snapshots/<YYYY-MM-DD>.json
  submissions/<question_id>/<hotkey>.json
  resolutions/<question_id>.json
  scores/<question_id>.json
  journal.jsonl
```

## 8. 全局不变量

1. 所有产物带 `sha256`，任何人可复算。
2. 所有时间 UTC；展示层可本地化，存储层必须 UTC。
3. 题目 `open` 后不可改；结算只增不改。
4. 每个 Score 都能从 Submission + Resolution 重算。
5. 没有 `valid=true` 的 reveal，就没有 Score。
6. 任何 VOID 都不计分、不占最少题数。
