# TaoTell 黑客松演示视频拍摄总手册（2分20秒 · 中文旁白 + 英文字幕）

> **用途：** 2026 Bittensor Global Hackathon（HackQuest `Demo & Pitch Video Link`）
> **成品规格：** `1920×1080`（1080p）· `60fps` · H.264 MP4 · 时长 **2:15–2:30**（含 2:00 紧凑剪辑标记）
> **配音策略：** **自然流畅的中文口播 + 精准专业英文字幕**（兼顾表达感染力与国际评委阅读体验）
> **线上演示地址：** `https://taotell-site.vercel.app`（全站均为浅长虹白毛玻璃统一视觉，直接使用生产环境实拍）

---

## 一、录前 60 秒自检清单（必过项）

- [ ] **浏览器环境**：Chrome / Arc 全屏或 `1440×900` / `1920×1080` 干净无痕窗口，缩放 **100%**，隐藏书签栏与无关扩展插件。
- [ ] **提前开好 3 个标签页（按演示顺序）**：
  1. Tab 1: `https://taotell-site.vercel.app/`（首页，确保已滚动回顶部）
  2. Tab 2: `https://t.me/taotell_live`（或用网页版预览，展示真实每 6 小时推送的实盘播报与 Logo 头像）
  3. Tab 3（可选终端窗口）: 字体 ≥ 16pt、深色终端、已执行 `clear`，提示符不暴露真实用户名或 `.bittensor/wallets` 路径。
- [ ] **实盘状态确认**：打开首页确认顶部显示 `NetUID 674 · Round 54+ Live`、首页卡片显示 `20,140+ Qs`、`454 / 454` 双验证者一致性与实时概率曲线。
- [ ] **隐私与勿扰**：关闭微信/飞书/系统通知，开启 macOS「勿扰模式」，不展示任何助记词、私钥或本地绝对路径。

---

## 二、逐秒分镜与双语脚本（8 镜 · 共 2:20）

