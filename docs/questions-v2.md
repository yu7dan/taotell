# Questions v2 — 20 machine-settleable questions (wave 1 + wave 2)

Status: proposal for maintainer approval · 2026-12-06 · maintainer: mechanism

This file replaces `docs/questions.md` (which stays as a draft placeholder) for
implementation purposes. It is written against `docs/interfaces.md` v2 and the
plan's two waves (wave 1 open 12/17, close 12/23; wave 2 open 12/24, close
12/30).

- Question files: `data/questions/*.json` (30 files: twenty tournament + ten
  daily, schema 2)
- Live smoke/demo artifacts: `data/demo/` (never in `data/questions`)
- Baseline artifact: `data/baselines/mainnet/9659014.json`,
  sha256 `sha256:5a5d3576704cdcb1e0b9e5dea8d8b59e6f87e859b95728b564c704f59322bcf4`,
  block `9659014`, hash `0x4d0de1a3e6695d10538a9f7c2a1c6e385d1c91e267602c2874625191bdcbfdbc`
- Validator + settler code: `src/taotell/mechanism/questions_v2.py`
- Baselines code: `src/taotell/mechanism/baseline.py`
- Tests: `tests/mechanism/test_questions_v2.py`, `tests/mechanism/test_baseline_v2.py`

Every number below comes from that one pinned block or from a closed Gate.io
daily candle; nothing is copied from the old 12/04 scan.

## 1. What changes from the draft

| Draft problem (P0 review) | v2 fix |
|---|---|
| `registered_miners`, `validators`, `emission_total`, `top1_of_earning` are not storage items | exact items: `SubnetworkN`, `ValidatorPermit`, `Emission`, `Incentive` |
| Q2 threshold 300 is above the netuid 130 UID cap | Q2 moved to netuid 58: 600 UIDs, between baseline 546 and `MaxAllowedUids[58] = 1024` |
| `validators` was undefined | Q7 counts `ValidatorPermit == true` and publishes the vector length |
| floats in storage | fixed point only: uids / rao / bp / price_e8 |
| close/reveal/settle order unsafe | `closes_at < reveal_ends_at < resolves_at`, and the outcome is unobservable before `reveal_ends_at` |
| "daily scan snapshot" as a source | one pinned block per baseline; settlement block is deterministic and recorded |
| prose edge cases | structured `void_conditions` |

## 1a. Question fields: `series`

A question file carries the same fields as before, plus one optional field:

| field | values | meaning |
|---|---|---|
| `series` | `"tournament"` (default) or `"daily"` | which public series the question belongs to |

Omitting `series` means `"tournament"`, so every file written before the field
existed keeps working untouched and keeps its wave number. `series` only
selects the board grouping and the label a reader sees — `Wave N` for a
tournament opening instant, `Daily · 9 Dec 2026` for a daily UTC opening date —
and never changes the source, anchor, rule or window. `questions_v2.check_question`
accepts exactly the two values and rejects anything else.

## 2. Time template

### Wave 1 (Q1–Q10)

| Phase | Chain questions | Price questions |
|---|---|---|
| opens_at | 2026-12-17T00:00:00Z | 2026-12-17T00:00:00Z |
| closes_at | 2026-12-23T12:00:00Z | 2026-12-23T12:00:00Z |
| reveal_ends_at | 2026-12-23T18:00:00Z | 2026-12-23T18:00:00Z |
| resolves_at | 2026-12-24T00:00:00Z | 2026-12-25T00:05:00Z |
| anchor | first finalized block at/after resolves_at | daily candle opening 2026-12-24T00:00:00Z, closed at 2026-12-25T00:00:00Z |

### Wave 2 (Q11–Q20)

| Phase | Chain questions | Price questions |
|---|---|---|
| opens_at | 2026-12-24T00:00:00Z | 2026-12-24T00:00:00Z |
| closes_at | 2026-12-30T12:00:00Z | 2026-12-30T12:00:00Z |
| reveal_ends_at | 2026-12-30T18:00:00Z | 2026-12-30T18:00:00Z |
| resolves_at | 2026-12-31T00:00:00Z | 2027-01-01T00:05:00Z |
| anchor | first finalized block at/after resolves_at | daily candle opening 2026-12-31T00:00:00Z, closed at 2027-01-01T00:00:00Z |

