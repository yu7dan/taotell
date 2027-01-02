<div align="center">
  <br>
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.png">
    <img src="docs/assets/logo-light.png" width="168" alt="TaoTell: a forecast curve inside its envelope, converging to a single point">
  </picture>

  <h1>TaoTell</h1>
  <p><strong>Tomorrow’s Bittensor, priced in calibrated probabilities.</strong><br>
  A chain-native probability oracle subnet where miners seal forecasts on chain, Subtensor resolves every outcome, and emission pays strictly for marginal error removed.</p>

  <p>
    <a href="https://taotell-site.vercel.app"><img alt="Live Portal" src="https://img.shields.io/badge/Portal-Live%20App-0a0d12?style=for-the-badge&logo=vercel&logoColor=white"></a>
    <a href="https://taotell-site.vercel.app/evidence"><img alt="Evidence Room" src="https://img.shields.io/badge/Evidence%20Room-Live%20Proofs-35d08a?style=for-the-badge&logo=checkmarx&logoColor=white"></a>
    <a href="https://t.me/taotell_live"><img alt="Telegram Live Channel" src="https://img.shields.io/badge/Live%20Alerts-@taotell__live-26A5E4?style=for-the-badge&logo=telegram&logoColor=white"></a>
    <a href="https://t.me/taotell_radar_bot"><img alt="Telegram Bot" src="https://img.shields.io/badge/Bot-@taotell__radar__bot-1a87bf?style=for-the-badge&logo=telegram&logoColor=white"></a>
    <a href="https://taotell-site.vercel.app/deck"><img alt="Pitch Deck" src="https://img.shields.io/badge/Pitch%20Deck-10%20Slides%20Live-4f9dff?style=for-the-badge&logo=slides&logoColor=white"></a>
  </p>

  <p>
    <a href="https://github.com/yu7dan/taotell/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/yu7dan/taotell/actions/workflows/ci.yml/badge.svg"></a>
    <img alt="Testnet NetUID 674" src="https://img.shields.io/badge/Bittensor%20Testnet-NetUID%20674-338ced?style=flat-square">
    <img alt="Live Skill" src="https://img.shields.io/badge/Live%20Skill-%2B6.70%25%20%C2%B7%2033%25%20Burn-35d08a?style=flat-square">
    <img alt="Chain 945 EVM" src="https://img.shields.io/badge/Subtensor%20EVM-Chain%20945%20Live-8fc1ff?style=flat-square">
    <img alt="Attack Lab" src="https://img.shields.io/badge/Attack%20Lab-19%2F19%20PASS-35d08a?style=flat-square">
    <img alt="MCP Tools" src="https://img.shields.io/badge/MCP%20Server-6%20Tools%20%C2%B7%20No%20Key-4f9dff?style=flat-square">
    <img alt="License: Apache 2.0" src="https://img.shields.io/badge/License-Apache--2.0-555?style=flat-square">
  </p>

  <p>
    <a href="https://taotell-site.vercel.app"><strong>Portal</strong></a> ·
    <a href="https://taotell-site.vercel.app/evidence"><strong>Evidence Room</strong></a> ·
    <a href="https://taotell-site.vercel.app/deck"><strong>Pitch Deck</strong></a> ·
    <a href="https://taotell-site.vercel.app/app/radar">dTAO Radar</a> ·
    <a href="https://taotell-site.vercel.app/app/ask">Ask (NL Oracle)</a> ·
    <a href="https://taotell-site.vercel.app/app/simulator">Attack Simulator</a> ·
    <a href="https://taotell-site.vercel.app/app/verify">Verify in Browser</a> ·
    <a href="https://taotell-site.vercel.app/docs/mcp-server">MCP Server</a> ·
    <a href="https://t.me/taotell_live">@taotell_live</a>
  </p>
</div>

<p align="center">
  <a href="https://taotell-site.vercel.app">
    <img src="docs/assets/site-hero.png" alt="TaoTell live portal: fluted-glass Bittensor probability infrastructure homepage with live NetUID 674 status, Mainnet block pin, and 6 AI agent MCP tools" width="100%">
  </a>
</p>

---

### Live Snapshot · 2026 Bittensor Global Hackathon (Track 1)

