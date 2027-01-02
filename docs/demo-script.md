# TaoTell — Live Demo & Judge Walkthrough Script (2:30 Standard · 2:00 Fast-Cut)

> **Built for:** 2026 Bittensor Global Hackathon (Track 1) — Live Judge Demo & English Pitch
> **Live Portal:** `https://taotell-site.vercel.app` · **Evidence Room:** `/evidence` · **Pitch Deck:** `/deck` · **Live Alerts:** `@taotell_live`
> **Live Network:** Bittensor Testnet **NetUID 674** · Subtensor EVM **Chain 945** (`0xfd4841fd5CF17335Fd939bC829158999b22C6ae8`)

**Core Principle:** Every single shot uses the live production site and real NetUID 674 chain data. Every shot has a **Must be true** check — if a live check fails, fix it before presenting. Never use mockups, slides pretending to be UI, or unverified claims.

---

## Shot-by-Shot Flow (2:30 Standard)

### 0:00–0:18 · Hook & Interactive Probability Explorer (`/`)
- **Screen:** Start on `https://taotell-site.vercel.app/`. Pause 2 seconds on the fluted-glass hero (`NetUID 674 · Live`, `Mainnet #…`, `20,140+ Qs`, `6 AI Agent Tools · Zero Key`). Smoothly scroll to **Section 1: Introducing TaoTell**. Scrub the cursor horizontally across the **Dual-Curve Probability Explorer** (`SN64 Chutes` / `SN8 Vanta` / `SN51 lium.io`) so the cobalt probability mass and `P(≥ threshold)` readout move smoothly in real time, then click one rung.
- **Voiceover:**
  > "Since dTAO, every Bittensor subnet has its own token, pool, and emission — yet every explorer only tells you what happened yesterday. This is **TaoTell**: a chain-native probability oracle running live on Bittensor Testnet **NetUID 674**. Every six hours, independent miners seal 400 volatility-scaled forecasts across Bittensor's 16 largest subnets, producing calibrated probabilities anyone can query and verify."
- **Must be true:** Live round number (`R54+`), resolved question count (`20,140+`), and live skill (`+6.70%`) load directly from `/data/live/summary.json`; scrubbing updates `P(≥ … τ)` smoothly with zero lag.

### 0:18–0:42 · Live Product Surfaces: Forecasts, Risk Radar, `@taotell_live`, & MCP (`/app/forecasts` → `/app/radar`)
- **Screen:** Click **Launch Platform** → `/app/forecasts` (expand top subnet row to show all 5 forecast families). Click **Radar** tab (`/app/radar`) to show live 24h moving-price deregistration downside watch. Briefly flash the live **`@taotell_live`** Telegram channel preview (or open `t.me/taotell_live` in a second tab) showing automated 6-hour briefings. Switch back to Homepage Section 2 **REST API & 6-Tool MCP** card and click **▷ Replay** (`200 OK`) and click through 2 AI agent chips (`Claude Code`, `Cursor`).
- **Voiceover:**
  > "Traders, subnet owners, and AI agents consume these probabilities four ways with zero API key: our Forecasts Board and natural-language Ask workbench, our dTAO Risk Radar with automated six-hour alerts on Telegram **`@taotell_live`**, a zero-key REST API, and a six-tool remote **MCP server** that plugs into Claude Code, Codex, Cursor, or Gemini in one command."
- **Must be true:** `/app/forecasts` and `/app/radar` render live NetUID 674 data; clicking `▷ Replay` hits `/api/forecast` and returns `200 OK`; `@taotell_live` shows real automated round briefings.

### 0:42–1:12 · Mechanism Proof: Burn River & drand Timelock Decryptor (`/evidence#stage1` → `#stage2`)
- **Screen:** Click **Evidence** in the top navigation bar → `/evidence`.
  1. **Stage 01 (Burn River & Waterfall):** Let the live loop sweep across all 53+ epochs, showing the 20-batch statistical gate crossing, full-payout epochs, and the automatic **skill-gated burn (~33% burned to UID 0)** engaging when skill dips below 10%. Point to the waterfall row where `jitter` clears the gate yet earns **`0.0%`**.
  2. **Stage 02 (drand Sheet Decryptor):** Scroll to the 400-cell matrix. Let the glowing cobalt cursor inspect live cells, then click **`replay · UID 10`** so the **REJECTED · OWNER MISMATCH** cryptographic overlay appears.
- **Voiceover:**
  > "Why build this as a subnet instead of a centralized API? Because we enforce honest forecasting mathematically. On our live Evidence Room, you can watch all 53 live epochs play out: miners only earn weight for **marginal Brier error removed** in a sequential walk, and unearned emission automatically **burns to UID 0** — currently 33% burned at +6.7% live skill. Every miner seals all 400 probabilities into a 690-byte **drand-timelocked** chain commitment with zero validator inbox. Watch what happens when UID 10 replays the top miner's ciphertext: drand decrypts the embedded owner key and rejects the replay immediately."
- **Must be true:** Stage 01 plays continuously across live batches; Stage 02 shows real decrypted cells and `OWNER MISMATCH` on `replay · UID 10`.

### 1:12–1:38 · Anti-Sybil Arena, External Windows Miners & Halt Resilience (`/evidence#stage3` → `#stage4`)
- **Screen:**
  1. Scroll to **Stage 03 (Attack Arena):** Show naive Proportional Brier leaking **93.2%** under 40× jittered Sybils vs TaoTell holding attackers at **0% sybil gain**, alongside **`19 / 19` Automated Attack Lab PASS** and all **7 live declared testnet adversaries paid `0.00%`**.
  2. Scroll to **Stage 04 (Calibration · External Nodes · Halt Recovery):** Point to the live reliability curve (`20,140+` resolved questions), the two independent third-party Windows miners (**`ext-regime` UID 14 `+15.32%`**, **`ext-generalist` UID 13 `+4.01%`**), and the **2026-12-30 Finney `#9,833,943` halt** zero-ops auto-recovery timeline.
