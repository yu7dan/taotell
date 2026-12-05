# TaoTell 机制（B 线）

状态：P1 已实现 · 2026-12-06 · 与 `src/taotell/mechanism/` 同步

本文是机制线的唯一说明。字段名、单位、时区遵守 `docs/interfaces.md`；本文解释「怎么算」，以及哪些口径是本项目自选的。

- 代码：`src/taotell/mechanism/`
- 数据：`data/`（题目、快照、提交、结算、分数、记录、日志）
- 测试：`tests/mechanism/`
- 不依赖：taostats、旧项目每日扫描、任何链下数据库

依赖只有 Python 标准库（WebSocket、SCALE 解码、xxhash64 都是自己实现的，见 `rpc.py` / `_xxhash.py`）。唯一的外部依赖是 pytest，且只在测试时需要；本仓库不建根 `pyproject.toml`，运行时用 `PYTHONPATH=src`。

---

## 1. 一题的生命周期

```
draft → open → locked → resolving → resolved | void → archived
```

| 步骤 | 命令 | 写入 | 规则 |
|---|---|---|---|
| 出题 | `question-add --file q.json` | `data/questions/<id>.json` | `open` 之后除 `status` 外任何字段不可改（`persist` 会逐字段比对，改了直接拒绝） |
| commit | `commit` | `data/submissions/<id>/<hotkey>.json` | 只在 `open` 且 `now < closes_at` 接受；同一 hotkey 只有一个生效 commit，截止前可 `--replace` 重提，旧 commit 归档到 `_history/` 并写日志 |
| reveal | `reveal` | 同上，补 `probability/reason/reason_hash/nonce/revealed_at` | 只在 `[closes_at, closes_at + 30min)` 接受；哈希不匹配拒绝且不改文件；窗口结束仍未 reveal → `valid=false` |
| finalize | `finalize` | 同上，`valid=false` | 窗口结束后把未 reveal 的标无效，写 `reveal_timeout` 日志 |
| 结算 | `resolve --snapshot <file>` | `data/resolutions/<id>.json` | 必须 `now >= resolves_at`；快照 sha256、block、captured_at 全部入档；只增不改，更正用 `--supersede` |
| 打分 | `score --question <id>` | `data/scores/<id>.json` | `brier=(p-o)^2`，`score=1-brier`；void 不产生 Score |
| 记录 | `record --question <id>` | `data/records/<id>.json` + `journal.jsonl` | 把 question/snapshot/resolution/scores 的 sha256 绑在一起写日志 |
| 复核 | `verify --question <id>` / `--all` | 只读 | 从 Submission + Resolution 重算全部分数，重算快照/产物哈希，校验日志哈希链；任何不一致报错，不自动修 |

commit 的计算（与契约一致）：

```
commit = sha256(question_id + "|" + miner_hotkey + "|" + probability + "|" + reason + "|" + nonce)
```

- `probability` 在预像里始终是两位小数字符串：`0.70`、`0.72`、`1.00`。
- `reason_hash = sha256(reason 的 UTF-8 字节)`，格式 `sha256:<hex>`。
- `nonce` 8–128 位字母数字；`reason` 1–500 字符且不含 `|`（分隔符），否则拒绝。
- commit 之后 `commit/committed_at/commit_block` 不可改；重提是**新版本**，旧版本以原文件形式归档，不被覆盖或删除。

---

## 2. 四个结算字段

全部来自 `SubtensorModule` 存储，且在同一次读取中固定到**同一个 finalized block**（`chain_getFinalizedHead`），四个字段彼此一致。存储 key = `twox128("SubtensorModule") ++ twox128(item) ++ netuid(u16 LE)`；`state_getStorage` 直接读原始值，再按 SCALE 解码（`Vec<bool>`、`Vec<u64>`、`u16`），不经过任何第三方索引。

