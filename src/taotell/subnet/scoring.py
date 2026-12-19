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

BP_DENOMINATOR = 10000
HALF_LIFE_DAYS = Decimal(14)
DECAY_PRECISION = 50
MIN_FINALIZED_QUESTIONS = 5
# 50/50 (p = 5000 bp) is the no-information baseline: Brier = 2500 bp,
# score = 7500 bp. Only strictly better-than-chance skill earns weight.
NO_INFORMATION_SCORE_BP = 7500
MIN_DECAYED_SCORE_BP = NO_INFORMATION_SCORE_BP + 1
# Legacy constant kept for the standalone cap helper below; aggregate_weights
# does not apply any identity-based cap (any cap can be evaded by splitting).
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
    """Non-negative linear stake in rao (no per-hotkey or per-coldkey cap)."""
    return max(0, int(stake_rao))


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
    """Skill above the 50/50 floor times linear effective stake.

    ``max(0, (decayed_score_bp - 7500) * stake_tao)``. The floor is strict: a
    50/50 forecast (score 7500 bp) and anything worse earn 0. Linear stake is
    Sybil-neutral: with no identity-based cap, splitting one hotkey or coldkey
    into many with the same total stake and skill yields the same total raw
    weight, unlike the old concave sqrt(stake) or capped variants.
    """
    stake_tao = effective_stake_rao(stake_rao) // 10**9
    if decayed <= NO_INFORMATION_SCORE_BP or stake_tao <= 0:
        return 0
    return (decayed - NO_INFORMATION_SCORE_BP) * stake_tao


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
    """Legacy standalone per-coldkey cap helper (not used by aggregate_weights).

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
    clusters: list[list[str]] = field(default_factory=list)
    # Weight not assignable to skill-qualified miners; the caller routes this to
    # the subnet burn target (UID 0) when burn_hotkey is supplied. The amount is
    # preserved here even after routing so reports show the actual burn.
    burn_bp: int = 0
    burn_target: str | None = None


def _forecast_signature(rows: list[ScoreRow]) -> tuple[tuple[str, int], ...]:
    """Exact forecast/score vector used for the minimal clone-cluster discount."""
    return tuple(sorted((row.question_id, int(row.score_bp)) for row in rows))


def _apply_cluster_discount(
    raw: dict[str, int],
    by_miner: dict[str, list[ScoreRow]],
) -> tuple[dict[str, int], list[list[str]]]:
    """Cap a homogeneous clone cluster at its strongest member's raw weight.

    Miners with identical per-question score vectors are grouped. The cluster's
    combined raw weight is scaled down so it never exceeds the largest single
    member's raw weight: N identical clones cannot earn N times one copy. This is
    a minimal exact-vector implementation; statistical near-clone clustering is
    deliberately not claimed.
    """
    groups: dict[tuple[tuple[str, int], ...], list[str]] = {}
    for hotkey, value in raw.items():
        if value <= 0:
            continue
        groups.setdefault(_forecast_signature(by_miner[hotkey]), []).append(hotkey)
    adjusted = dict(raw)
    clusters: list[list[str]] = []
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort()
        cluster_total = sum(adjusted[hotkey] for hotkey in members)
        cluster_cap = max(adjusted[hotkey] for hotkey in members)
        if cluster_total <= cluster_cap:
            continue
        clusters.append(members)
        for hotkey in members:
            adjusted[hotkey] = (adjusted[hotkey] * cluster_cap) // cluster_total
    clusters.sort()
    return adjusted, clusters


def aggregate_weights(
    rows: list[ScoreRow],
    now: datetime,
    *,
    total_bp: int = BP_DENOMINATOR,
    burn_hotkey: str | None = None,
) -> WeightResult:
    """Eligibility, decay, linear stake weighting, clone discount, u16 encoding.

    A miner is eligible only after 5 finalized questions and a decayed score
    strictly above the 50/50 no-information score (7500 bp). Weight above the
    floor is multiplied by linear stake with no identity-based cap. Any
    unallocated weight (typically when no miner clears the floor) is reported in
    ``burn_bp`` and, when ``burn_hotkey`` is supplied, assigned to that burn
    target (the validator's UID 0 hotkey) so the vector still sums to
    ``total_bp`` while ``burn_bp`` keeps the amount actually burned.
    """
    by_miner: dict[str, list[ScoreRow]] = {}
    for row in rows:
        by_miner.setdefault(row.miner_hotkey, []).append(row)

    result = WeightResult()
    raw: dict[str, int] = {}
    for hotkey, miner_rows in sorted(by_miner.items()):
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
        result.eligible.append(hotkey)
        raw[hotkey] = raw_weight_bp(decayed, latest.stake_rao)

    adjusted, result.clusters = _apply_cluster_discount(raw, by_miner)
    if any(value > 0 for value in adjusted.values()):
        result.weights_bp = normalize_bp(adjusted, total_bp)
    else:
        result.weights_bp = {}

    result.burn_bp = max(0, total_bp - sum(result.weights_bp.values()))
    if burn_hotkey and result.burn_bp > 0:
        result.weights_bp[burn_hotkey] = (
            result.weights_bp.get(burn_hotkey, 0) + result.burn_bp
        )
        result.burn_target = burn_hotkey

    result.u16 = {hotkey: to_u16(weight) for hotkey, weight in result.weights_bp.items()}
    return result