- **Voiceover:**
  > "Under standard proportional scoring, 40 jittered Sybils steal 93% of emission. Under TaoTell, all 19 attack-lab scenarios pass and all seven live adversaries on NetUID 674 earn **zero**. Two independent third-party Windows miners onboarded with zero GPU and positive live skill, and when Finney halted on December 30th, our validators paused cleanly and auto-recovered with zero corrupted sheets."
- **Must be true:** Stage 03 shows `19 / 19 PASS` and all 7 live adversaries at `0.00%`; Stage 04 displays live calibration bins and external miner cards.

### 1:38–2:04 · Zero-Trust In-Browser Recomputation & Dual-Validator Parity (`/evidence#stage5`)
- **Screen:** Scroll to **Stage 05**. Highlight **`454 / 454` Canonical Files Identical (`different: 0`)** across independent clean-checkout validator `oracle-s2`. Click **`▶ Verify Epoch`** live on camera — wait ~8–15 seconds (or keep narrating while the progress counter hashes all ~260 raw files) until the green banner prints **`✓ IDENTICAL · 0 bp diff`**.
- **Voiceover:**
  > "Most importantly, you don't have to trust our UI or our validator. A clean-checkout second validator reproduces **454 out of 454** shared files byte-for-byte with zero diff. Better yet, click **Verify Epoch** right here in the browser: our TypeScript scoring core downloads every raw public bundle file, hashes the SHA-256 digests, and recomputes the exact u16 chain weights locally — returning **IDENTICAL, 0 basis-point diff**."
- **Must be true:** Clicking `▶ Verify Epoch` genuinely executes `verifyEpoch()` in browser and completes with `✓ IDENTICAL · 0 bp diff`.

### 2:04–2:22 · Commercial Flywheel: Chain 945 EVM & Pitch Deck (`/evidence#stage5` → `/deck`)
- **Screen:** Point to the right card of Stage 05: **Subtensor EVM Chain 945 `TaoTellCommissionHub`** (`0xfd4841…C6ae8`) showing live animated **50% Burn / 30% Miner Pool / 20% Treasury** atomic TAO fee routing and live verified order `#1`. Click **Deck** in the top nav (`/deck`) and glide across Slides 01, 06, and 08 (Market & Economics + Chain 945).
- **Voiceover:**
  > "Reading probabilities stays free forever as our public track record. Monetization is already live on **Subtensor EVM Chain 945**: subnet owners and protocols sponsor custom question families via `TaoTellCommissionHub`, which atomically routes **50% to alpha burn, 30% to miners, and 20% to treasury** — zero custody, verified on chain."
- **Must be true:** Chain 945 card shows live RPC / verified block & order `#1` (`0.0280 TAO → 0.0140 / 0.0084 / 0.0056`); `/deck` loads cleanly with PDF download button.

### 2:22–2:30 · Clean Close (`/` or `/deck` Slide 10)
- **Screen:** End on `/deck` Slide 10 (or return to `/` hero) showing `taotell-site.vercel.app`, `github.com/yu7dan/taotell`, `NetUID 674`, and `@taotell_live`.
- **Voiceover:**
  > "TaoTell is live right now on Bittensor Testnet NetUID 674, Apache-2.0 open source, with every single claim verifiable in your browser in one click. Thank you."
- **Must be true:** URLs, NetUID 674, and repository name are clearly legible.

---

## 2:00 Fast-Cut Guide (If Strictly Capped at 120 Seconds)

Trim 30 seconds cleanly without losing any proof:
1. Skip expanding `/app/forecasts` (jump directly from Homepage Section 1 Explorer → `/app/radar` + MCP card: saves 12s).
2. In Stage 05, start **`▶ Verify Epoch`** as soon as you arrive at Stage 05, narrate Chain 945 while the browser hashes in the background, and point to the completed **`✓ IDENTICAL · 0 bp diff`** banner before switching to `/deck` (saves 12s).
3. Glance at `/deck` Slide 01 + Slide 08 in 6 seconds (saves 6s).

**Never cut:** Live Probability Explorer, Stage 01 Burn River + `jitter 0.0%`, Stage 02 drand decrypt + `replay` rejection, Stage 03 `93.2% vs 0%` + `19/19 PASS`, live **`▶ Verify Epoch` → `0 bp diff`**, and Chain 945 `50/30/20` atomic split.

---

## Live Terminal Commands (Optional Split-Screen / Q&A Proof)

```bash
# 1. Zero-key live probability query (interpolated at any custom threshold)
curl -s "https://taotell-site.vercel.app/api/forecast?netuid=64&metric=moving_price&horizon=24h&at_or_above=0.056" | jq .

# 2. Live 6-tool MCP endpoint handshake
curl -s -X POST "https://taotell-site.vercel.app/api/mcp" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' | jq '.result.tools[].name'

# 3. 19-attack mechanism proof (Python scoring core vs naive rules)
uv run taotell prove-mechanism --compare

# 4. Offline byte-for-byte live season recomputation
mkdir -p /tmp/taotell-live && curl -sL https://taotell-site.vercel.app/data/live/bundle.tar.gz | tar xz -C /tmp/taotell-live
uv run taotell oracle recompute --data /tmp/taotell-live
```