| Live Season (`NetUID 674`) | Post-Gate Oracle Skill | Adversarial Resilience | On-Chain Commercialization |
| :---: | :---: | :---: | :---: |
| **55 Rounds · 21,900 Questions**<br><sub>20,540 resolved · 54 batches · 267 evidence files</sub> | **`+6.70%` Error Removed**<br><sub>`32.98%` burned · live weights `8794702-0006`</sub> | **`19 / 19` Attacks Neutralized**<br><sub>Live `jitter` copy paid **`0.00%`** weight</sub> | **Chain 945 Live EVM**<br><sub>`0xfd48…6ae8` · atomic 50 / 30 / 20 split</sub> |

Every six hours, TaoTell pins a **Bittensor mainnet** block and generates **400 yes-or-no questions** across the **16 highest-emission subnets**: will a subnet’s *moving price*, *spot price*, *emission*, or *TAO reserve* be at or above a volatility-scaled level 6h or 24h later? Miners pack all 400 probabilities into **441 bytes**, drand-timelock them on **NetUID 674**, and the chain resolves every outcome by direct storage read — producing a calibrated, publicly recomputable probability oracle consumable via **Web, REST API, MCP (6 AI-agent tools), and Telegram**.

> Built from scratch during the 2026 Bittensor Global Hackathon (first commit `2026-12-06`).

---

## Product Surfaces

