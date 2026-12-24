> [!WARNING]
> **LEGACY (First Mechanism — Superseded on 2026-12-19).** This script describes the retired hand-written wave tournament (7500 bp floor + Gate.io daily candles). The live subnet is the chain-native probability oracle documented in [README.md](../README.md) and [docs/oracle.md](oracle.md).

# Demo video script — 2 minutes, Chinese narration, English subtitles

Purpose: the HackQuest "Demo & Pitch Video Link" for the 2026 Bittensor Global
Hackathon. The narration is Chinese; the subtitle track is English (suggested
lines below, one per shot). Everything on screen must be the real product and the
real record store.

## Hard rules

1. **Record after the real settlement.** Wave 1 and wave 2 chain questions resolve
   2026-12-24T00:00Z and are finalized by 02:00Z with the 2-hour dispute window.
   The two price questions resolve 2026-12-25T00:05Z. Record on/after
   2026-12-24T02:00Z; if the price question is to appear as *settled*, record on/after
   2026-12-25T00:10Z. A sheet of "scheduled" questions with empty consensus is not a
   demo of settlement.
2. **No fixtures, no demo data, no staged output.** The board and question pages
   must be built from the official `data/` store, not `data/demo` and not
   `tests/product` fixtures. Before recording:
   ```bash
   uv run python scripts/build_site.py --data data --out web --now "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
   grep -rl "DEMO DATASET\|SYNTHETIC FIXTURE" web/ ; echo "banners above (must be none)"
   ```
   If a banner is visible in frame, the take is void.
3. **Real terminal only.** No typed-over output, no cut-and-paste of a nicer
   result, no mocked progress bars. If a command fails on camera, either keep the
   failure and explain it, or cut the take — never replace the output.
4. **No secrets, no personal paths.** Never show a mnemonic prompt, a wallet file,
   `/Users/<name>` or `.bittensor/wallets`. Prefer `$HOME`-relative paths; clear
   the shell scrollback before recording; close unrelated windows.
5. **Do not claim what the evidence does not say.** Collusion is a minimal exact-vector clone cap; statistical near-clone detection is *not implemented*
   and must be shown as a gap. v1 is operator-validator authoritative. Testnet
   only. No "guaranteed", "safe", "tradable", "profit".

## Pre-record checklist

- [ ] `uv run python -m taotell.cli verify --all --data docs/evidence/g2/data`
      prints `n_questions=6, ok=true`.
- [ ] `ls data/records | wc -l` is greater than zero and the board shows resolved
      questions with non-empty consensus percentages.
- [ ] `web/` rebuilt from `data` at the current UTC instant (command above), no
      demo/synthetic banner anywhere.
- [ ] `taotell serve --data data --web web --port 8080` is running locally; the
      browser window is 1280 px wide, zoom 100%, no bookmarks bar.
- [ ] Terminal font ≥ 16 pt, dark theme, scrollback cleared, only the recording
      directory visible.
- [ ] Second monitor off; notifications off; clock in the recording matches UTC.

## Shot list

| time | picture (real source) | 中文旁白 | English subtitle (suggested) | must be true |
|---|---|---|---|---|
| 0:00–0:08 | Board, top of page: hero line, the two wave lines, `Scheduled`/`Settled` stats, first rows. | 这是 TaoTell，一个跑在 Bittensor 上的预测子网。每一道题只收一个概率，到期用链上数据或交易所日线结算。 | This is TaoTell, a prediction subnet on Bittensor. One probability per question, settled at expiry against on-chain data or an exchange candle. | NetUID 674 badge visible; wave lines real; counts match `data/`. |
| 0:08–0:22 | Board, slow scroll through the twenty questions: categories, close times, consensus, status. | 二十道题分两波，每道题的来源、锚点、阈值和窗口在开题前就冻结，标题只是标题。 | Twenty questions in two waves. Source, anchor, threshold and window are frozen before a question opens. | 20 rows; statuses are `scheduled`/`resolved` as of the recording instant. |
| 0:22–0:38 | A **settled chain question** page: big consensus number, histogram, the four rules, timeline, settlement record (outcome, observed value, anchor block, snapshot sha256). | 打开一道已结算的题。共识是机制自己的中位数；下面是矿工分布、四条规则和时间线。结算记录里有锚点区块和快照哈希。 | Open a settled question: the mechanism's median, the forecast distribution, the four frozen rules, and the settlement record with its anchor block and snapshot hash. | Outcome and observed value come from `data/resolutions`; sha256 matches the snapshot file. |
| 0:38–0:50 | Track record page: calibration curve, Brier over time, hit rate by category, leaderboard with "not ranked" rows still below 5 questions. | 历史成绩页给出校准曲线、Brier 走势和分类命中率；不足五题的矿工只标 not ranked，不给排名。 | The track record page: calibration, Brier over time, hit rate by category. Miners under five questions stay "not ranked". | Curve is drawn from the real score records; no sample curve. |
| 0:50–1:05 | Terminal: bootstrap miner's real commit/reveal records. If a question is open at recording time, run the CLI live; otherwise show the signed records and say so. | 矿工不点网页，而是用命令行提交概率哈希，收盘后再揭示；没揭示就没有分数。 | Miners do not click a form: they commit a probability hash before close and reveal after it. No reveal, no score. | Commands and hashes are real; if replaying records, narration says it is the stored record. |
| 1:05–1:20 | Terminal: the finalized resolution and score records for that question, then `taotell verify --question <id>` recomputing the checks live. | 验证者先提出结算，等争议窗口结束才 finalize，然后逐题打分；任何人都能重算这些检查。 | The validator proposes a resolution, finalizes after the dispute window, then scores it. Anyone can re-run the checks. | `verify` output is live, `ok=true`; no fixture store. |
| 1:20–1:30 | Terminal: on-chain weights read for NetUID 674 (`Weights[674]` row), plus the weight report. | 权重按"衰减后分数超过 7500bp 无信息基线的部分 × 线性有效质押"计算，50/50 盲猜权重为 0，拆冷钱包不能增权，克隆同质预测按簇封顶，未分配权重烧给 UID 0。 | Weight = score above the 7500 bp no-information floor × linear effective stake: 50/50 earns zero, coldkey splitting cannot amplify weight, exact-vector clones share a cluster cap, and unallocated weight burns to UID 0. | Chain read is from the testnet endpoint; values match `docs/evidence/g2.md`. |
| 1:30–1:40 | Terminal: `verify --all` over the G2 store; then `docs/evidence/g1.md` / `g2.md` on screen. | G1 和 G2 的证据都提交在仓库里：注册、六道题 18 个分数、六份证据 join、链上权重揭示，全部可复算。 | G1 and G2 evidence ships with the repo: registration, six questions, 18 scores, six evidence joins, weights revealed. | `n_questions=6, ok=true`; G1/PASS rows visible. |
| 1:40–1:50 | How it works page, attack checks table: seven Pass, all marked simulated. | 七项攻击检查都跑了，七项通过；合谋是精确同质预测克隆簇封顶，统计近似检测仍未实现并写明。 | Seven attack checks ran; all seven pass. Collusion is a minimal exact-vector clone cap; statistical near-clone detection remains explicitly unimplemented. | Statuses read from `data/attacks/results.json`. |
| 1:50–1:57 | Price path: the settled price question if recording on/after 2026-12-25T00:10Z; otherwise `docs/evidence/price-live.md` with the word "rehearsal" on screen. | 价格题用 Gate.io 已收盘的日线结算；如果录制时价格题还没结算，就展示价格结算的 live rehearsal，并说明它没有 submissions。 | Price questions settle on a closed Gate.io daily candle. If it has not settled yet, this is the live settlement rehearsal, with no submissions. | Either a real settled price question, or the rehearsal labelled as such. |
| 1:57–2:00 | Board again, end on the NetUID badge and the repository URL. | 代码、题目和全部证据都在 GitHub 上，测试网 NetUID 674。 | Code, questions and every piece of evidence are on GitHub; testnet NetUID 674. | URL and NetUID readable; nothing else claimed. |