### Daily round

| Phase | Daily questions |
|---|---|
| opens_at | 2026-12-09T00:05:00Z or 2026-12-10T00:05:00Z |
| closes_at | same day 12:00:00Z |
| reveal_ends_at | same day 13:00:00Z |
| resolves_at | same day 15:00:00Z |
| anchor | first block at/after `resolves_at` on chain `test` (netuid 674) |

A daily round settles the same day: the question opens after midnight, closes at
noon, reveals until 13:00Z and resolves from a chain-anchored block at 15:00Z.
There is no price question in the daily round, because a Gate.io daily candle
cannot be closed and settled at 15:00Z the same day; the daily questions read
testnet netuid 674 storage instead.

### Settlement window for G3

The contract default dispute window is 24 hours. If the settlement run happens,
wave 1 and wave 2 are planned to use `--dispute-window-hours 2`, which would
finalize a chain question resolving at 2026-12-24T00:00:00Z by 02:00Z and keep
G3 on 12/24; the same choice would finalize wave 2 by 2026-12-31T02:00:00Z.
This is a planned run parameter, not a claim that the run has already happened,
that the default is 48 hours, or that scores appear before finalization. As of
this document no settlement artifact exists; if a dispute is expected, drop the
override and wait the full 24 hours.



Why the price questions resolve one day later: their settlement candle **opens**
at 2026-12-24T00:00:00Z, after `reveal_ends_at`. If the candle opened on 12/23,
miners could watch most of it before deciding whether to reveal; that is the
selective-reveal blocker again. A candle that does not exist yet cannot be
observed at all. Chain questions use an anchor after `reveal_ends_at`, so their
value does not exist either.

This is the "unobservable before reveals end" invariant, enforced by
`questions_v2.check_question`:

- chain: `anchor.at == resolves_at` and `resolves_at > reveal_ends_at`;
- price: `candle_open >= reveal_ends_at` and `resolves_at >= candle_open + 24h`.

"Unobservable" is not "unpredictable". A miner can always look at the current
state and guess; what must not exist is the resolution value itself. The
selective-reveal attack -- commit, then reveal only if the current state looks
favourable -- is handled by v2's rule that a committed-but-unrevealed
submission is invalid and triggers the one-question cooldown (interfaces v2
§2/§3). Q2 is the weakest question on this axis because its threshold (600) is
close to the baseline (546); the next-round cooldown is the mitigation for a
miner that commits and then withholds its reveal.

## 3. Units, rounding, equality

No floats are stored anywhere (v2 invariant 3).

| unit | meaning | encoding | rounding |
|---|---|---|---|
| `uids` | registered UIDs or validator permits | integer | exact count |
| `rao` | TAO | integer, 1e9 per TAO | exact sum |
| `bp` | share | integer basis points, 0..10000 | round half up |
| `price_e8` | price | integer, 1e8 per unit | round half up |

- Equality counts as YES for `>=` and `<=`; `==` is not a legal op in v2 and the
  validator rejects it.
- No negative thresholds; `bp` ≤ 10000; `price_e8` > 0; count units ≥ 0.

## 4. Pinned blocks: baseline and settlement

**Baseline block (one for all twenty questions).** `9659014` on mainnet finney,
hash `0x4d0d…fdbc`, captured 2026-12-05T23:17:45Z. The artifact stores
integer-only selector values for all eight netuids, plus one closed Gate.io
candle per price pair. Rebuild command (block pinned, so it is reproducible):

```sh
PYTHONPATH=src python -m taotell.mechanism.cli baseline \
  --network mainnet --endpoint wss://archive.chain.opentensor.ai:443 \
  --block 9659014 \
  --netuids 42,130,129,34,11,18,64,22,58 \
  --pairs TAO_USDT,BTC_USDT --candle-date 2026-12-04
```

**Settlement block.** Each chain question uses
`resolution_anchor = {kind: block_time, at: resolves_at, selection: first_block_at_or_after}`:
the first finalized block whose timestamp is at/after 2026-12-24T00:00:00Z.
The resolution record pins `chain_id`, `block_number`, `block_hash` (v2 §11.2),
so the block is fixed and checkable after the fact.

