"""Integer scoring and weight aggregation (contract v2 §6).

All arithmetic is fixed point: basis points in, basis points out. The only
non-integer intermediate is the 14-day half-life decay, computed with
:class:`decimal.Decimal` at a fixed precision so two machines agree on the
result.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext
from math import isqrt

BP_DENOMINATOR = 10000
HALF_LIFE_DAYS = Decimal(14)
DECAY_PRECISION = 50
MIN_FINALIZED_QUESTIONS = 5
MIN_DECAYED_SCORE_BP = 5000
STAKE_CAP_RAO = 10_000 * 10**9
PER_COLDKEY_CAP_BP = 2000
U16_MAX = 65535


def brier_bp(probability_bp: int, outcome: int) -> int:
    """``((p - outcome*10000)^2 + 5000) / 10000``, round half up."""
    if outcome not in (0, 1):
        raise ValueError("outcome must be 0 or 1")
    if not 0 <= probability_bp <= BP_DENOMINATOR:
        raise ValueError("probability_bp must be within 0..10000")
    delta = probability_bp - outcome * BP_DENOMINATOR
    return (delta * delta + 5000) // BP_DENOMINATOR


def score_bp(probability_bp: int, outcome: int) -> int:
    return BP_DENOMINATOR - brier_bp(probability_bp, outcome)


def effective_stake_rao(stake_rao: int) -> int:
    return max(0, min(int(stake_rao), STAKE_CAP_RAO))


def _decay_weight(age_days: Decimal) -> Decimal:
    if age_days <= 0:
        return Decimal(1)
    with localcontext() as context:
        context.prec = DECAY_PRECISION
        return Decimal(2) ** (-age_days / HALF_LIFE_DAYS)


def decayed_score_bp(rows: list[ScoreRow], now: datetime) -> int:
    """Age-weighted mean score, rounded half up to basis points."""
    if not rows:
        raise ValueError("decayed_score_bp needs at least one row")
    numerator = Decimal(0)
    denominator = Decimal(0)
    for row in rows:
        age_days = Decimal((now - row.finalized_at).total_seconds()) / Decimal(86400)
        weight = _decay_weight(age_days)
        numerator += Decimal(row.score_bp) * weight
        denominator += weight
    with localcontext() as context:
        context.prec = DECAY_PRECISION
        value = numerator / denominator
    return int(value.quantize(Decimal(1), rounding=ROUND_HALF_UP))


def raw_weight_bp(decayed: int, stake_rao: int) -> int:
    """``max(0, (decayed_score_bp - 5000) * isqrt(effective_stake_tao))``."""
    stake_tao = effective_stake_rao(stake_rao) // 10**9
    return max(0, (decayed - MIN_DECAYED_SCORE_BP) * isqrt(stake_tao))


def normalize_bp(raw: dict[str, int], total_bp: int = BP_DENOMINATOR) -> dict[str, int]:
    """Scale non-negative integers so they sum to ``total_bp`` (half up)."""
    positive = {key: max(0, int(value)) for key, value in raw.items()}
    grand = sum(positive.values())
    if grand <= 0:
        return {key: 0 for key in positive}
    scaled = {
        key: (value * total_bp + grand // 2) // grand for key, value in positive.items()
    }
    drift = total_bp - sum(scaled.values())
    if drift:
        # Give or take the rounding drift in the order of the largest weights so
        # the result is exactly ``total_bp`` regardless of dict ordering.
        order = sorted(positive, key=lambda key: (-positive[key], key))
        step = 1 if drift > 0 else -1
        for index in range(abs(drift)):
            key = order[index % len(order)]
            scaled[key] += step
    return scaled


def cap_per_coldkey(
    weights: dict[str, int],
    coldkey_of: dict[str, str],
    cap_bp: int = PER_COLDKEY_CAP_BP,
    total_bp: int = BP_DENOMINATOR,
) -> dict[str, int]:
    """Hard per-coldkey cap: no group ever exceeds ``cap_bp``.

    Excess from over-cap groups is spread over miners whose coldkey still has
    room. When every coldkey is at the cap (fewer than five coldkeys competing
    for 10000 bp) the result sums to *less* than ``total_bp`` — the cap wins over
    normalization. A hotkey without a coldkey mapping is an error, never a
    silent fallback to the hotkey itself.
    """
    missing = sorted(hotkey for hotkey in weights if hotkey not in coldkey_of)
    if missing:
        raise ValueError(f"coldkey missing for {len(missing)} hotkey(s): {', '.join(missing)}")
    weights = {hotkey: max(0, int(value)) for hotkey, value in weights.items()}
    groups: dict[str, list[str]] = {}
    for hotkey in weights:
        groups.setdefault(coldkey_of[hotkey], []).append(hotkey)

    held = {coldkey: sum(weights[h] for h in members) for coldkey, members in groups.items()}
    excess = 0
    for coldkey, members in groups.items():
        if held[coldkey] > cap_bp:
            scaled = normalize_bp({h: weights[h] for h in members}, cap_bp)
            excess += held[coldkey] - sum(scaled.values())
            weights.update(scaled)
            held[coldkey] = sum(scaled.values())

    guard = 0
    while excess > 0 and guard < 8:
        guard += 1
        room = {
            h: cap_bp - held[coldkey_of[h]]
            for h in weights
            if weights[h] > 0 and held[coldkey_of[h]] < cap_bp
        }
        if not room:
            break
        available = sum(room.values())
        give = min(excess, available)
        shares = normalize_bp({h: weights[h] for h in room}, give)
        placed = 0
        for hotkey, share in shares.items():
            grant = min(share, room[hotkey])
            weights[hotkey] += grant
            held[coldkey_of[hotkey]] += grant
            placed += grant
        if placed == 0:
            break
        excess -= placed
    return weights


def to_u16(weight_bp: int) -> int:
    """On-chain weight: ``round(weight_bp * 65535 / 10000)``, half up."""
    return (int(weight_bp) * U16_MAX + BP_DENOMINATOR // 2) // BP_DENOMINATOR


@dataclass(frozen=True)
class ScoreRow:
    """One finalized score for one miner on one question."""

    question_id: str
    miner_hotkey: str
    coldkey: str
    score_bp: int
    finalized_at: datetime
    stake_rao: int


@dataclass
class WeightResult:
    weights_bp: dict[str, int] = field(default_factory=dict)
    u16: dict[str, int] = field(default_factory=dict)
    eligible: list[str] = field(default_factory=list)
    not_ranked: list[str] = field(default_factory=list)
    decayed_score_bp: dict[str, int] = field(default_factory=dict)


def aggregate_weights(
    rows: list[ScoreRow],
    now: datetime,
    *,
    total_bp: int = BP_DENOMINATOR,
) -> WeightResult:
    """Eligibility, decay, stake weighting, coldkey cap, u16 encoding."""
    by_miner: dict[str, list[ScoreRow]] = {}
    for row in rows:
        by_miner.setdefault(row.miner_hotkey, []).append(row)

    result = WeightResult()
    raw: dict[str, int] = {}
    for hotkey, miner_rows in by_miner.items():
        questions = {row.question_id for row in miner_rows}
        if len(questions) < MIN_FINALIZED_QUESTIONS:
            result.not_ranked.append(hotkey)
            continue
        decayed = decayed_score_bp(miner_rows, now)
        result.decayed_score_bp[hotkey] = decayed
        if decayed < MIN_DECAYED_SCORE_BP:
            result.not_ranked.append(hotkey)
            continue
        latest = max(miner_rows, key=lambda row: row.finalized_at)
        raw[hotkey] = raw_weight_bp(decayed, latest.stake_rao)
        result.eligible.append(hotkey)

    if not result.eligible:
        return result

    coldkey_of = {row.miner_hotkey: row.coldkey for row in rows}
    if sum(raw.values()) <= 0:
        equal = normalize_bp({hotkey: 1 for hotkey in result.eligible}, total_bp)
        result.weights_bp = cap_per_coldkey(equal, coldkey_of, total_bp=total_bp)
    else:
        normalized = normalize_bp(raw, total_bp)
        result.weights_bp = cap_per_coldkey(normalized, coldkey_of, total_bp=total_bp)

    result.u16 = {hotkey: to_u16(weight) for hotkey, weight in result.weights_bp.items()}
    return result