| 时间 | 画面与鼠标操作（实拍） | 中文旁白（口播） | English Subtitle（英文字幕） | 屏幕必现证据 |
| :--- | :--- | :--- | :--- | :--- |
| **0:00–0:16**<br>第 1 镜<br>痛点与首页亮相 | 停留 `taotell-site.vercel.app` 首页 Hero 3 秒，随后平滑下滚到 **Section 1**；用鼠标在右侧 **Probability Explorer** 蓝白概率密度曲线上左右轻扫，让 `P(≥ … τ)` 实时变化，点选 `SN8` 切换子网。 | dTAO 上线后，Bittensor 每个子网都有独立代币和排放，但现有浏览器只能看历史行情，没有人对明天的价格和退网风险给出可审计的概率。这就是 **TaoTell**——跑在 Bittensor 测试网 **NetUID 674** 上的链原生概率预言机。每 6 小时，矿工对头部 16 个子网密封 400 道波动率缩放预测题，任何人都可以实时查询并复算。 | Since dTAO, every Bittensor subnet has its own token and emission — yet explorers only show the past. Meet **TaoTell**: a chain-native probability oracle live on **NetUID 674**. Every 6 hours, miners seal 400 volatility-scaled forecasts across Bittensor's top 16 subnets — calibrated, queryable, and publicly verifiable. | `NetUID 674 Live`、`+6.70% Verified`、`20,140+ Qs`、实时概率密度曲线随鼠标平滑变化 |
| **0:16–0:38**<br>第 2 镜<br>产品矩阵与 Agent 生态 | 下滚到 **Section 2（Four Live Surfaces）** 扫过 4 张浅长虹卡片；在右上 **API & 6-Tool MCP** 卡片点一下 **`▷ Replay`** 出现 `200 OK`，并点切 `Claude Code` / `Cursor`；随后点击左上 **`Open Risk Radar`** 进入 `/app/radar`，顺带切到 Tab 2 亮 3 秒 **`@taotell_live`** 频道实盘推送。 | 交易员、子网主和 AI Agent 可以零 API Key 直接消费这些概率：在 Web 端看全量预测榜和自然语言 Ask；通过 **dTAO 风险雷达** 和全自动 Telegram 频道 **`@taotell_live`** 接收 24 小时退网下行预警；也可以一行命令接入我们的 **6 工具远程 MCP Server**，让 Claude Code、Codex、Cursor 或 Gemini 直接调用实盘概率。 | Traders, subnet owners, and AI agents consume TaoTell with zero API key: our Forecasts Board and natural-language Ask, our **dTAO Risk Radar** with automated 6-hour alerts on **`@taotell_live`**, a zero-key REST API, and a **6-tool remote MCP server** for Claude Code, Codex, Cursor, and Gemini. | `200 OK` 实测响应、6 大 Agent 官方图标、`/app/radar` 实时预警、`@taotell_live` 真实轮次播报 |
| **0:38–1:04**<br>第 3 镜<br>核心机制：边际贡献与自动销毁 | 点击顶部导航 **`Evidence`** 进入 `/evidence`。停在 **Stage 01（Burn River & Waterfall）**，让动画连续播过全部 53+ 实盘轮次，鼠标指向右侧瀑布表中 **`jitter 0.0%`** 和底部 **`UID 0 burn 33.0%`**。 | 为什么这必须是一个去中心化子网，而不是中心化模型 API？因为我们用数学彻底锁死了“搭便车”和“抄答案”。在实时证据室第一阶段可以看到 53 个实盘周期的完整演化：矿工只有真正降低全网剩余 Brier 误差才能拿权重；全网技能不足 10% 时，未赚取的排放会自动**销毁到 UID 0**——目前实盘技能 `+6.7%`，自动销毁 `33%`。而抄袭榜首再加 1% 噪声的攻击者 `jitter`，哪怕过了门槛，实得权重依然是 **0.00%**。 | Why a subnet instead of a centralized API? Because honest forecasting is enforced by math. Watch all 53 live epochs play out: miners earn weight strictly for **marginal Brier error removed** in a sequential walk, and unearned emission **burns automatically to UID 0** — currently 33% burned at +6.7% live skill. Even when copycat `jitter` clears the gate, its residual credit is **0.00%**. | 53 轮自动播放曲线、`33%` 销毁条、`jitter → 0.0%` |
| **1:04–1:24**<br>第 4 镜<br>drand 时间锁加密与反重放 | 下滚到 **Stage 02（400-Cell drand Decryptor）**，先看发光蓝色光标自动巡检 `trend` 的 400 格真实解码概率矩阵，再点击 **`replay · UID 10`** 触发 **`REJECTED · OWNER MISMATCH`** 拦截画面。 | 所有矿工都无需连接验证者服务器：把 400 道题打包成 690 字节的 **drand 时间锁密文**直接写进链上，收盘后由 drand 公共信标自动统一解锁。一旦有人像 UID 10 这样从链上直接照抄榜首密文重放，解密时校验内置公钥就会当场拦截拒收。 | Zero validator inbox: miners commit all 400 forecasts in a 690-byte **drand-timelocked** sheet on chain, unlocked automatically after close. When UID 10 replays the top miner's ciphertext, the embedded owner key fails on reveal and the copy is rejected instantly. | 400 格解码矩阵 + 蓝光光标、`replay · UID 10` 的 `OWNER MISMATCH` 拒收提示 |
| **1:24–1:42**<br>第 5 镜<br>19 项攻击实验室、外部节点与停摆自愈 | 下滚到 **Stage 03（Attack Arena）** 展示传统规则泄露 `93.2%` vs TaoTell `0%` 以及右侧 **7 个实盘攻击者全 0.00%** + **`19/19 PASS`**；接着下滚到 **Stage 04** 扫过实盘校准曲线、两位外部 Windows 节点卡片与 `2026-12-30` Finney 停摆自愈时间轴。 | 在传统按比例打分下，40 个加噪女巫会偷走 93.2% 的排放；在 TaoTell，19 项攻击实验室全部通过，测试网上 7 个实盘声明攻击者收益全部归零。同时，两位零 GPU 的外部独立 Windows 矿工已经成功接入并跑出正技能；去年 12 月 30 日 Finney 主网停摆时，验证者零人工干预自动完成恢复，零脏数据。 | Under naive proportional scoring, 40 jittered Sybils steal 93.2% of emission. Under TaoTell, all **19/19 attack-lab suites pass** and all 7 live testnet adversaries earn **0.00%**. Independent zero-GPU Windows miners are already live with positive skill, and when Finney halted on Dec 30, validators auto-recovered with zero corrupted sheets. | `93.2%` vs `0%`、`19/19 PASS`、7 实盘攻击者 `0.00%`、`ext-regime +15.32%`、`ext-generalist +4.01%` |
| **1:42–2:04**<br>第 6 镜<br>高潮：浏览器端零信任真复算 + 454/454 一致性 | 下滚到 **Stage 05**，**立刻点击左侧 `▶ Verify Epoch` 按钮**（利用浏览器下载并哈希 260+ 原始文件的 10–15 秒间隙，用鼠标顺势指向 `454 / 454 Canonical Files Identical` 和右侧 **Chain 945 蓝图**），待左侧跳出绿字 **`✓ IDENTICAL · 0 bp diff`** 时停顿 2 秒给特写！ | 更关键的是，你不需要信任我们的任何界面。独立从零部署的第二台验证者 `oracle-s2` 与主验证者实现了 **454 / 454 份文件逐字节完全一致**。现在点击这里的 **Verify Epoch**，浏览器正用 TypeScript 引擎实时拉取全部公开原始包、逐文件校验 SHA-256 并重算链上权重——看，**`IDENTICAL · 0 bp diff`**，分毫不差。 | Better yet, you never have to trust our UI. An independent clean-checkout validator matches **454 / 454 files byte-for-byte**. Click **Verify Epoch** right here: our browser TypeScript engine downloads every raw public file, verifies SHA-256 digests, and recomputes the exact u16 weights locally — **`IDENTICAL · 0 bp diff`**. | `454 / 454`、`different: 0`、现场跑出的 `✓ IDENTICAL · 0 bp diff` |
| **2:04–2:15**<br>第 7 镜<br>Chain 945 商业闭环与 Deck | 聚焦 Stage 05 右侧 **Subtensor EVM Chain 945** 流动蓝图（`50% Burn / 30% Miner / 20% Treasury`），随后点击顶部导航 **`Deck`** 快速滑过 10 页交互式商业计划书首页与经济模型页。 | 公共概率永久免费，用来沉淀公信力；商业变现已经部署在 **Subtensor EVM Chain 945** 上——子网主和协议可直接通过智能合约定制专属预测族，TAO 费用原子级拆分 **50% 销毁、30% 奖励矿工、20% 进入国库**，完整商业计划书也可以在官网 `/deck` 一键在线浏览和下载 PDF。 | Public probabilities stay free forever as our track record. Monetization is live on **Subtensor EVM Chain 945**: sponsors commission custom forecast families with atomic **50% burn, 30% miner, and 20% treasury** splits — full economics live in our interactive `/deck`. | Chain 945 `0xfd48…C6ae8` 流动分账图、`/deck` 交互页与 PDF 下载按钮 |
| **2:15–2:20**<br>第 8 镜<br>收尾定格 | 切回首页 Hero 或停在 `/deck` 第 10 页收尾卡片（清晰展示官网链接、GitHub、NetUID 674 与 `@taotell_live`）。 | TaoTell 现已在 Bittensor 测试网 NetUID 674 持续运行，Apache-2.0 全开源，欢迎点开链接亲自验证。谢谢！ | TaoTell is live today on Bittensor Testnet NetUID 674, Apache-2.0 open source — open the portal and verify every claim in one click. Thank you! | `taotell-site.vercel.app`、`github.com/yu7dan/taotell`、`NetUID 674` |