We deliberately do **not** pre-write a guessed future block number. Block
numbers are not knowable in advance; a guess that lands before
`reveal_ends_at` would let the outcome be observed before reveals close, which
breaks v2 §1. Time-anchored selection is deterministic, and the block number is
recorded at settlement. Each question below does pin a block number: the
baseline block, which is the one that holds the real readings.

## 5. Formula registry

Named formulas are also documented in `docs/mechanism.md` (v2 section). The
validator checks that the formula's item and unit match the question.

### `emission_sum_rao` (item `Emission`, unit `rao`)

`Emission[netuid]` is a `Vec<u64>` of per-UID emission in rao at the pinned
block. The selector is the sum.

Worked example, netuid 22 at block 9659014: `294_529_544_828` rao =
294.529544828 TAO.

### `emission_top1_share_bp` (item `Emission`, unit `bp`)

**Frozen metric.** `top1_of_earning = max(Emission[netuid]) / sum(Emission[netuid])`
over the `Emission` vector only. The `Incentive` vector is never used for a
question baseline; live values at block 9659007 differ sharply (netuid 34:
Emission 0.457122 vs Incentive 0.850014), so mixing them flips answers.

`Emission[netuid]` is a `Vec<u64>` of per-UID emission in rao (0..2^64-1).
The selector is the top-1 share, half up:

```text
share_bp = round_half_up(10000 * max(v) / sum(v))
         = (2 * max(v) * 10000 + sum(v)) // (2 * sum(v))
```

Worked example, netuid 34 at block 9659014: `max = 134_943_103_930`,
`sum = 295_201_646_961`, `(2*max*10000 + sum) // (2*sum) = 4571` bp = 45.71%.

If `sum(v) == 0` the share is undefined and the question is VOID
(`undefined_share`), not 0%. The baseline artifact stores the same integers
(`emission_top1_rao`, `emission_sum_rao`, `emission_top1_share_bp`) from the
same pinned block, and `check_against_baseline` recomputes the share; a question
whose threshold came from an Incentive baseline is rejected.

### `incentive_top1_share_bp` (item `Incentive`, unit `bp`)

Wave 2 Q18 uses the `Incentive` vector explicitly. This is **not** a second
baseline for the frozen `top1_of_earning` metric; the question declares item
`Incentive`, formula `incentive_top1_share_bp`, and its threshold is computed
from the same pinned block's `Incentive` values. The Emission formula above
remains the default for concentration questions. Never pair an Incentive
question with an Emission threshold.

`Incentive[netuid]` is a `Vec<u16>` (0..65535); the selector is
`round_half_up(10000 * max(v) / sum(v))`. At block 9659014 netuid 18 has
`max = 38624`, `sum = 65515`, so the share is 5895 bp. If `sum == 0` the
question is VOID (`undefined_share`).

### `validator_permit_true_count` (item `ValidatorPermit`, unit `uids`)

`ValidatorPermit[netuid]` is a `Vec<bool>` aligned with UIDs. The selector is
the number of `true` entries. The baseline also records the vector length, and
the schema test asserts it equals `SubnetworkN`.

Worked example, netuid 64 at block 9659014: 20 `true` out of 256 permits.

### Exchange close (`price_e8`)

`price_e8 = round_half_up(close * 10^8)` where `close` is the third field of
the Gate.io daily candle row (`["time", "quote_volume", "close", ...]`), and
`window_closed` must be `true`.

Worked example, TAO_USDT candle opening 2026-12-04T00:00:00Z: close `143.4` →
`14_340_000_000` e8.

## 6. The twenty questions

Wave 1 shares the §2 wave-1 times; wave 2 uses the §2 wave-2 times. "Baseline" is the value at
block 9659014; "baseline result" is the v2 settler run against that block.