| 字段 | 存储项 | 算法 | 单位 | 快照里的附加原始值 |
|---|---|---|---|---|
| `registered_miners` | `SubtensorModule::SubnetworkN[netuid]` | 直接取 u16 | 个（已注册 UID 数） | — |
| `validators` | `SubtensorModule::ValidatorPermit[netuid]` | `Vec<bool>` 中 `true` 的个数 | 个 | — |
| `emission_total` | `SubtensorModule::Emission[netuid]` | `sum(Vec<u64>)` | TAO（`rao / 1e9`，保留 9 位） | `emission_total_rao`（整数 rao，精确值） |
| `top1_of_earning` | `SubtensorModule::Emission[netuid]` | `max(vec) / sum(vec)`，保留 6 位 | 比例（0–1） | `top1_emission_rao`、`top1_uid` |

口径说明（必须读）：

- **`registered_miners` 是 `SubnetworkN`，即「已注册 UID 总数」，其中包含 validator UID。** 字段名沿用契约，但它不是「miner 数」。若要 miner 数，用 `registered_miners - validators` 估算；本机制不另造字段。主网 netuid 42 在 2026-12-05 的 `SubnetworkN=414`、`validators=1`。
- **`validators` 是 `ValidatorPermit` 为 true 的 UID 数**，即该子网当前被允许设权重的验证者槽位。用这个口径与 12/04 基线对得上：netuid 64 = 20（`docs/questions.md` Q7 的 20）。
- **`emission_total` 是该子网在当前区块的每 UID emission 之和**（rao → TAO）。主网多数子网落在 ~295.2 TAO，netuid 22 在 294.87；这与 12/04 基线 294.5 同源，但本机制不引用旧扫描，只引用自己拍的快照。
- **`top1_of_earning` = 最大单 UID emission 占比**，衡量收益集中度。它是区块级快照，会随 tempo 抖动；题目阈值都是两位小数（0.50、0.80），快照保留 6 位并按 6 位比较。同一题在结算时刻只有一次快照，抖动已被「截止时间 + 快照 block」固定住。
- 派生字段一律可从快照里的 rao 整数复算：

  ```
  emission_total   == round(emission_total_rao / 1e9, 9)
  top1_of_earning  == round(top1_emission_rao / emission_total_rao, 6)
  ```

- 快照还会记录 `uid_count_permits` / `uid_count_emission`。两者必须都等于 `registered_miners`，否则该子网记为字段错误（`error` 非空）→ VOID。这防止「存储读了一半」被当成有效数据。

真实样例（`data/snapshots/2026-12-05.json`，block 9658889，sha256 `sha256:4bea1f6c…afec3`）：

| netuid | registered_miners | validators | emission_total (TAO) | top1_of_earning |
|---|---|---|---|---|
| 42 | 414 | 1 | 266.39999925 | 0.231318 |
| 130 | 256 | 4 | 295.201647156 | 0.867587 |
| 129 | 209 | 5 | 295.201646887 | 0.371110 |
| 34 | 256 | 7 | 295.201646961 | 0.457122 |
| 11 | 256 | 8 | 295.201646951 | 0.426703 |
| 18 | 257 | 9 | 1476.008231679 | 0.299907 |
| 64 | 256 | 20 | 295.201646320 | 0.141580 |
| 22 | 256 | 9 | 294.865592982 | 0.319470 |

（`top1_of_earning` 的 UID、rao 分子分母都在快照里，可逐项复算。）

---

## 3. VOID 规则

题目 `void_rule` 固定为 `exclude`：不计分、不占「最少 N 题」。

| 情况 | 结果 |
|---|---|
| 快照里没有该 netuid | VOID，`note` 写明 netuid 与快照日期 |
| `NetworksAdded[netuid] = false`（子网注销/未注册） | VOID |
| 字段为 `null` | VOID |
| 快照该子网 `error` 非空（长度不一致、解码失败） | VOID |
| 价格对缺失 | VOID |
| 价格 K 线 `window_closed=false`（还在走） | VOID，绝不用未收盘价 |
| 快照价格日期 ≠ 规则日期 | VOID |
| 快照 `captured_at` 晚于 `resolves_at + 2h` | VOID（视为数据缺失） |
| 快照 `captured_at` 早于 `resolves_at - 60s` | 拒绝结算，等重拍（不是 VOID） |
| 快照 `date` ≠ `resolves_at` 的 UTC 日期 | 拒绝结算（防止拿错日文件） |
| 链快照不是 finalized block | 拒绝结算 |
| 价格题规则日期不是「`resolves_at` 的前一天」 | 出题时直接拒绝 |