## 中文旁白全文（可直接照读）

> 这是 TaoTell，一个跑在 Bittensor 上的预测子网。每一道题只收一个概率，到期用链上数据或交易所日线结算。
>
> 二十道题分两波，每道题的来源、锚点、阈值和窗口在开题前就冻结，标题只是标题。
>
> 打开一道已结算的题。共识是机制自己的中位数；下面是矿工分布、四条规则和时间线。结算记录里有锚点区块和快照哈希。
>
> 历史成绩页给出校准曲线、Brier 走势和分类命中率；不足五题的矿工只标 not ranked，不给排名。
>
> 矿工不点网页，而是用命令行提交概率哈希，收盘后再揭示；没揭示就没有分数。
>
> 验证者先提出结算，等争议窗口结束才 finalize，然后逐题打分；任何人都能重算这些检查。
>
> 权重按"衰减后分数超过 7500bp 无信息基线的部分 × 线性有效质押"计算，50/50 盲猜权重为 0，拆冷钱包不能增权，克隆同质预测按簇封顶，未分配权重烧给 UID 0。
>
> G1 和 G2 的证据都提交在仓库里：注册、六道题 18 个分数、六份证据 join、链上权重揭示，全部可复算。
>
> 七项攻击检查都跑了，六项通过；合谋防御 v1 没有实现，页面直接标出来，不写成通过。
>
> 价格题用 Gate.io 已收盘的日线结算；如果录制时价格题还没结算，就展示价格结算的 live rehearsal，并说明它没有 submissions。
>
> 代码、题目和全部证据都在 GitHub 上，测试网 NetUID 674。

## Commands used on camera (copy from here, do not improvise)

```bash
# serve the real build
uv run python -m taotell.cli serve --data data --web web --port 8080

# miner status and the signed records of one wave question
uv run python -m taotell.cli miner status --data data --hotkey <miner-ss58>
jq -r '.type, .miner_hotkey, .created_at' "data/records/<question-id>/"*.json | head

# recompute one question's checks (live)
uv run python -m taotell.cli verify --question <question-id> --data data

# on-chain weights for NetUID 674
uv run python scripts/g1/06-verify-weights.py --network test --netuid 674 \
  --validator-hotkey <validator-ss58> --expect-revealed

# G2 evidence, live
uv run python -m taotell.cli verify --all --data docs/evidence/g2/data
```

If a question is still open when recording, the commit/reveal shot may run the
real CLI (`taotell miner commit` / `taotell miner reveal`) instead of replaying
records; if nothing is open, replay the stored records and **say** that is what is
being shown.

## Post-record checklist

- [ ] Every number on screen is reproducible from `data/` or `docs/evidence/`.
- [ ] No `DEMO DATASET` / `SYNTHETIC FIXTURE` banner appears in any frame.
- [ ] No mnemonic prompt, wallet path, personal path or hostname is visible.
- [ ] Subtitles match the narration; "not implemented", "rehearsal" and
      "testnet" are not softened.
- [ ] Export 1080p, H.264, ≤ 2:00, audio normalised; upload to the agreed host and
      hand the URL to the maintainer (the submission form is kept outside this
      repository).