| # | id | selector (pallet::item, netuid) | baseline block | rule | unit | threshold | baseline | baseline result |
|---|---|---|---|---|---|---|---|---|
| Q1 | `sn42-uids-450-20261224` | `SubtensorModule::SubnetworkN`, 42 | 9659014 | `>=` | uids | 450 | 414 | NO |
| Q2 | `sn58-uids-600-20261224` | `SubtensorModule::SubnetworkN`, 58 | 9659014 | `>=` | uids | 600 | 546 (cap 1024) | NO |
| Q3 | `sn129-uids-250-20261224` | `SubtensorModule::SubnetworkN`, 129 | 9659014 | `>=` | uids | 250 | 209 | NO |
| Q4 | `sn34-top1-emission-5000-20261224` | `SubtensorModule::Emission`, 34 | 9659014 | `<=` | bp | 5000 | 4571 | YES |
| Q5 | `sn11-top1-emission-4500-20261224` | `SubtensorModule::Emission`, 11 | 9659014 | `>=` | bp | 4500 | 4296 | NO |
| Q6 | `sn18-top1-emission-4000-20261224` | `SubtensorModule::Emission`, 18 | 9659014 | `<=` | bp | 4000 | 3375 | YES |
| Q7 | `sn64-validators-21-20261224` | `SubtensorModule::ValidatorPermit`, 64 | 9659014 | `>=` | uids | 21 | 20 | NO |
| Q8 | `sn22-emission-295-20261224` | `SubtensorModule::Emission`, 22 | 9659014 | `>=` | rao | 295 000 000 000 | 294 529 544 828 | NO |
| Q9 | `taousdt-close-150-20261225` | Gate.io `TAO_USDT` close | — (candle 12/04) | `>=` | price_e8 | 15 000 000 000 | 14 340 000 000 (12/04) | candle not yet open → VOID at baseline |
| Q10 | `btcusdt-close-45000-20261225` | Gate.io `BTC_USDT` close | — (candle 12/04) | `>=` | price_e8 | 4 500 000 000 000 | 4 548 600 000 000 (12/04) | candle not yet open → VOID at baseline |

Every chain row is read at the same pinned block 9659014
(`0x4d0d…fdbc`); "—" means the row is settled by a closed exchange candle, not
a block. Settlement blocks are chosen by the time anchor in §2 and recorded in
the resolution with their own `block_number`/`block_hash`.

The price rows show VOID at the baseline on purpose: the settlement candle
(12/24) does not exist yet, so the only honest baseline read is the previous
closed candle. The settler returns `exchange_candle_missing`; the price
comparison itself is covered by a unit test with a matching, closed candle.

### Wave 2 (Q11–Q20)

Wave 2 opens after wave 1 closes and uses the same pinned baseline block
9659014. Chain rows resolve at the first block at/after 2026-12-31T00:00:00Z;
price rows use the daily candle opening 2026-12-31T00:00:00Z (closed
2027-01-01T00:00:00Z) and resolve at 2027-01-01T00:05:00Z.

| # | id | selector (pallet::item, netuid) | rule | unit | threshold | baseline | baseline result |
|---|---|---|---|---|---|---|---|
| Q11 | `sn42-uids-700-20261231` | `SubnetworkN`, 42 | `>=` | uids | 700 | 414 (cap 2500) | NO |
| Q12 | `sn58-uids-800-20261231` | `SubnetworkN`, 58 | `>=` | uids | 800 | 546 (cap 1024) | NO |
| Q13 | `sn64-validators-25-20261231` | `ValidatorPermit`, 64 | `>=` | uids | 25 | 20 | NO |
| Q14 | `sn11-validators-10-20261231` | `ValidatorPermit`, 11 | `>=` | uids | 10 | 8 | NO |
| Q15 | `sn18-emission-1500tao-20261231` | `Emission`, 18 | `>=` | rao | 1 500 000 000 000 | 1 476 008 230 302 | NO |
| Q16 | `sn34-emission-295p5tao-20261231` | `Emission`, 34 | `>=` | rao | 295 500 000 000 | 295 201 646 961 | NO |
| Q17 | `sn42-top1-emission-2500-20261231` | `Emission`, 42 | `>=` | bp | 2500 | 2313 | NO |
| Q18 | `sn18-top1-incentive-5500-20261231` | `Incentive`, 18 | `>=` | bp | 5500 | 5895 | YES |
| Q19 | `taousdt-close-160-20270101` | Gate.io `TAO_USDT` close | `>=` | price_e8 | 16 000 000 000 | 14 340 000 000 (12/04) | candle not yet open → VOID |
| Q20 | `btcusdt-close-48000-20270101` | Gate.io `BTC_USDT` close | `>=` | price_e8 | 4 800 000 000 000 | 4 548 600 000 000 (12/04) | candle not yet open → VOID |