重试口径：采集器本身不睡眠重试；结算器用「快照时间窗」兜底——2 小时内可以换一份重拍快照（文件名加后缀，如 `2026-12-13-r1.json`）再结算，超过 2 小时按 VOID。重拍文件不覆盖旧文件，Resolution 记录实际使用的那份的 sha256。

---

## 4. 聚合与权重

三条公式各自独立，参数全部写进产物，任何人可复算。默认值如下（改参数必须改产物里的 `params`，否则 `verify` 对不上）。

### 4.1 共识（看板显示）

输入：该题所有 `valid=true` 且已 reveal 的提交，`stake` 来自提交时的链上快照。

```
median_stake = median({stake_i | stake_i > 0})
cap          = max(1.0, 3.0 * median_stake)          # 可选 --stake-cap 只收紧，不放宽
w_i          = min(stake_i, cap)
weighted_median = 按 p 升序累加 w_i，第一个 cum > W/2 的 p
                  （若 cum == W/2，取该 p 与下一个 p 的平均）
```

- 上限是**动态**的：`3 × 中位 stake`，最低 1 TAO。一个 stake 10000 TAO 的地址在 20 个 1 TAO 的地址中间，只拿到 3/23 的权重，中位数仍然是 0.30——单一大户不能把共识拖走（`tests/mechanism/test_aggregate.py::test_consensus_cap_stops_one_whale_from_owning_the_median`）。
- 同时公布：`median`、`mean`、`p25`、`p75`、`iqr`、`weighted_iqr`、`min`、`max`、`effective_n`（Kish 有效样本数）。不把加权中位数单独放出来当「共识」。
- 全部 stake 都是 0 时（testnet/演示的 bootstrap 矿工），退化为等权，并明确写 `stake_mode="unweighted"`，不假装有 stake 权重。

### 4.2 单题 Score.weight

契约要求每条 Score 有可复算的 `weight`。这里用的是**绝对上限 100 TAO** 的 stake 份额：

```
weight_i = min(stake_i, 100) / Σ_j min(stake_j, 100)
```

它与共识上限（动态 3× 中位）用途不同：`Score.weight` 表示「这条预测在该题里的表决份量」，共识上限表示「看板上的抗操纵上限」。两个上限都写进产物参数，不藏在代码里。

### 4.3 矿工时间衰减

对每个矿工，取所有已结算且非 VOID 的题（每题一条，重复提交只算最后一次）：

```
age_days_q   = max(0, (now - resolution.resolved_at) / 86400)
decay_q      = 0.5 ** (age_days_q / 30)          # 半衰期 30 天
decayed_score = Σ decay_q * score_q / Σ decay_q
decayed_brier = Σ decay_q * brier_q / Σ decay_q
eligible      = n_questions >= 5                  # 进榜门槛，产品口径 N=5
```

产物同时给 `mean_score` / `mean_brier`（不衰减）和 10 桶校准表，便于对照「衰减有没有改变结论」。

### 4.4 验证者权重（emission）

```
eff_stake_i = min(stake_i, 100)
stake_ref   = median({eff_stake_i | eff_stake_i > 0})
mult_i      = 1                                            若所有 eff_stake 都是 0
            = 0                                            若 eff_stake_i = 0 且别人有 stake
            = clip(sqrt(eff_stake_i / stake_ref), 0.5, 2.0)  其余
skill_i     = clip(decayed_score_i, 0, 1)
maturity_i  = min(1, n_questions_i / 5)                     # 1 题只给 20% 权重
raw_i       = skill_i * maturity_i * mult_i
（女巫簇折减，见 4.5）
w_i         = raw_i / Σ raw
```