---

## 三、完整中文口播提词稿（直接照读 · 约 2 分 18 秒）

> dTAO 上线后，Bittensor 每个子网都有了独立的代币、流动性池和排放，但现有的浏览器只能告诉你昨天发生了什么，没有人对明天的价格和退网风险给出可审计的概率。
>
> 这就是 **TaoTell**——一个运行在 Bittensor 测试网 **NetUID 674** 上的链原生概率预言机。每六个小时，独立矿工对头部 16 个子网密封 400 道波动率缩放预测题，产出经过校准、任何人都能实时查询和复算的概率分布。
>
> 交易员、子网主和 AI Agent 可以零 API Key 直接消费这些信号：在 Web 端查看全量预测榜与自然语言 Ask；通过 **dTAO 风险雷达** 和全自动 Telegram 频道 **`@taotell_live`** 接收 24 小时退网下行预警；也可以一行命令接入我们的 **6 工具远程 MCP Server**，让 Claude Code、Codex、Cursor 或 Gemini 直接调用实时概率。
>
> 为什么它必须是一个去中心化子网，而不是中心化模型 API？因为我们用数学彻底锁死了搭便车和抄答案。点进实时证据室，第一阶段完整记录了全部 53 个实盘周期：矿工按顺序只为**边际降低的 Brier 误差**拿权重，全网技能低于 10% 时，未赚取的排放会自动**销毁给 UID 0**——当前实盘技能 `+6.7%`，自动销毁 `33%`。而抄袭榜首并加 1% 噪声的攻击者 `jitter`，哪怕过了统计门槛，实得权重依然是 **0.00%**。
>
> 更进一步，矿工无需连接任何验证者服务器：把 400 道题打包成 690 字节的 **drand 时间锁密文**写上链，收盘后由 drand 信标自动统一解锁。一旦有人像 UID 10 这样从链上直接照抄榜首密文重放，解密时校验内置公钥就会当场拦截拒收。
>
> 在传统按比例打分规则下，40 个加噪女巫会偷走 93.2% 的排放；在 TaoTell，19 项攻击实验室全部通过，测试网上 7 个实盘攻击者收益全部归零。同时，两位零 GPU 的外部独立 Windows 矿工已经成功接入并跑出正技能；12 月 30 日 Finney 主网停摆时，验证者零人工干预自动恢复，零脏数据。
>
> 最重要的是，你不需要信任我们的界面。独立从零部署的第二台验证者 `oracle-s2` 与主验证者实现了 **454 份文件逐字节零差异**。点击这里的 **Verify Epoch**，浏览器正用 TypeScript 引擎实时拉取全部公开原始文件、校验哈希并重算链上权重——看，**`IDENTICAL · 0 bp diff`**，分毫不差。
>
> 公共概率永久免费，用来沉淀公信力；商业化闭环已经部署在 **Subtensor EVM Chain 945** 上——子网主和协议可直接通过合约定制专属预测族，TAO 费用原子级拆分 **50% 销毁、30% 奖励矿工、20% 进入国库**，完整商业计划书也可以在官网 `/deck` 在线浏览和下载。
>
> TaoTell 现已在 Bittensor 测试网 NetUID 674 持续运行，Apache-2.0 全开源，欢迎点开链接一键验证。谢谢！