Every chain row reads block 9659014. The growth question Q11 (netuid 42,
414 / 2,500) and Q12 (netuid 58, 546 / 1,024) both leave large headroom below
`MaxAllowedUids`; neither repeats the cap-hugging mistake from the original Q2.
Q19/Q20 thresholds are round numbers above the pinned 12/04 reference closes
(143.4 TAO and 45,486 USDT); the actual 12/31 candle does not exist at baseline
time, so the settler reports `exchange_candle_missing` by design.

The wave-2 baseline cross-check is the same command as wave 1 and covers all 20
files; `check_against_baseline` rejects a `uids` threshold above
`MaxAllowedUids` and recomputes every derived share. No new baseline artifact is
needed because every selector used by wave 2 already exists at block 9659014.

### Q1 — CADmind (netuid 42) reaches 450 registered UIDs

- Selector: `SubnetworkN[42]` (registered UIDs, integer).
- Rounding: exact count.
- Baseline block 9659014: 414; `MaxAllowedUids[42] = 2500`, so 450 is reachable.
- Equality at 450 = YES. VOID: `netuid_missing`, `storage_item_missing`.
- Why: 2,500-slot subnet at 414; growth is the open question.

### Q2 — subnet 58 (netuid 58) reaches 600 registered UIDs

- Selector: `SubnetworkN[58]`.
- Rounding: exact count.
- Baseline block 9659014: 546 and `MaxAllowedUids[58] = 1024`. The draft's
  netuid-130 question at 300 UIDs was structurally impossible; it is replaced.
  The maintainers chose netuid 58 at **600** UIDs, between the baseline and the cap, with
  headroom on both sides (9.9% above 546, 41.4% below 1,024).
- Equality at 600 = YES. Anything below 600 = NO.
- The baseline cross-check in `questions_v2.check_against_baseline` rejects any
  `uids` threshold above `MaxAllowedUids` before a question can go live.
- The title uses the chain netuid only; no subnet name is guessed.

### Q3 — Microtensor (netuid 129) reaches 250 registered UIDs

- Selector: `SubnetworkN[129]`; rounding exact; baseline block 9659014: 209, cap 256.
- Equality at 250 = YES. VOID: `netuid_missing`, `storage_item_missing`.

### Q4 — Yugos (netuid 34) top-1 emission share ≤ 50.00%

- Selector: `Emission[34]`; rounding half up; baseline block 9659014: 4571 bp.
- Equality at 5000 bp = YES. VOID: `netuid_missing`, `storage_item_missing` on
  `Emission`, `undefined_share` when `sum == 0`.

### Q5 — TrajectoryRL (netuid 11) top-1 emission share ≥ 45.00%

- Selector: `Emission[11]`; rounding half up; baseline block 9659014: 4296 bp.
- Equality at 4500 bp = YES; VOID as Q4.

### Q6 — Zeus (netuid 18) top-1 emission share ≤ 40.00%

- Selector: `Emission[18]`; rounding half up; baseline block 9659014: 3375 bp.
- Equality at 4000 bp = YES; VOID as Q4.

### Q7 — Chutes (netuid 64) reaches 21 validators

- Selector: `ValidatorPermit[64]`, **count of `true`**; rounding exact; baseline block 9659014. The vector is aligned
  with UIDs and its length equals `SubnetworkN[64] = 256`.