- 校准分是主项，stake 只能把权重放大/缩小 0.5–2 倍，买不到好分数。
- 不到 5 题不是 0 权重，但 maturity 会线性压低；进榜（`eligible`）仍按 5 题。
- 全部 stake 为 0（testnet/bootstrap）时 `mult=1`，权重只由 skill × maturity 决定，输出 `all_stake_zero=true`。

参数默认值总表：

| 参数 | 默认 | 位置 |
|---|---|---|
| 共识上限倍数 | 3.0 × 中位 stake | `aggregate.DEFAULT_CONSENSUS_CAP_MULTIPLE` |
| 共识上限下限 | 1.0 TAO | `aggregate.DEFAULT_MIN_CAP_TAO` |
| Score.weight 上限 | 100 TAO | `scoring.DEFAULT_STAKE_CAP_TAO` |
| 衰减半衰期 | 30 天 | `aggregate.DEFAULT_HALFLIFE_DAYS` |
| 进榜/满成熟题数 | 5 | `aggregate.DEFAULT_MIN_QUESTIONS` |
| stake 指数 | 0.5 | `aggregate.DEFAULT_STAKE_EXPONENT` |
| stake 倍数区间 | [0.5, 2.0] | `aggregate.STAKE_MULT_FLOOR/CEILING` |
| 女巫簇判定 | 共同题 ≥5 且平均 |Δp| ≤0.01 | `aggregate.SYBIL_MIN_SHARED/TOLERANCE` |

复算：

```sh
PYTHONPATH=src python -m taotell.mechanism.cli consensus --question <id>
PYTHONPATH=src python -m taotell.mechanism.cli weights --min-questions 5 --halflife-days 30 \
  --stake-cap 100 --stake-exponent 0.5
```

输出的 `params` 就是本次计算实际使用的值；把 `params` 改掉再跑，结果必须不同，否则说明参数没生效。

### 4.5 女巫与多 hotkey

风险与缓解，按「真的能做什么」写：

| 风险 | 现状 | 缓解（已实现） | 局限 |
|---|---|---|---|
| 一个人注册多个 hotkey，分散 stake 绕过单 hotkey 上限 | 无法从机制层证明 hotkey 同主 | ① 预测相似度聚类：共同题 ≥5 且平均 \|Δp\| ≤0.01 的 hotkey 归为一簇，簇内 raw 权重总和压到「最强成员」的水平；② 每题 maturity 与最少题数；③ 注册成本（链上，非本线） | 只抓「行为相同」的簇；刻意给出不同概率的同主账号抓不到 |
| 单一大户 stake 操纵共识 | 已可复现 | 动态 3× 中位上限 + 公布 IQR/有效样本数 | 无法阻止大户分散到多个 hotkey，只能靠上面的簇折减 |
| 大户买 emission | 已可复现 | 权重以校准分为主，stake 倍数限制在 [0.5,2]；stake=0 且别人有 stake 时权重为 0 | 大量真实 stake 仍可以拿到 2× 上限 |
| 抄答案 | commit-reveal 保证截止前只看哈希 | 截止后 30 分钟窗口内 reveal，未 reveal 无效；理由哈希单独可查 | 相似度检测只在结算后，不能事前阻止 |
| 提交后改答案 | commit 不可改 | 重提必须 `--replace`，旧版本归档并写 `commit_superseded` | 需要运营方/看板展示版本历史 |
| 旧答案/stale | 每题写死截止与结算时刻 | `closes_at` / `resolves_at` 与快照 captured_at 双重校验 | 时钟由运营方节点决定，需 NTP |

链上 coldkey 归属（同主多 hotkey 的确定性证据）不在本线：需要 core 在 protocol 层把 `coldkey` 带进提交。若后续要加，属于接口变更，先写 `docs/decisions.md` 等 root 批。

---

## 5. 数据采集

一个文件一个 UTC 日期：`data/snapshots/<YYYY-MM-DD>.json`，写入后不可覆盖（重拍用后缀 `-r1`、`-live-HHMMSS`）。