---

## 四、可选：录屏附带 10 秒硬核终端镜头（加分项）

如果你希望在最后或 Q&A 穿插 1 个真实终端画面，直接复制下面两条命令即可（零本地隐私路径）：

```bash
# 1. 零密钥实时概率插值查询（现场返回最新轮次 JSON）
curl -s "https://taotell-site.vercel.app/api/forecast?netuid=64&metric=moving_price&horizon=24h&at_or_above=0.056" | jq '{question,probability,reference,note}'

# 2. 一键跑完 19 项攻击实验室对比（现场打印 PASS 与 93.2% vs 0% 对比）
uv run taotell prove-mechanism --compare
```

---

## 五、剪辑与提交前终检表

- [ ] 全片时长控制在 **2:15–2:30** 内（若比赛方严格限制 ≤ 2:00，可将第 2 镜只展示卡片+`@taotell_live`，并将第 6 镜点击 `Verify Epoch` 提前到讲完第 5 镜瞬间触发，即可压缩至 **1:58**）。
- [ ] 全片分辨率 `1920×1080`、H.264 MP4、人声响度标准化（`-14 LUFS`）、英文字幕居中偏下、背景半透明黑底确保浅色界面上清晰可读。
- [ ] 所有画面均来自 `https://taotell-site.vercel.app` 生产站点，无本地 `127.0.0.1`、无个人路径、无钱包助记词。
- [ ] 画面中清晰出现：**`NetUID 674`**、**`+6.7%` 实盘技能与 `33%` 销毁**、**`replay` 拒收**、**`19/19 PASS`**、**`✓ IDENTICAL · 0 bp diff`**、**Chain 945 `50/30/20`** 与 **GitHub 链接**。