- Baseline at block 9659014: 20 (the draft's 20 is still true).
- Equality at 21 = YES. VOID: `netuid_missing`, `storage_item_missing` on
  `ValidatorPermit`.
- This is not "Number of active validators" or "validator slots"
  (`MaxAllowedValidators`); it is exactly the permit vector.

### Q8 — Desearch (netuid 22) keeps emission sum ≥ 295.0 TAO

- Selector: `Emission[22]` summed to rao; rounding exact; baseline block 9659014: 294.529544828 TAO.
- Equality at 295 000 000 000 rao = YES. VOID: `netuid_missing`,
  `storage_item_missing` on `Emission`.

### Q9 — TAO/USDT closes ≥ 150.00 on the 2026-12-24 candle

- Selector: Gate.io `TAO_USDT` `interval=1d`, `candle_open =
  2026-12-24T00:00:00Z`, field `close`, `must_be_closed = true`.
- Rounding: half up to price_e8. Threshold 15 000 000 000 e8. Equality = YES.
- Baseline reference: the 2026-12-04 candle closed at 143.4 (14 340 000 000).
- VOID: `exchange_candle_missing` (no candle after the 2h retry), or
  `exchange_candle_not_closed` (still open). An open candle is never a close.
- Why 12/24: the candle opens after reveals end, so the close cannot be watched
  before miners commit to revealing.

### Q10 — BTC/USDT closes ≥ 45,000.00 on the 2026-12-24 candle

- Same selector/interval/must_be_closed for `BTC_USDT`; rounding half up to
  price_e8; threshold 4 500 000 000 000 e8.
- Baseline reference: the 2026-12-04 candle closed at 45,486
  (4 548 600 000 000), so the threshold is live, not already decided.
- VOID: same two candle conditions.

### Wave 2 threshold basis

- **Q11 — netuid 42 reaches 700 UIDs (growth).** Baseline 414 / cap 2,500;
  700 is 69% above baseline and 1,800 below the cap, so both sides are
  reachable. VOID: `netuid_missing`, `storage_item_missing` on `SubnetworkN`.
- **Q12 — netuid 58 reaches 800 UIDs (growth).** Baseline 546 / cap 1,024; 800
  is 46% above baseline and 224 below the cap. Same VOID conditions.
- **Q13 — netuid 64 reaches 25 validator permits.** Baseline count(true) = 20
  out of 256; 25 is above baseline and far below the vector length. VOID:
  `netuid_missing`, `storage_item_missing` on `ValidatorPermit`.
- **Q14 — netuid 11 reaches 10 validator permits.** Baseline = 8 out of 256.
  Same VOID conditions.
- **Q15 — netuid 18 keeps at least 1,500 TAO emission sum.** Baseline
  1,476,008,230,302 rao; 1,500,000,000,000 rao is 1.6% above baseline. VOID:
  `netuid_missing`, `storage_item_missing` on `Emission`.
- **Q16 — netuid 34 keeps at least 295.5 TAO emission sum.** Baseline
  295,201,646,961 rao; 295,500,000,000 rao is 0.1% above baseline.
- **Q17 — netuid 42 raises top-1 emission share to 2,500 bp.** Baseline
  2,313 bp, so the threshold is 187 bp above baseline. VOID adds
  `undefined_share` when the emission sum is zero.
- **Q18 — netuid 18 keeps top-1 incentive share at 5,500 bp.** Baseline
  `Incentive` share 5,895 bp (`max 38,624`, `sum 65,515`), so 5,500 is 395 bp
  below baseline. This is the only wave-2 question on the Incentive vector; it
  is labelled explicitly and never mixed with an Emission threshold.
- **Q19 — TAO/USDT closes at or above 160.00.** Pinned 12/04 reference close
  143.4 (14,340,000,000 e8); threshold 16,000,000,000 e8 is a round level above
  the reference. The 12/31 candle is the only settlement source.
- **Q20 — BTC/USDT closes at or above 48,000.00.** Pinned 12/04 reference close
  45,486 (4,548,600,000,000 e8); threshold 4,800,000,000,000 e8 is above the
  reference. Same candle VOID conditions.

## 7. Machine settlement

Validate the twenty files and settle them against the pinned baseline:

```sh
PYTHONPATH=src python -m taotell.mechanism.cli questions-v2 \
  --dir data/questions \
  --baseline data/baselines/mainnet/9659014.json
```

Result on 2026-12-05 (all twenty validated; wave-1 and wave-2 chain questions
settle against block 9659014, while all four price questions correctly VOID
because their settlement candles do not exist yet):

```text
sn42-uids-450-20261224                 414 uids      0
sn58-uids-600-20261224                  546 uids      0
sn129-uids-250-20261224                209 uids      0
sn34-top1-emission-5000-20261224      4571 bp        1
sn11-top1-emission-4500-20261224      4296 bp        0
sn18-top1-emission-4000-20261224      3375 bp        1
sn64-validators-21-20261224             20 uids      0
sn22-emission-295-20261224       294529544828 rao     0
taousdt-close-150-20261225          VOID exchange_candle_missing
btcusdt-close-45000-20261225        VOID exchange_candle_missing
sn42-uids-700-20261231                 414 uids      0
sn58-uids-800-20261231                 546 uids      0
sn64-validators-25-20261231             20 uids      0
sn11-validators-10-20261231              8 uids      0
sn18-emission-1500tao-20261231 1476008230302 rao     0
sn34-emission-295p5tao-20261231 295201646961 rao     0
sn42-top1-emission-2500-20261231      2313 bp        0
sn18-top1-incentive-5500-20261231     5895 bp        1
taousdt-close-160-20270101          VOID exchange_candle_missing
btcusdt-close-48000-20270101        VOID exchange_candle_missing
```

Question files are plain schema-2 JSON, not v1 sealed artifacts; they are
validated and settled by `questions-v2`. The official registry directory holds 30 files: the twenty tournament questions
above plus the ten daily questions in §10. Signed live/demo artifacts live under `data/demo/` and are
verified separately with `--data data/demo verify --all`. The archived v1 demo
under `data/archive/v1` still verifies with
`--data data/archive/v1 verify --all`.

Tests:

```sh
PYTHONPATH=src python -m pytest tests/mechanism/test_questions_v2.py tests/mechanism/test_baseline_v2.py -q
# the full suite passes; the only skips are the live-chain checks
uv run pytest -q
```

The chain state at block 9659014 is served by
`wss://archive.chain.opentensor.ai:443`; the default entrypoint has pruned it.
The offline test recomputes every derived value from the committed artifact, so
the settlement path is still covered without network.

## 8. Contract deltas that need maintainer approval

These are deliberate, small extensions to `docs/interfaces.md` v2; none are
implemented in `docs/interfaces.md` or the v1 pipeline yet.

1. **`resolution_rule.kind = formula` carries `unit`, `op`, `threshold`.**
   v2 §1 defines formula as `{name, args}` only, which cannot express the
   comparison. The questions use `{kind, name, unit, op, threshold, args}`;
   the formula registry fixes the item and unit, and `args` is `{}`.
2. **Candle anchor shape.** Price questions use
   `resolution_anchor = {kind: "candle", candle_open, must_be_closed: true}`,
   matching v2's exchange anchor prose. v2 §1 only shows the chain anchor.
3. **`chain_id = "mainnet"`.** These questions are about real mainnet subnets;
   v2's example uses `"test"`. `chain_id` remains a string and is inside the
   signed payloads. The four price questions also declare the top-level
   `chain_id: "mainnet"` (contract v2 §1, record domain) so their signed records
   name a network even though the value comes from Gate.io; the field was added
   while the questions were still `draft`, before `open`.
4. **Price questions settle one day after the chain questions** so the candle
   opens after reveals end. If the maintainers want a single settle date, the price
   questions must move to a candle that opens after `reveal_ends_at` on the
   same day (impossible for a daily close) or accept partial observability.
5. **VOID predicates beyond `netuid_missing`:** `storage_item_missing`,
   `undefined_share`, `exchange_candle_missing`,
   `exchange_candle_not_closed`. All are structured and machine-checkable.
6. **Baseline artifact seal.** `data/baselines/*.json` uses the v1-style
   canonical-JSON `sha256` seal (the only storage code implemented today), not
   the v2 signed record envelope. If G2 requires signed v2 records, this is a
   migration, not a silent change.
7. **Q2 moved to netuid 58.** Netuid 130 is at its 256-UID cap, so the
   300-UID growth question was impossible. Netuid 58 has 546 / 1,024 at the
   same pinned block; the approved threshold is 600 UIDs.

## 9. Not in this change

- No rewrite of the v1 commit/reveal/scoring pipeline to v2 fixed point,
  signatures, or record envelopes. The twenty questions are a registry + baseline
  + settlement-selector deliverable; v2 scoring is the next mechanism task.
- No edits to `docs/interfaces.md`, `docs/questions.md`, `web/`, or
  `subnet/`.
- `docs/mechanism.md` keeps the v1 mechanism description and gains a v2
  selector section with the same formulas and worked examples.

## 10. The daily round

A second series runs beside the two tournament waves: two questions open each
day at 00:05Z, close at 12:00Z, reveal until 13:00Z and resolve at 15:00Z the
same day. Each file carries `"series": "daily"`, so the board gives it a
`Daily · 9 Dec 2026` group instead of a wave number.

The daily questions read testnet netuid 674 (`resolution_source.chain_id: "test"`,
`resolution_anchor.chain_id: "test"`) and use the same v2 schema, formula
registry and VOID conditions as the tournament questions. Thresholds are set
against the G2 testnet block 8600468 (`docs/evidence/g2/data/snapshots/test/8600468.json`),
which holds 4 registered UIDs of a 256 cap, 1 validator permit, 295.201647079
TAO of emission and a 5,000 bp top-1 emission share:

| id | selector | rule | unit | threshold | block 8600468 | baseline result |
|---|---|---|---|---|---|---|
| `sn674-uids-8-20261209` | `SubnetworkN`, 674 | `>=` | uids | 8 | 4 (cap 256) | NO |
| `sn674-emission-300-20261209` | `Emission`, 674, `emission_sum_rao` | `>=` | rao | 300 000 000 000 | 295 201 647 079 | NO |
| `sn674-validators-2-20261210` | `ValidatorPermit`, 674, `validator_permit_true_count` | `>=` | uids | 2 | 1 | NO |
| `sn674-top1-emission-4500-20261210` | `Emission`, 674, `emission_top1_share_bp` | `<=` | bp | 4500 | 5000 | NO |

Both sides stay reachable at every row: 8 UIDs is a doubling inside a 256-slot
cap, 300 TAO is 1.6% above the current emission sum, a second validator is one
registration away from the single permit, and a 4,500 bp top-1 share needs only
a little dilution from the current 5,000 bp. None of the four is already decided
by the block the files were written from.

### The resumed daily round (14–16 December)

The series stopped after 10 December because no further question files were
written, so the board carried no live daily round for three days. Six more daily
questions reopen it: two per day for 14, 15 and 16 December, same window
(00:05Z open, 12:00Z close, 13:00Z reveals end, 15:00Z resolve) and the same
testnet netuid 674 sources. Thresholds are set against the finalized testnet
head at block 8646398 (read 2026-12-12): 7 registered UIDs of a 256 cap, 7
validator permits, 295.201647103 TAO of emission and an 8,618 bp top-1 emission
share.

| id | selector | rule | unit | threshold | block 8646398 | at the head |
|---|---|---|---|---|---|---|
| `sn674-top1-emission-8700-20261214` | `Emission`, 674, `emission_top1_share_bp` | `<=` | bp | 8700 | 8618 | 82 bp of room |
| `sn674-uids-8-20261214` | `SubnetworkN`, 674 | `>=` | uids | 8 | 7 (cap 256) | one registration short |
| `sn674-validators-7-20261215` | `ValidatorPermit`, 674, `validator_permit_true_count` | `>=` | uids | 7 | 7 | at the line |
| `sn674-emission-295p2-20261215` | `Emission`, 674, `emission_sum_rao` | `>=` | rao | 295 200 000 000 | 295 201 647 103 | 0.0016 TAO of room |
| `sn674-top1-emission-8900-20261216` | `Emission`, 674, `emission_top1_share_bp` | `<=` | bp | 8900 | 8618 | 282 bp of room |
| `sn674-uids-7-20261216` | `SubnetworkN`, 674 | `>=` | uids | 7 | 7 (cap 256) | at the line |

The two top-1 share rows are the ones that genuinely drift: the share settled at
8,402 bp on 9 December and 8,500 bp on 10 December and read 8,618 bp on 12
December, so 8,700 bp on 14 December and 8,900 bp on 16 December sit inside a
few days of the observed movement. The count rows straddle 7 at the line: a
single deregistration turns them to NO and a single registration is what the
8-UID row on 14 December is waiting for. The emission row is the
finest threshold the daily naming convention has used so far (295.2 rather
than 295 or 300 TAO), 0.0016 TAO below the current sum.

The daily files are ordinary registry questions, so the same validation applies:

```sh
PYTHONPATH=src python -m taotell.mechanism.cli questions-v2 --dir data/questions
```

The mainnet baseline at block 9659014 does not contain netuid 674, so
`questions-v2 --baseline data/baselines/mainnet/9659014.json` checks and settles
the twenty tournament questions and lists the ten daily ids under
`baseline_skipped`; that is the honest cross-check boundary, not a pass.