```json
{
  "schema": 1,
  "date": "2026-12-05",
  "captured_at": "2026-12-05T22:48:07Z",
  "network": "mainnet",
  "chain": {
    "network": "mainnet",
    "endpoint": "wss://entrypoint-finney.opentensor.ai:443",
    "chain": "Bittensor",
    "block": 9658889,
    "block_hash": "0x46fc…",
    "finalized": true
  },
  "subnets": {
    "64": {
      "netuid": 64, "exists": true,
      "registered_miners": 256, "validators": 20,
      "emission_total": 295.20164632, "emission_total_rao": 295201646320,
      "top1_of_earning": 0.14158, "top1_emission_rao": 41794703597, "top1_uid": 252,
      "uid_count_permits": 256, "uid_count_emission": 256,
      "error": null
    }
  },
  "prices": {
    "TAO_USDT": {
      "exchange": "gateio", "pair": "TAO_USDT", "date": "2026-12-04",
      "open_time": 1796342400, "open_time_utc": "2026-12-04T00:00:00Z",
      "close": 143.4, "close_raw": "143.4",
      "window_closed": true,
      "raw": ["1796342400","4601129.15499000","143.4","178.35","131.07","175.91","28886.43900000","true"]
    }
  },
  "sha256": "sha256:4bea…"
}
```

- `sha256` 是「去掉 sha256 字段后的 canonical JSON（key 排序、无空格、UTF-8）」的哈希；读取时校验，任何字段被改都会失败。
- 链字段固定在一个 finalized block，避免四个字段跨块。
- 价格：Gate.io 现货日线 `interval=1d`，数组第 3 项是 `close`（`raw[2]`），第 8 项 `window_closed` 必须为 `true`；`date` 是 K 线 open time 的 UTC 日期。价格题规则日期 = `resolves_at` 的前一天（12/12 的日线在 12/13 00:00 收盘）。
- 端点：主网 `wss://entrypoint-finney.opentensor.ai:443`，测试网 `wss://test.finney.opentensor.ai:443`；两者用同一套 pallet 解码。taostats 不可用（本机实测超时），不引入。

采集命令（已实测）：

```sh
PYTHONPATH=src python -m taotell.mechanism.cli snapshot \
  --date 2026-12-05 --network mainnet \
  --netuids 42,130,129,34,11,18,64,22 \
  --pairs TAO_USDT,BTC_USDT --candle-date 2026-12-04
# data/snapshots/2026-12-05.json  sha256:4bea1f6c…afec3  block 9658889
```

字段验证（40 个格子，8 个 netuid × 5 个字段）：`validators ≤ registered_miners`、`uid_count_* == registered_miners`、`0 < top1 ≤ 1`、`emission_total` 与 rao 整数互算一致、`top1` 与 rao 分子分母互算一致；价格 K 线 `window_closed=true`、`close == raw[2]`、open time 是 UTC 零点。自动化在 `tests/mechanism/test_snapshot_file.py`。

---

## 6. 产物、哈希与日志

`data/` 布局（`docs/interfaces.md` §7 的超集；新增 `records/` 与重拍后缀文件）：

```
data/
  questions/<id>.json
  snapshots/<YYYY-MM-DD>[-suffix].json
  submissions/<id>/<hotkey>.json
  submissions/<id>/_history/<hotkey>/<commit>.json   # 被替换的旧 commit
  resolutions/<id>.json
  resolutions/_history/<id>.<sha>.json               # 被 supersede 的旧结算
  scores/<id>.json
  records/<id>.json
  journal.jsonl
```

- 每个 JSON 产物 = 契约字段（原样、在顶层）+ 一个 `sha256` 字段。`sha256` 覆盖「去掉该字段后的 canonical JSON」。`read_sealed` 校验后才返回。
- `journal.jsonl` 是哈希链：`{seq, at, event, question_id, data, prev_hash, hash}`，`hash = sha256(canonical({...去掉 hash}))`，`prev_hash` 串前一条；任何一行被改/断链，`verify` 与后续 append 都会拒绝。
- 事件：`question_created`、`committed`、`commit_superseded`、`revealed`、`reveal_timeout`、`resolved`、`scored`、`recorded`。
- `verify` 检查：产物哈希、commit 预像、reveal 时间窗、快照哈希与时间窗、observed/outcome 重算、Score 全表重算、权重和、record 与各产物哈希、日志链。

