# First 10 Questions

> DRAFT — not frozen. The P0 review found blockers: Q2 is above the 256 UID cap, the chain field names are not storage items, and the close/reveal/settle order is unsafe. See `reviews/P0-review.md`. A corrected `docs/questions-v2.md` is being produced by the mechanism owner; do not implement this file.

Status: awaiting owner approval · baselines from the 2026-12-04 scan (132 subnets) and Gate.io quotes on 2026-12-06

## Shared rules (all ten questions)

- All times are UTC.
- Open: 2026-12-07 00:00; close: 2026-12-12 23:59; settle: 2026-12-13 00:00 (snapshot within ±30 minutes).
- Chain questions settle from the daily scan snapshot at 00:00 UTC; the field and netuid are fixed; the snapshot file and sha256 are published.
- Price questions settle from the Gate.io spot daily candle whose open time is 2026-12-12 00:00 UTC; use the `close` value.
- Equality counts as YES.
- If the subnet is deregistered before settlement, the question is VOID: no score, no minimum-question count.
- Missing snapshot or missing candle: retry for 2 hours; still missing → VOID.
- Dispute window: 24 hours; scores freeze during a dispute; the operator reviews and publishes a ruling.
- One submission per question; re-commit before close; reveal within 30 minutes after close.

## The ten questions

| # | Question | Field | Threshold | 12/04 baseline | Category | Internal prior |
|---|---|---|---|---|---|---|
| Q1 | Will CADmind reach 450 registered miners by 12/13? | `registered_miners` netuid 42 | ≥ 450 | 409 | subnet growth | ~55% |
| Q2 | Will sha reach 300 registered miners by 12/13? | `registered_miners` netuid 130 | ≥ 300 | 252 | subnet growth | ~40% |
| Q3 | Will Microtensor reach 250 registered miners by 12/13? | `registered_miners` netuid 129 | ≥ 250 | 187 | subnet growth | ~45% |
| Q4 | Will Yugos keep its top-miner earnings share at or above 0.80? | `top1_of_earning` netuid 34 | ≥ 0.80 | 0.85 | concentration | ~65% |
| Q5 | Will TrajectoryRL's top-miner earnings share fall to 0.50 or below? | `top1_of_earning` netuid 11 | ≤ 0.50 | 0.42 | concentration | ~55% |
| Q6 | Will Zeus keep its top-miner earnings share at or above 0.50? | `top1_of_earning` netuid 18 | ≥ 0.50 | 0.565 | concentration | ~50% |
| Q7 | Will Chutes reach 21 validators by 12/13? | `validators` netuid 64 | ≥ 21 | 20 | validators | ~65% |
| Q8 | Will Desearch keep emission_total at or above 295.0? | `emission_total` netuid 22 | ≥ 295.0 | 294.5 | emission | ~35% |
| Q9 | Will TAO/USDT close at or above 150.00 on 12/12? | Gate.io `TAO_USDT` daily close | ≥ 150.00 | 143.42 (12/06) | price | ~30% |
| Q10 | Will BTC/USDT close at or above 45,000 on 12/12? | Gate.io `BTC_USDT` daily close | ≥ 45,000 | 43,583.6 (12/06) | price | ~45% |

Internal priors are only for pre-launch discrimination checks. They are not shown to miners and not part of the product.

## Per-question rules

### Q1 — CADmind miners ≥ 450

- Why: CADmind has 2,129 free slots; it grew from 365 to 409 between 12/01 and 12/03. A clean "new subnet filling up" sample.
- Settle: `netuid=42` `registered_miners` ≥ 450 → YES.
- Edges: exactly 450 = YES; deregistered = VOID; missing 42 = VOID after a 2-hour retry.

### Q2 — sha miners ≥ 300

- Why: sha appeared in the scan on 12/01 and grew 151 → 193 → 252; growth may slow.
- Settle: `netuid=130` `registered_miners` ≥ 300 → YES.
- Edges: same as Q1.

### Q3 — Microtensor miners ≥ 250

- Why: Microtensor grew 45 → 88 → 143 → 187; one of the fastest new subnets.
- Settle: `netuid=129` `registered_miners` ≥ 250 → YES.
- Edges: same as Q1.

### Q4 — Yugos top-miner share ≥ 0.80

- Why: Yugos `top1_of_earning` jumped between 0.85 / 0.893 / 1.0; concentration is unstable.
- Settle: `netuid=34` `top1_of_earning` ≥ 0.80 → YES.
- Edges: exactly 0.80 = YES; missing field = VOID.

### Q5 — TrajectoryRL top-miner share ≤ 0.50

- Why: TrajectoryRL fell from 0.667 to 0.42, then bounced to 0.6; direction is open.
- Settle: `netuid=11` `top1_of_earning` ≤ 0.50 → YES.
- Edges: exactly 0.50 = YES; missing field = VOID.

### Q6 — Zeus top-miner share ≥ 0.50

- Why: Zeus moved 0.396 / 0.325 / 0.413 → 0.565; whether it holds 0.50 is open.
- Settle: `netuid=18` `top1_of_earning` ≥ 0.50 → YES.
- Edges: exactly 0.50 = YES; missing field = VOID.

### Q7 — Chutes validators ≥ 21

- Why: Chutes validators grew 16 → 17 → 18 → 20; one of the few large subnets adding validators.
- Settle: `netuid=64` `validators` ≥ 21 → YES.
- Edges: exactly 21 = YES; deregistered = VOID.

### Q8 — Desearch emission_total ≥ 295.0

- Why: Desearch `emission_total` drifted from 294.9 to 294.5; a trend question.
- Settle: `netuid=22` `emission_total` ≥ 295.0 → YES.
- Edges: exactly 295.0 = YES; missing field = VOID.

### Q9 — TAO/USDT close ≥ 150.00

- Why: TAO is 143.42, 24h high 148.71 — one step from 150; the most intuitive general question.
- Settle: Gate.io `TAO_USDT`, candle open time 2026-12-12T00:00:00Z, `close` ≥ 150.00 → YES.
- Edges: exactly 150.00 = YES; missing candle after 2 hours = VOID; exchange halt = VOID.

### Q10 — BTC/USDT close ≥ 45,000

- Why: BTC is 43,583.6, 24h high 48,339.3 — volatile; a familiar reference question.
- Settle: Gate.io `BTC_USDT`, candle open time 2026-12-12T00:00:00Z, `close` ≥ 45,000 → YES.
- Edges: exactly 45,000 = YES; missing candle / halt = VOID.

## Question quality check

- All ten are machine-settleable; no human judgment.
- None is 0% or 100% at open.
- Q1–Q3 are all "does growth continue"; Q4–Q6 are all "concentration". They are correlated. The first version accepts this and does not present them as independent samples.
- Price questions use one source (Gate.io) for simple settlement. Multi-source cross-checks would add dispute cost; not recommended for v1.