Every card below is an animated live capture from [`taotell-site.vercel.app`](https://taotell-site.vercel.app) showing the full user, developer, and miner journey — click any card to open it live.

<table>
  <tr>
    <td width="50%" valign="top">
      <a href="https://taotell-site.vercel.app/#intro">
        <picture>
          <source srcset="docs/assets/readme-features/probability-explorer.webp" type="image/webp">
          <img src="docs/assets/readme-features/probability-explorer.poster.jpg" alt="TaoTell interactive dual-curve probability density explorer cycling across Bittensor's top subnets" width="100%">
        </picture>
      </a>
      <p align="center"><strong>1 · Interactive Probability Explorer</strong><br>
      <sub>Scrub any 24h price threshold across Bittensor’s largest subnets to compare TaoTell’s calibrated density curve against the public reference baseline in real time.</sub><br>
      <a href="https://taotell-site.vercel.app/#intro">Explore Live Curve →</a> · <a href="https://taotell-site.vercel.app/app/forecasts">All 16 Subnets →</a></p>
    </td>
    <td width="50%" valign="top">
      <a href="https://taotell-site.vercel.app/evidence">
        <picture>
          <source srcset="docs/assets/readme-features/evidence-room.webp" type="image/webp">
          <img src="docs/assets/readme-features/evidence-room.poster.jpg" alt="TaoTell Live Evidence Room: auto-playing Burn River and Sequential Scoring Walk across all 52 live epochs" width="100%">
        </picture>
      </a>
      <p align="center"><strong>2 · Live 5-Stage Evidence Room</strong><br>
      <sub>Auto-playing Burn River across all live epochs, 395-cell drand decryptor, 19/19 attack arena, external Windows nodes, Finney halt recovery, and real browser <code>0 bp</code> verification.</sub><br>
      <a href="https://taotell-site.vercel.app/evidence">Open Evidence Room →</a></p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="https://taotell-site.vercel.app/app/forecasts">
        <picture>
          <source srcset="docs/assets/readme-features/forecasts.webp" type="image/webp">
          <img src="docs/assets/readme-features/forecasts.poster.jpg" alt="Forecasts Board: 16 subnets ranked by emission with expandable 5-family probability ladder curves" width="100%">
        </picture>
      </a>
      <p align="center"><strong>3 · Forecasts Board</strong><br>
      <sub>Browse all 16 covered subnets, sort by emission or oracle disagreement, and expand any row to inspect all five volatility-scaled probability curves.</sub><br>
      <a href="https://taotell-site.vercel.app/app/forecasts">Open Forecasts →</a></p>
    </td>
    <td width="50%" valign="top">
      <a href="https://taotell-site.vercel.app/app/ask">
        <picture>
          <source srcset="docs/assets/readme-features/ask.webp" type="image/webp">
          <img src="docs/assets/readme-features/ask.poster.jpg" alt="Natural-language Ask Oracle workbench synced live to the 3-column threshold dashboard" width="100%">
        </picture>
      </a>
      <p align="center"><strong>4 · Natural-Language Ask Workbench</strong><br>
      <sub>Ask in plain English or Chinese (forecast interpolation, risk ranking, 2-subnet compare) — deterministic zero-LLM answers synced live to the 5-rung ladder &amp; code panel.</sub><br>
      <a href="https://taotell-site.vercel.app/app/ask">Try Ask →</a></p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="https://taotell-site.vercel.app/app/radar">
        <picture>
          <source srcset="docs/assets/readme-features/radar.webp" type="image/webp">
          <img src="docs/assets/readme-features/radar.poster.jpg" alt="dTAO Risk Radar: 24h moving-price downside watch, emission yield shifts, pool reserve flows, and Telegram/Discord bots" width="100%">
        </picture>
      </a>
      <p align="center"><strong>5 · dTAO Risk Radar &amp; Alert Bots</strong><br>
      <sub>24h deregistration downside watch for subnet owners, yield &amp; liquidity shifts for stakers, automated 6h broadcasts on <a href="https://t.me/taotell_live">@taotell_live</a>, plus <a href="https://t.me/taotell_radar_bot">@taotell_radar_bot</a> &amp; Discord webhooks.</sub><br>
      <a href="https://taotell-site.vercel.app/app/radar">Open Radar →</a> · <a href="https://t.me/taotell_live">@taotell_live →</a> · <a href="https://t.me/taotell_radar_bot">Bot →</a></p>
    </td>
    <td width="50%" valign="top">
      <a href="https://taotell-site.vercel.app/docs/mcp-server">
        <picture>
          <source srcset="docs/assets/readme-features/mcp-api.webp" type="image/webp">
          <img src="docs/assets/readme-features/mcp-api.poster.jpg" alt="Zero-key REST HTTP API and 6-tool remote MCP server across Claude Code, Codex, Cursor, Claude Desktop, Windsurf, and Gemini CLI" width="100%">
        </picture>
      </a>
      <p align="center"><strong>6 · Connect MCP (6 AI Agents) &amp; REST API</strong><br>
      <sub>Attach 6 oracle tools to Claude Code, Codex, Cursor, Claude Desktop, Windsurf, or Gemini CLI in one command — or query zero-key REST JSON directly.</sub><br>
      <a href="https://taotell-site.vercel.app/docs/mcp-server">MCP Docs →</a> · <a href="https://taotell-site.vercel.app/docs/http-api">HTTP API →</a></p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="https://taotell-site.vercel.app/app/miners">
        <picture>
          <source srcset="docs/assets/readme-features/mine-stake.webp" type="image/webp">
          <img src="docs/assets/readme-features/mine-stake.poster.jpg" alt="Live NetUID 674 miners leaderboard, weight explanations, and 3-step miner quickstart to register, backtest, and seal 441-byte sheets" width="100%">
        </picture>
      </a>
      <p align="center"><strong>7 · Mine, Stake &amp; Seal Forecasts</strong><br>
      <sub>Zero stake at risk, zero GPU, zero open ports: inspect live NetUID 674 weights and run your own strategy via <code>taotell oracle miner</code> in 3 steps.</sub><br>
      <a href="https://taotell-site.vercel.app/app/miners">Live Miners →</a> · <a href="https://taotell-site.vercel.app/docs/quickstart-mine">Miner Quickstart →</a></p>
    </td>
    <td width="50%" valign="top">
      <a href="https://taotell-site.vercel.app/app/simulator">
        <picture>
          <source srcset="docs/assets/readme-features/scoring-attacks.webp" type="image/webp">
          <img src="docs/assets/readme-features/scoring-attacks.poster.jpg" alt="Interactive Attack Defense Simulator comparing Score above a floor, Gate then share by skill, and TaoTell against 60 Sybils and leader copies" width="100%">
        </picture>
      </a>
      <p align="center"><strong>8 · Attack Defense Simulator</strong><br>
      <sub>Inject 10–60 Sybil clones, ±3–10% jitter, or leader copies in real time — watch naive rules leak 85–93% while <strong>TaoTell pays the copycat 0.0%</strong>.</sub><br>
      <a href="https://taotell-site.vercel.app/app/simulator">Attack Simulator →</a> · <a href="https://taotell-site.vercel.app/evidence#stage3">Attack Arena →</a></p>
    </td>
  </tr>
  <tr>
    <td width="50%" valign="top">
      <a href="https://taotell-site.vercel.app/app/verify">
        <picture>
          <source srcset="docs/assets/readme-features/verify.webp" type="image/webp">
          <img src="docs/assets/readme-features/verify.poster.jpg" alt="Zero-trust in-browser byte-for-byte epoch verification matching Python validator weights" width="100%">
        </picture>
      </a>
      <p align="center"><strong>9 · Zero-Trust In-Browser Verification</strong><br>
      <sub>TypeScript port of the integer scoring core fetches public bundle files, checks every SHA-256 digest, and reproduces weights byte-for-byte directly in your browser.</sub><br>
      <a href="https://taotell-site.vercel.app/app/verify">Verify an Epoch →</a></p>
    </td>
    <td width="50%" valign="top">
      <a href="https://taotell-site.vercel.app/docs/http-api">
        <picture>
          <source srcset="docs/assets/readme-features/code-workflow.webp" type="image/webp">
          <img src="docs/assets/readme-features/code-workflow.poster.jpg" alt="End-to-end Python user workflow pulling zero-key /api/signals, guarding against 24h deregistration risk, querying /api/ask interpolation, and settling via Chain 945 EVM" width="100%">
        </picture>
      </a>
      <p align="center"><strong>10 · End-to-End Code &amp; SDK Workflow</strong><br>
      <sub>Pull zero-key <code>/api/signals</code>, auto-hedge 24h drop risk, interpolate custom thresholds via <code>/api/ask</code>, and verify against Chain 945 EVM (<code>0xfd48…6ae8</code>).</sub><br>
      <a href="https://taotell-site.vercel.app/docs/http-api">HTTP API →</a> · <a href="contracts/README.md">Chain 945 EVM →</a></p>
    </td>
  </tr>
</table>

---

## End-to-End Architecture

```mermaid
flowchart LR
  subgraph CHAIN["1 · On-Chain Ground Truth"]
    M["Bittensor Mainnet<br/>(Pinned Block State)"]
    D["drand Quicknet<br/>(Timelock Beacon)"]
  end

  subgraph SUBNET["2 · TaoTell Subnet (Testnet NetUID 674)"]
    Q["Question Factory<br/>400 Qs / 6h · 16 Subnets"]
    S["Miner Sealed Sheets<br/>441B Timelock Commitment"]
    E["Deterministic Integer Core<br/>Gate → Rank → Walk → Burn<br/>(Python ↔ TypeScript Bit-Exact)"]
    W["set_weights Extrinsic<br/>+ Canonical Evidence Bundle"]
  end

  subgraph CONSUME["3 · Distribution & Commercialization"]
    API["Zero-Key REST API<br/>/api/forecast · /api/signals"]
    MCP["Remote MCP Server<br/>6 Tools · 6 AI Agents"]
    BOT["Alert Bots<br/>@taotell_radar_bot · Discord"]
    EVM["Chain 945 EVM Hub<br/>50% Burn · 30% Miners · 20% Treasury"]
  end

  M --> Q --> S
  D --> S --> E
  M --> E --> W
  W --> API & MCP & BOT
  EVM -. "B2B Custom Families" .-> Q
```

---

## Consume in 10 Seconds (Zero Key · Free to Read)

**REST HTTP API**
```bash
# Ranked dTAO deregistration risks, emission shifts, and pool reserve flows
curl -s "https://taotell-site.vercel.app/api/signals?source=live&limit=5"

# Calibrated probability at ANY custom threshold (interpolated across 5 rungs)
curl -s "https://taotell-site.vercel.app/api/forecast?netuid=64&metric=moving_price&horizon=24h&at_or_above=0.055"
```

**MCP Server for AI Agents (6 Tools)** — works with Claude Code, OpenAI Codex, Cursor, Claude Desktop, Windsurf, and Gemini CLI:
```bash
# Claude Code CLI
claude mcp add --transport http taotell https://taotell-site.vercel.app/api/mcp

# OpenAI Codex CLI
codex mcp add taotell --url https://taotell-site.vercel.app/api/mcp
```
> Exposed MCP tools: `get_forecast`, `get_dtao_signals`, `list_subnets`, `get_round`, `track_record`, `explain_weight`.

**Telegram & Discord Alert Bots**
- Open [**`@taotell_radar_bot`**](https://t.me/taotell_radar_bot) directly in Telegram and run `/signals`, `/watch`, `/ask 64`, or `/verify`.
- Or push scheduled alerts to Discord: `python3 examples/dtao_alert_bot.py --discord-webhook "$DISCORD_WEBHOOK_URL" --once`.

---

## Verify Everything Yourself in 2 Minutes

Nothing in this repository asks you to trust a screenshot. Every claim below is directly reproducible:

| Claim | Command / Action | Expected Result |
| --- | --- | --- |
| **Weights are a pure function of public files** | Open [`/app/verify`](https://taotell-site.vercel.app/app/verify) and click **Verify this epoch** | Browser downloads `267` live files (`8.2 MB`, `20,540` questions) or `289` replay files (`22,220` questions) and verifies **`IDENTICAL`** byte-for-byte |
| **Mechanism survives 19 adversarial attacks** | `uv run taotell prove-mechanism --compare` | Every row **`PASS`**; under two naive rules the exact same attackers capture `60–93%` of emission |
| **Stickiness, ratchet & per-family walk** | `uv run taotell oracle experiment --only ratchet` & `--only per-family` | Promoting `ema` zeroes EMA copies & burns `50.4%`; per-family walk cuts HHI by `22%` (`0.58 → 0.46`) |
| **Calibrated skill on real mainnet history** | `uv run taotell oracle backtest` (+ `--data data/oracle/backtest/finney-sections-60d.json.gz`) | `27d` replay (`8.06%` error removed) & `60d` extension (`89,960` Qs, `8.5%` error removed) with identical miner ranking |
| **Live season rebuilds offline byte-for-byte** | `mkdir live && curl -sL https://taotell-site.vercel.app/data/live/bundle.tar.gz \| tar xz -C live && uv run taotell oracle recompute --data live` | `"ok": true` over pinned mainnet questions, drand-decrypted sheets, and exact `u16` weights |
| **On-chain Testnet NetUID 674 receipts** | Extrinsics `8794702-0006` (latest live weights, Block `8794700`), `8696680-0006` (admitted seal), `8696684-0006` (replayed ciphertext rejected) | Non-zero post-gate `set_weights` (`+6.70%` skill, `32.98%` burn, `jitter` copycat weighted **`0%`**) |
| **Live Subtensor EVM Chain 945 contract** | `0xfd4841fd5CF17335Fd939bC829158999b22C6ae8` ([`contracts/deployment-chain945.json`](contracts/deployment-chain945.json)) | Deploy tx `0xd9f89d…` (Block `8734541`) + live `commissionFamily` tx `0xaddfd6…` (Block `8734542`) proving atomic **50 / 30 / 20** split |

> Setup for local CLI commands: `git clone https://github.com/yu7dan/taotell && cd taotell && uv sync --extra miner` (Python 3.11 / 3.12, [uv](https://docs.astral.sh/uv/)).

---

## Mechanism Design: Why Copies Earn Zero

TaoTell’s scoring core runs four deterministic integer steps over every resolved epoch ([Python](src/taotell/oracle/contribution.py) ↔ [TypeScript](portal/src/engine/contribution.ts)):

1. **Gate** — A miner qualifies only if its Brier skill over the public base-rate reference is positive at **`≥ 3.54` standard errors**, clustered by resolution batch, across at least `40` answers in `20` batches.
2. **Rank** — Seniority first. A newcomer overtakes an incumbent only by beating it by **`≥ 5%` skill per question** with a statistically significant paired difference over their shared resolved batches.
3. **Sequential Walk** — Walking down the ranking, the oracle adopts only the fraction of each miner’s forecast deviation that strictly lowers ensemble error, paying exclusively for that **marginal error drop**.
4. **Skill-Gated Burn** — Miners collectively receive `min(1, skill / 10%)` of emission; any shortfall below `10%` error removal burns to UID 0. No real forecasting skill → zero emission paid.

> **Why sequential instead of joint optimization?** Our first design fitted all miners jointly and passed synthetic tests, but real mainnet replay exposed a fatal flaw: a `±1%` jittered copy of the best miner stole **86%** of its credit because the two were interchangeable to an optimizer. The sequential walk eliminates that attack completely — with **no tunable similarity detector** to evade.

| Attack Scenario (`uv run taotell prove-mechanism --compare`) | Floor Rule | Gate + Skill Share | **TaoTell** |
| --- | ---: | ---: | ---: |
| One identity, one real model *(honest baseline)* | `19.9%` | `26.5%` | **`25.2%`** |
| 10 exact copies of one model | `71.3%` | `78.2%` | **`25.2%`** *(0% extra)* |
| 40 copies with 3% jitter | `90.7%` | `93.2%` | **`23.8%`** *(0% extra)* |
| 20 identities copying the public reference | `67.8%` | `0.0%` | **`0.0%`** |
| 100 identities of reference + noise | `90.1%` | `0.0%` | **`0.0%`** |
| 5 newcomers submitting the best miner’s exact sheets | `61.1%` | `72.4%` | **`0.0%`** |

Full mathematical proofs, sensitivity sweeps, and failure modes live in [**`docs/oracle.md`**](docs/oracle.md).

---

## How a Round Works (Zero Validator Inbox)

| Stage | What Happens | Verifiable Artifact |
| --- | --- | --- |
| **1 · Open** | Validator pins one **mainnet** block and derives 400 questions (16 subnets × 5 metric/horizon families × 5 volatility-scaled rungs). | `rounds/k/round.json` (pinned block + hash) |
| **2 · Seal** | Each miner packs 400 probabilities into **441 bytes**, drand-timelocks them to the close round, and submits a single `Commitments.set_commitment` tx. No HTTP inbox, no reveal step. | On-chain commitment on NetUID 674 |
| **3 · Unlock** | 60s after close, one drand beacon opens every sheet present at the close block. Cross-hotkey replays open and fail because every sheet binds its owner hotkey. | `sealed.json`, `sheets.json` (explicit rejection reasons) |
| **4 · Resolve** | Validator reads each metric directly from Subtensor storage at the +6h and +24h blocks. | `resolution-06h.json`, `resolution-24h.json` |
| **5 · Score** | Gate → Rank → Sequential Walk → Burn in pure integer arithmetic, then `set_weights`. | `epochs/t.json` + on-chain `set_weights` |

---

## What is Live Today — and Stated Limits

| Area | Verified State (`2026-12-25`) |
| --- | --- |
| **Live Season** | Testnet **NetUID 674** (genesis `2026-12-19 20:00 UTC`): **55 rounds** opened (`0..54`), **21,900 questions** asked, **20,540 resolved** across **54 batches**, `267` canonical evidence files (`8.24 MB`). Thirty-five post-gate epochs scored (2026-12-24 21:00 through 2027-01-02 09:00 UTC): the first seven paid the full emission; a partial burn began on `2026-12-26 21:00`, widened to **`31.08%`** at `2026-12-30 03:00` as skill fell to `6.89%`, then moved through `31.27%` / `28.84%` / `28.50%` / `29.27%` / `30.77%` / `31.71%` / `32.78%` / `32.83%` / `33.19%` / `33.91%` / `33.06%` / `32.98%` / `32.98%` while skill stayed between `6.60%` and `7.15%`. Round 45, the first after the 2026-12-30 stall, closed with 11 sealed commitments and 10 admitted sheets; rounds 46 and 47 each closed with 12 sealed and 11 admitted after `ext-generalist` sealed its first sheets; rounds 48 and 49 each closed with 11 sealed and 10 admitted; rounds 50 and 51 closed with 12 sealed and 11 admitted again; rounds 52 and 53 returned to 11 sealed and 10 admitted; round 54 closed with 12 sealed and 11 admitted again. An independent third-party miner (`ext-regime`, UID 14, native Windows) was admitted in rounds 38 and 39; its answers total 795 across 4 batches with **`+15.32%`** own skill, still `skill not significant` on four batches. |
| **Live Post-Gate Weights** | Crossed the 20-batch gate on `2026-12-24 21:00 UTC`. Latest epoch (`2027-01-02 09:00 UTC`): **`+6.70%` skill**, **`32.98%` burned**, live weights pushed at extrinsic **`8794702-0006`** (Block `8794700`) — `trend` `65.19%`, `momentum` `1.75%`, `ema` `0.08%`, burn `32.98%`; read back from chain after the commit-reveal reveal as `[(0, 33154), (1, 65535), (2, 80), (4, 1759)]` (Block `8794930`). Live proof: `jitter` (`±1%` copy of `trend`) cleared the gate yet ranked third behind `trend` and earned **`0.00%`**; `flow` fell below the gate on `2026-12-28` (`skill not significant` in all twenty-two epochs since); external miner `outside1` cleared the gate on `2026-12-27 09:00` and `15:00` UTC, ranked fifth, and earned **`0.00%`** (nothing left in the residual), fell back below it, and has been eligible again since `2026-12-30 21:00` through `2027-01-02 09:00` (38 batches, `+5.34%`, rank 5, **`0.00%`**). |
| **Multi-Validator Parity** | Clean-checkout second validator (`oracle-s2`) independently reads the chain and reproduces **462 / 462** shared files byte-for-byte ([`/data/live/crosscheck.json`](https://taotell-site.vercel.app/data/live/crosscheck.json)). |
| **Replay Track Record** | **27-day mainnet replay** (`82` rounds, `22,220` questions) on the site + **60-day extension** (`89,960` questions, `8.5%` error removed) in `data/oracle/backtest/`. |
| **Fleet & Honest Limits** | 15 registered hotkeys (validator UID 0, 4 reference models, 7 declared adversaries, bundle-syncing miner UID 12, and two independent third-party miners registered `2026-12-29`: UID 13 `ext-generalist` on Windows/WSL and UID 14 `ext-regime` on native Windows). Most hotkeys and both validators are still operator-run; `ext-regime` was admitted in rounds 38 and 39; its answers total 795 across 4 batches (`+15.32%` own skill, `skill not significant`); it did not seal rounds 40–54 (rounds 42–44 closed with zero commitments during the 2026-12-30 validator stall). `ext-generalist` (UID 13) registered on `2026-12-29` and sealed admitted sheets in rounds 46, 47, 50, 51 and 54 (none in rounds 48–49 or 52–53); its answers entered scoring at `2026-12-31 15:00 UTC` and now total 1,280 across 6 batches (**`+4.36%`** own skill, `skill not significant`). Spot price is barely predictable and explicitly displayed as such. See [**Limits**](https://taotell-site.vercel.app/docs/limits). |

> **Operational note:** In Round 0, a duplicate-process operator mistake overwrote the main reference miner’s sheet with an empty sheet; the supervisor (`scripts/oracle-run.sh`) was fixed immediately, and the Round 0 sheets remain faithfully on chain as sealed.
>
> **Operational note (2026-12-30):** The operator validator stalled from ~08:00 to 23:56 UTC on a historical anchor read (interpolation search stepping one block at a time after a timestamp discontinuity, with no per-request timeout; the supervisor’s 600 s stale-heartbeat restart kept restarting it before it could finish). The second validator (`oracle-s2`) kept running; its five missing cached sections were copied into the operator data directory, both validators’ round and epoch files agree byte-for-byte after catch-up, and the 09:00, 15:00 and 21:00 epochs are complete. Rounds 42–44 closed with zero sealed commitments because their round documents were not published before the commit windows ended; miners resumed committing in round 45, which closed with 11 sealed commitments and 10 admitted sheets (the replay copy rejected).

---

## Hackathon Judging Criteria Map

| Criterion | Direct Evidence |
| --- | --- |
| **Mechanism Design** | [`docs/oracle.md`](docs/oracle.md) · 19-scenario Attack Lab ([`lab.py`](src/taotell/oracle/lab.py)) · Interactive browser [Attack Simulator](https://taotell-site.vercel.app/app/simulator) |
| **Technical Execution** | Chain-native drand commitments ([`chainio.py`](src/taotell/oracle/chainio.py)) · Bit-exact Python ↔ TypeScript scoring cores · In-browser verifier ([`/app/verify`](https://taotell-site.vercel.app/app/verify)) · 600+ Python tests & 17 Portal tests · Green CI |
| **Market, Sustainability & GTM** | [`docs/pitch.md`](docs/pitch.md) · [Interactive Pitch Deck](https://taotell-site.vercel.app/deck) ([PDF](docs/TaoTell-Pitch-Deck.pdf)) · Live Chain 945 `TaoTellCommissionHub` (`50/30/20` fee routing) · REST API, 6-tool MCP Server, Telegram [`@taotell_live`](https://t.me/taotell_live) &amp; `@taotell_radar_bot`, SVG Badges |
| **Bittensor Fit** | The commodity *is* Bittensor’s own dTAO subnet economics; questions & outcomes are Subtensor storage reads; commitments & weights live natively on chain; unearned emission burns to UID 0 |
| **Honesty & Reproducibility** | Explicit [Limits page](https://taotell-site.vercel.app/docs/limits) · Zero hidden timestamps · Offline `taotell oracle recompute` + `462/462` multi-validator crosscheck · [2-Min Demo Script](docs/demo-script.md) |

---

## Run a Miner or Validator

### Run a Miner (Custom Strategy SDK)
```bash
uv sync --extra miner
uv run taotell oracle miner --data live \
  --bundle-url https://taotell-site.vercel.app/data/live/bundle.tar.gz \
  --wallet-name <wallet> --hotkey <hotkey> --mode trend
```
Use built-in reference modes (`trend`, `ema`, `flow`, `momentum`, `generalist`, `regime`) or plug in your own Python model via `--mode plugin:my_strategy.py` — see [`examples/strategy_regime.py`](examples/strategy_regime.py) (lifts own skill from `+6.5%` to `+8.6%`) and the [Miner Quickstart](https://taotell-site.vercel.app/docs/quickstart-mine). Test offline first with `uv run taotell oracle backtest --strategies plugin:my_strategy.py`.

### Run an Independent Validator
```bash
uv run taotell oracle init --data season --netuid 674 --genesis 2026-12-20T06:00:00Z
uv run taotell oracle validator --data season --wallet-name <wallet> --hotkey <hotkey>  # or --no-weights
uv run taotell oracle health --data season
uv run taotell oracle compare --data season --other /path/to/second-season
```

---

## Repository Structure

| Path | Description |
| --- | --- |
| `src/taotell/oracle/` | Core subnet: question factory, 441B sheet codec, drand sealing, integer scoring, validator, miner SDK, 19-attack lab, backtest, read-model exporter |
| `portal/` | Live web app (`Forecasts`, `dTAO Radar`, NL `Ask`, `Miners`, `Simulator`, `Verify`), docs, serverless REST API, 6-tool MCP server, and Telegram webhook (`/api/telegram`) |
| `contracts/` | Subtensor EVM (Chain 945) [`TaoTellCommissionHub.sol`](contracts/src/TaoTellCommissionHub.sol) deployed at `0xfd4841fd5CF17335Fd939bC829158999b22C6ae8` |
| `examples/` | [`strategy_regime.py`](examples/strategy_regime.py) custom miner plugin & [`dtao_alert_bot.py`](examples/dtao_alert_bot.py) Telegram/Discord alert bot |
| `docs/` | [`oracle.md`](docs/oracle.md) mechanism paper, [`pitch.md`](docs/pitch.md), [`TaoTell-Pitch-Deck.pdf`](docs/TaoTell-Pitch-Deck.pdf) (10-slide deck), runbook & assets |
| `data/oracle/backtest/` | Recorded 27-day and 60-day Bittensor mainnet datasets used by the backtest and replay |
| `.github/workflows/ci.yml` | Automated lint, 600+ tests, 19-attack lab, backtest, Python ↔ TypeScript parity & portal build |

<details>
<summary><strong>Historical Note: First Mechanism (Pre-2026-12-19)</strong></summary>

Until `2026-12-19`, this repository implemented an earlier commit-reveal forecasting tournament with hand-written weekly waves (`src/taotell/{subnet,mechanism,api}`, `site/`, `data/questions`, `data/records`). Its scoring rule allowed copies to capture credit and its questions did not require chain-native resolution, so it was replaced by the current probability oracle. Its signed record store (`uv run taotell verify --all --data data --now 2026-12-19T19:00:00Z`) remains intact and verified in CI, while its validator no longer sets weights.

</details>

---

## License

Apache License 2.0 — see [LICENSE](LICENSE) and [NOTICE](NOTICE).