---

## 7. 实测证据（真实链 + 真实 Gate.io，无模拟）

2026-12-05 22:48–22:58 UTC，在 finney 主网跑了三道真实题（同一 netuid 64，阈值 300/290/280），全部走完
`question → commit → reveal → resolve → score → record → verify`，`verify` 全绿。

| 题 | closes_at | snapshot (sha256 / captured_at) | observed→outcome | resolution sha256 | record sha256 |
|---|---|---|---|---|---|
| `netu64-registered-miners-300p0-20261205` | 22:52:35Z | `2026-12-05-r1.json` / `d9e598f3…` / 22:53:27Z | 256 → 0 | `bb6d8092…` | `d953d3db…` |
| `netu64-registered-miners-290p0-20261205` | 22:55:06Z | `2026-12-05-live-2257.json` / `91d2851c…` / 22:55:55Z | 256 → 0 | `f9c26c45…` | `854eadd3…` |
| `netu64-registered-miners-280p0-20261205` | 22:57:29Z | `2026-12-05-live-225559.json` / `f5e99bbe…` / 22:58:11Z | 256 → 0 | `9749ac73…` | `0b27c6a4…` |

第三道题是 `cli loop` 全自动跑完的（真实等 90 秒到 close、等 130 秒到 resolve，真实拍快照），不是补录：

```sh
PYTHONPATH=src python -m taotell.mechanism.cli loop \
  --netuid 64 --field registered_miners --op ">=" --threshold 280 \
  --close-after 90 --resolve-after 130
# ok=true, verify.ok=true, record sha256:0b27c6a4…
```

预测者是 3 个 **bootstrap 身份**（`5D6faqxF…`、`5HPgJqkf…`、`5DXNMT6V…`），SS58 地址由公开种子派生，**没有钱包、没有 stake、不冒充外部矿工**；因此这三题的 `stake_mode="unweighted"`，`total_stake_tao=0`。带 stake 的加权路径由单元测试用显式 stake 值覆盖，不在演示数据里编 stake。

三道题的分数（真实计算）：

| p | outcome | brier | score | weight |
|---|---|---|---|---|
| 0.20 | 0 | 0.04 | 0.96 | 1/3 |
| 0.40 | 0 | 0.16 | 0.84 | 1/3 |
| 0.60 | 0 | 0.36 | 0.64 | 1/3 |

`cli weights` 在 3 题、3 个 hotkey 上输出：`all_stake_zero=true`、`min_questions=5`、三人 `eligible=false`（还不满 5 题）、权重 0.393 / 0.344 / 0.262——这是 maturity 与校准分的真实结果，不是写死的。

---

## 8. 与冻结契约的对照

字段名、单位、时区不变。以下是契约没写死、由本线确定的口径，根号需要知道：

1. **`resolution_source` 取值**：契约示例写的是 `"daily-scan"`，本线改用 `"chain-snapshot"`（链上题）与 `"gateio-candlestick"`（价格题），因为不再有每日扫描。字段名不变，值变更已记录在 `docs/decisions.md`（结算数据源）。
2. **价格题 `resolution_rule.date`**：是 K 线 open time 的 UTC 日期，等于 `resolves_at` 的前一天；出题时强校验。
3. **`reason_hash`**：`sha256(reason 的 UTF-8 字节)`，不是 canonical JSON。
4. **`nonce` 格式**：8–128 位字母数字，契约未规定；`reason` 不允许 `|`。
5. **重提**：契约「commit 后不可改」按「已写入的 commit 记录不可改」执行——重提生成新记录，旧记录归档保留；同一 hotkey 只有一条生效提交。
6. **`Score.weight` 上限 100 TAO**；共识上限是动态 3× 中位。两者用途不同，均写入产物参数。
7. **附加路径**：`data/records/`、`data/submissions/<id>/_history/`、`data/resolutions/_history/`、快照重拍后缀文件，均为追加，不改变契约里已有路径的含义。
8. **哈希**：所有 JSON 产物多一个 `sha256` 字段（未删改任何契约字段）；契约全局不变量「所有产物带 sha256」由此满足。

