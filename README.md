<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/assets/logo-dark.png">
    <img src="docs/assets/logo-light.png" width="170" alt="TaoTell: a forecast curve inside its envelope, converging to a single point">
  </picture>
</p>

<h1 align="center">TaoTell</h1>
<p align="center"><strong>A probability oracle for Bittensor, built as a subnet.</strong><br>
Miners seal forecasts on chain. The chain resolves them. A miner is paid for the error it removes.</p>
<p align="center">
  <a href="https://taotell-site.vercel.app"><strong>Site</strong></a> ·
  <a href="https://taotell-site.vercel.app/app/radar">dTAO Radar</a> ·
  <a href="https://t.me/taotell_radar_bot">Telegram Bot</a> ·
  <a href="https://taotell-site.vercel.app/app/ask">Ask the oracle</a> ·
  <a href="https://taotell-site.vercel.app/app/verify">Verify an epoch</a> ·
  <a href="docs/oracle.md">Mechanism paper</a> ·
  <a href="docs/TaoTell-Pitch-Deck.pdf">Pitch deck (PDF)</a>
</p>
<p align="center">
  <a href="https://github.com/yu7dan/taotell/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/yu7dan/taotell/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Testnet NetUID 674" src="https://img.shields.io/badge/testnet-NetUID%20674-338ced?style=flat-square">
  <img alt="License: Apache 2.0" src="https://img.shields.io/badge/license-Apache--2.0-555?style=flat-square">
</p>

<p align="center"><a href="https://taotell-site.vercel.app"><img src="docs/assets/site-ask.png" alt="The Ask console: a subnet, a level, the probability that its moving price ends at or above it, the public reference, the five-level ladder and the request that returns the number"></a></p>

Every six hours TaoTell asks 400 yes-or-no questions about the 16 subnets with
the most emission: will this subnet's moving price, spot price, emission or TAO
reserve be at or above a given level 6 or 24 hours after the round closes?
Miners answer with probabilities, sealed on chain. Outcomes are storage reads.
What the subnet produces is the combined forecast, served as an API anyone can
call.

Entry for the 2026 Bittensor Global Hackathon, Track 1. Built from scratch
during the event (first commit 2026-12-06).

## Check it in a few minutes

Nothing here asks you to trust a screenshot. Each line is something you can run.