---

## 9. 怎么跑

```sh
# 只跑机制单测（不需要网络，不需要安装依赖，除了 pytest）
PYTHONPATH=src python -m pytest tests/mechanism -q

# 加上真实链 / Gate.io 的 live 测试（9 个）
TAOTELL_LIVE=1 PYTHONPATH=src python -m pytest tests/mechanism -q

# 复核 data/ 里已有的全部题目（真实快照 + 重算分数 + 日志链）
PYTHONPATH=src python -m taotell.mechanism.cli verify --all

# 看一题的全部产物与日志事件
PYTHONPATH=src python -m taotell.mechanism.cli show --question <id>
```

本机现状：`152 passed`（141 离线 + 11 live），三道 v1 题的 `--data data/archive/v1 verify --all` 全绿；v2 十题见 `docs/questions-v2.md`。

---

## 10. 已知局限

- `registered_miners` 含 validator UID，字段名比语义窄；展示层应写「注册 UID 数」或同时给 `validators`。
- `top1_of_earning` 是区块级瞬时占比，跨 tempo 会跳；题目阈值与快照时刻共同固定它，但不消除抖动。
- 女巫检测只看预测相似度，抓不到「同主但故意给不同概率」的多 hotkey；确定性方案需要链上 coldkey，属于接口变更。
- 价格只用一个交易所（Gate.io），符合「结算简单」的产品决定；单一交易所停盘/异常 → VOID，不做多源交叉。
- 30 分钟 reveal 窗口、2 小时快照重试窗、5 题进榜都是本项目自选阈值，不是外部标准。

---

## 11. v2 settlement selectors (for `docs/questions-v2.md`)

The v2 question registry (`data/questions/*.json`, validated by
`src/taotell/mechanism/questions_v2.py`) replaces the v1 field names with exact
Subtensor items and integer units. This section is the reference the v2
`formula` rule points at; it is separate from the v1 pipeline above, which is
still the implemented scorer.

All selectors are read at one pinned block (`chain_id` + `block_number` +
`block_hash`). Units are integers, round half up, no floats.

| selector | item | unit | definition |
|---|---|---|---|
| `SubnetworkN` threshold | `SubtensorModule::SubnetworkN[netuid]` | uids | registered UID count |
| `validator_permit_true_count` | `SubtensorModule::ValidatorPermit[netuid]` | uids | number of `true` in the `Vec<bool>` aligned with UIDs |
| `emission_sum_rao` | `SubtensorModule::Emission[netuid]` | rao | `sum(Vec<u64>)`, per-UID emission in rao |
| `incentive_top1_share_bp` | `SubtensorModule::Incentive[netuid]` | bp | `round_half_up(10000 * max(v) / sum(v))`, `v` is `Vec<u16>` |

Worked examples at mainnet block 9659014
(`data/baselines/mainnet/9659014.json`):

- `SubnetworkN[42] = 414`; `MaxAllowedUids[42] = 2500`.
- `ValidatorPermit[64]`: 20 `true` out of 256 permits.
- `Emission[22]`: sum `294_529_544_828` rao = 294.529544828 TAO.
- `Incentive[34]`: `max = 55704`, `sum = 65533`;
  `(2*55704*10000 + 65533) // (2*65533) = 8500` bp = 85.00%.
- Gate.io `TAO_USDT` candle opening 2026-12-04T00:00:00Z: close `143.4` →
  `14_340_000_000` price_e8.

`incentive_top1_share_bp` is a share, not an amount: the raw `Incentive` values
are u16 incentive scores, so they are never reported in rao. If `sum == 0` the
share is undefined and the question is VOID (`undefined_share`), never 0%.

Price questions settle on a closed Gate.io daily candle: `candle_open` is fixed
in the question, `must_be_closed = true`, the close is `raw[2]` of the candle
row, and an open candle is VOID, never a provisional close.

The v2 registry, baseline and settlement commands live in
`docs/questions-v2.md` §7.