| What | How | What you should see |
| --- | --- | --- |
| The weights are a function of public files | Open [/app/verify](https://taotell-site.vercel.app/app/verify) and press **Verify this epoch** | Your browser downloads 289 evidence files, re-scores 22,220 questions and reports the same weights as the validator |
| The mechanism survives 19 attacks | `uv run taotell prove-mechanism --compare` | Every row `PASS`; then the same attackers under two simpler rules, where they take 60 to 93% of emission |
| Stickiness, ratchet & per-family walk | `uv run taotell oracle experiment --only ratchet` and `--only per-family` | Promoting `ema` zeroes EMA copies and burns 50.4%; promoting `generalist` burns 100%; per-family walk cuts mean HHI by 22% (`0.58 → 0.46`) and restores `ema` (`0% → 51.8%`) and `flow` (`0.4% → 12.4%`) |
| It works on real data | `uv run taotell oracle backtest` | 27 days of mainnet state through the deployed scoring code: who beats the reference on which metric, and who is paid. Add `--data data/oracle/backtest/finney-sections-60d.json.gz` for the 60-day extension: same ranking, 8.5% of the reference loss removed |
| A replay rebuilds byte for byte | `uv run taotell oracle backtest --bundle /tmp/replay && uv run taotell oracle recompute --data /tmp/replay` | `"ok": true` over 82 rounds, 159 resolutions and 81 epochs |
| The live season rebuilds too | `mkdir live && curl -sL https://taotell-site.vercel.app/data/live/bundle.tar.gz \| tar xz -C live && uv run taotell oracle recompute --data live` | Questions rebuilt from the pinned mainnet block; sealed sheets re-opened offline from chain ciphertext and the drand signature |
| It is on chain | Testnet 674, extrinsic `8733580-0006` / `8733886-0006` (live post-gate weights), `8696680-0006` (a sealed sheet), `8696684-0006` (a replayed ciphertext, rejected) | Non-zero validator `set_weights` after 20 batches (`jitter` adversary weighted 0%); a `Commitments.set_commitment` signed by a miner hotkey |
| It is usable | `curl "https://taotell-site.vercel.app/api/signals?source=live&limit=5"`, [Telegram Bot (`@taotell_radar_bot`)](https://t.me/taotell_radar_bot), or `python3 examples/dtao_alert_bot.py --once` | Actionable dTAO deregistration watch, emission shifts and pool reserve flows, plus `/api/forecast` and remote MCP (`/api/mcp`) |
| On-chain commission contract | Subtensor EVM Testnet (Chain 945): `0xfd4841fd5CF17335Fd939bC829158999b22C6ae8` (`contracts/deployment-chain945.json`) | Live `commissionFamily` tx (`0xaddfd6…`, Block `8734542`) proving atomic 50% burn / 30% miner / 20% treasury routing |

Setup for the commands: `git clone https://github.com/yu7dan/taotell && cd taotell && uv sync --extra miner` (Python 3.11 or 3.12, [uv](https://docs.astral.sh/uv/)).

## What is live, and what is not

| | State on 2026-12-25 |
| --- | --- |
| **Live season** | Testnet NetUID 674, started 2026-12-19 20:00 UTC. A round every six hours: 21 rounds opened, 8,400 questions asked, 7,040 resolved across 20 batches, 185 sheets admitted, 20 replayed ciphertexts rejected, late seals never read. |
| **Questions and outcomes** | Read from **mainnet** state at pinned blocks. |
| **Scores and weights** | On **testnet**. Crossed the 20-batch gate on 2026-12-24 21:00 UTC (`skill +10.92%`, `0%` burned): live weights set on chain (`8733580-0006` / `8733886-0006`, revealed as `trend` 75.2%, `flow` 23.2%, `ema` 1.5%, `momentum` 0.1%). Live adversarial proof: `jitter` (±1% noise copy of `trend`) reached +9.14% own skill (> `trend`'s +9.11%) and cleared the gate, yet ranked behind `trend` and received **0% weight**. |
| **Track record** | **27-day replay** on the site (and a **60-day extension** of 89,960 questions in `data/oracle/backtest/`), both run through the same engine and labelled as replays. Live post-gate forecasts started at round 20 and accumulate as rounds resolve. |
| **Miners** | Thirteen registered hotkeys: validator (UID 0), four reference models, seven declared adversaries (coin flip, reference copy, noise, exact clone, jittered clone, ciphertext replay, late seal), plus clean-checkout bundle-syncing miner UID 12. Most hotkeys are operator-run (plus early external/rehearsal runs); broad open miner competition is the next milestone. |
| **Validators** | One operator running the weight-setting validator plus a clean-checkout second validator that independently reads the chain and reproduces **190/190** shared files byte for byte (`/data/live/crosscheck.json`). An independent validator on another operator's machine is the next milestone. |

Known rough edge: in round 0 an operator mistake (two processes on one hotkey)
replaced the main reference miner's sheet with an empty one, so that miner and
the two adversaries that copy it abstained. The process supervisor is fixed
(`scripts/oracle-run.sh`); the sheets are on chain as they were sealed.

## The mechanism in one screen

<p align="center"><img src="docs/assets/site-scoring.png" alt="The scoring walk on the replay: trend removes 6.24 points of error, ema 0.46, flow 1.36; a jittered copy of trend ranks third and removes nothing; 1.94 points short of the 10-point target is burned" width="860"></p>

1. **Gate.** A miner counts only if its Brier skill over a public reference
   (the base rate per level) is positive at 3.54 standard errors, clustered by
   resolution batch, on at least 40 answers in 20 batches.
2. **Rank.** Seniority first. A newcomer overtakes only with 5% higher skill
   per question over the batches resolved since it registered, and a
   significant paired difference over the same span.
3. **Walk.** Going down the ranking, the oracle adopts as much of each miner's
   deviation from the reference as lowers its own error, and pays for exactly
   that drop.
4. **Burn.** Miners together receive `min(1, skill / 10%)` of emission, where
   skill is the share of the reference's error the oracle removes. The rest
   goes to UID 0.

A copy, exact or jittered, ranks behind its original and finds nothing left to
remove. No similarity detector is involved, so there is nothing to tune and
nothing to evade.

The same simulated worlds and attackers under three allocation rules
(`uv run taotell prove-mechanism --compare`):

| Attack | Score above a floor | Gate, then share by skill | TaoTell |
| --- | ---: | ---: | ---: |
| One identity, one real model (baseline) | 19.9% | 26.5% | 25.2% |
| 10 exact copies of one model | 71.3% | 78.2% | 25.2% |
| 40 copies with 3% jitter | 90.7% | 93.2% | 23.8% |
| 20 identities copying the public reference | 67.8% | 0% | 0% |
| 100 identities of reference plus noise | 90.1% | 0% | 0% |
| 5 newcomers with the best miner's exact sheets | 61.1% | 72.4% | 0% |

The first design fitted all miners jointly and passed every synthetic attack.
Replaying mainnet history through it did not hold: a second identity
submitting the best miner's sheet with ±1% noise took 86% of that miner's
credit. The sequential walk replaced it, and the case is now a test. The full
reasoning, the limits and the parameters are in [docs/oracle.md](docs/oracle.md).

## How a round works

<p align="center"><img src="docs/assets/site-unlock.png" alt="Round 0 on testnet: nine sheets admitted, a replayed ciphertext rejected with its reason, a late seal not read" width="860"></p>

| Stage | What happens | Where it is recorded |
| --- | --- | --- |
| **Open** | The validator pins one mainnet block and builds 400 questions from its state: 16 subnets, five question families over four metrics, five levels each, scaled to each subnet's own volatility. | `rounds/k/round.json` with the block and its hash |
| **Seal** | Each miner packs its answers into 441 bytes, timelocks them to a future drand round and commits the ciphertext with its hotkey. One transaction. No validator endpoint, no reveal step. | `Commitments.set_commitment` on the scoring chain |
| **Unlock** | Sixty seconds after the close, one drand signature opens every sheet that was in the state of the close block. A ciphertext copied from another hotkey opens and fails, because a sheet names its owner. | `sealed.json`, `sheets.json`, with a reason for every rejection |
| **Resolve** | The validator reads each metric at the resolution block and compares it with the level. | `resolution-06h.json`, `resolution-24h.json` |
| **Score** | Gate, rank, walk, burn, in integer arithmetic. | `epochs/t.json`, then `set_weights` |

Every file is canonical JSON with no local timestamps, so
`taotell oracle recompute` rebuilds each one from its inputs and compares bytes.
The scoring core exists twice, in
[Python](src/taotell/oracle/contribution.py) and in
[TypeScript](portal/src/engine/contribution.ts); CI checks them against each
other bit for bit, and the TypeScript one runs the simulator and the in-browser
verification.

## Against the judging criteria

| Criterion | Where to look |
| --- | --- |
| **Mechanism design** | [docs/oracle.md](docs/oracle.md); the attack lab ([lab.py](src/taotell/oracle/lab.py), 19 scenarios with bounds, run in CI); the [simulator](https://taotell-site.vercel.app/app/simulator), which runs the scoring core in your browser against an attacker you configure |
| **Technical execution** | Chain-native sealing with no validator inbox ([chainio.py](src/taotell/oracle/chainio.py)); deterministic evidence bundle and offline recompute ([store.py](src/taotell/oracle/store.py), [engine.py](src/taotell/oracle/engine.py)); two bit-exact scoring implementations; 600+ tests; CI green |
| **Market, sustainability, go-to-market** | [docs/pitch.md](docs/pitch.md): who needs it, what would be paid for, what it costs to run, the path to mainnet. A calibrated probability for a staker moving TAO between subnets, a subnet owner watching its own moving price, or an agent: [HTTP API](https://taotell-site.vercel.app/docs/http-api), [MCP server](https://taotell-site.vercel.app/docs/mcp-server), [badge](https://taotell-site.vercel.app/docs/badge). Calibration on the replay is on the [track record page](https://taotell-site.vercel.app/docs/track-record). |
| **Bittensor fit** | The commodity is forecasts about Bittensor itself; questions and outcomes come from Subtensor storage; sealing uses the chain's own commitments and drand timelock; weights are set by the validator; unearned emission burns |
| **Incentive sustainability** | Pay tracks measured error removed, not participation; a subnet with no skill pays nobody; the reference miners' code is open so outside miners start from a working baseline |
| **Limits, stated** | [The limits page](https://taotell-site.vercel.app/docs/limits): single operator for the weight-setting validator (second clean-checkout validator matches 190/190 files; another host/operator is next), 27-day site replay (60-day extension in repo), testnet scoring, spot price barely predictable, mostly operator-run fleet |

## Run a miner

```bash
uv sync --extra miner
uv run taotell oracle miner --data live \
  --bundle-url https://taotell-site.vercel.app/data/live/bundle.tar.gz \
  --wallet-name <wallet> --hotkey <hotkey> --mode trend
```

The hotkey must be registered on testnet NetUID 674. The miner follows the
published bundle (questions and history), answers each open round and seals
one sheet. `--mode` selects a reference strategy (`trend`, `ema`, `flow`,
`momentum`, `generalist`, `regime`) or your own file: `--mode plugin:my_strategy.py`.
A strategy file defines `forecast(questions, history, period)` returning
`{question_id: probability}`, or `strategy()` returning a
[`Strategy`](src/taotell/oracle/strategies.py); try it offline first with
`taotell oracle backtest --strategies plugin:my_strategy.py`.
[`examples/strategy_regime.py`](examples/strategy_regime.py) is a complete one
(it lifts own skill on the recorded history from +6.5% to +8.6%).
See the [miner quickstart](https://taotell-site.vercel.app/docs/quickstart-mine).

## Run a validator

```bash
uv run taotell oracle init --data season --netuid 674 \
  --genesis 2026-12-20T06:00:00Z                              # write the season config
uv run taotell oracle validator --data season \
  --wallet-name <wallet> --hotkey <hotkey>                    # add --no-weights to only compute
uv run taotell oracle status --data season
uv run taotell oracle health --data season                  # exit 1 when a due event has no file
uv run taotell oracle export --data season --out public/data/live   # the read model the site serves
```

A second validator needs no cooperation from the first: a clean checkout, its
own `--data` directory, the same `init` arguments and `--no-weights` (a wallet
is only needed to set weights). Its bundle is canonical JSON written from
pinned chain reads, so checking it is comparing hashes:

```bash
uv run taotell oracle compare --data season --other /path/to/second-season
```

Every shared file must match byte for byte, and the latest epoch must produce
the same weight vector. The live site publishes the result of exactly that
comparison at `/data/live/crosscheck.json`; as of 2026-12-24 it compares
190 files of a clean-checkout second validator against the operator's bundle:
all identical, with matching non-zero u16 weights.

## Repository layout

| Path | What it is |
| --- | --- |
| `src/taotell/oracle/` | The subnet: rounds, question factory, sheet format, sealing and admission, scoring, validator, miner and its SDK, attack lab, backtest, history collector, read-model export |
| `examples/strategy_regime.py` | A complete third-party miner strategy for `--mode plugin:` |
| `examples/dtao_alert_bot.py` | Zero-dependency Telegram/Discord/Webhook alert bot for `/api/signals` |
| `contracts/` | Subtensor EVM (Chain 945) `TaoTellCommissionHub.sol` live at `0xfd4841fd5CF17335Fd939bC829158999b22C6ae8` (50/30/20 burn/miner/treasury fee routing) |
| `portal/` | The site: product page, app (Forecasts, Radar, Ask, Miners, Simulator, Verify), docs, API functions and the MCP server |
| `docs/TaoTell-Pitch-Deck.pdf` | 10-slide hackathon pitch deck (market sizing, live proof, mechanism, GTM) |
| `data/oracle/backtest/` | The recorded mainnet datasets (27 days, and a 60-day extension) the backtest and the replay run on |
| `docs/oracle.md` | The mechanism paper |
| `.github/workflows/ci.yml` | Lint, tests, the attack lab, the backtest, record verification, engine parity, site build |
| `src/taotell/{subnet,mechanism,api}`, `site/`, `data/questions`, `data/records` | The first mechanism (below) |

## The first mechanism

Until 2026-12-19 this repository implemented a different design: a
commit-reveal forecasting tournament with hand-written questions in weekly
waves. Its scoring rule paid copies and its questions did not need a subnet to
answer, so the oracle replaced it. Its code, its signed record store (`uv run taotell verify --all --data data`
still passes in CI) and its two open question waves remain; its validator
keeps resolving them but no longer sets weights.

## License

Apache License 2.0. See [LICENSE](LICENSE) and [NOTICE](NOTICE).
