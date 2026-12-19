"""Question factory: a round's questions as a pure function of chain state.

Nobody writes questions. At a round's open anchor block the factory selects the
subnets that receive the most emission and asks, for each metric family, where
the metric will be relative to a ladder of thresholds:

    "Will <metric> of subnet N be at or above X at the first block at or after T?"

Every metric is defined from storage values at one pinned block, in integers:

    pool_price        SubnetTAO * 10^9 // SubnetAlphaIn              rao per alpha
    moving_price      SubnetMovingPrice.bits * 10^9 >> 32            rao per alpha
                      (the on-chain price EMA; the lowest moving price among
                      non-immune subnets is the next subnet to be deregistered)
    tao_in_emission   SubnetTaoInEmission                            rao per block
    tao_reserve       SubnetTAO                                      rao (pool depth)

so an outcome is a storage read and one integer comparison.

Thresholds sit at fixed multiples of the metric's own recent volatility on that
subnet (the median absolute relative change over the same horizon), so every
question is informative by construction: the ladder is narrow for a quiet
subnet and wide for a volatile one. Five rungs per (subnet, family) trace the
forecast distribution; the mean Brier score over a ladder is a discretised CRPS.

The public reference forecast for a rung is its historical base rate: how often
questions of that family on that rung resolved YES so far, shrunk toward a
fixed prior. It is calibrated and carries no information about any particular
subnet, which is exactly what a miner has to add.

Why these families. On 27 days of mainnet history (``data/oracle/backtest``) a
walk-forward model beats the base rate by about 25% on the moving price, 2-5%
on emission and pool depth, and not at all on the spot price. The spot family
stays in as the honest hard case: a miner with no private information should
abstain there, and abstaining costs nothing.

Inputs are *sections*: ``{"chain", "block", "hash", "timestamp_ms", "subnets":
{netuid: {"tao", "alpha", "moving_price_bits", "tao_in_emission",
"registered_at"}}}`` with raw integer chain values.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

from taotell.oracle.contribution import floor_div
from taotell.oracle.rounds import Schedule, iso
from taotell.oracle.sheet import MAX_QUESTIONS

RAO = 10**9
PPM = 10**6
HOUR = 3600

# (label, multiple of the volatility scale in tenths, prior P(YES) in basis points)
RUNGS: tuple[tuple[str, int, int], ...] = (
    ("m25", -25, 9100),
    ("m08", -8, 6900),
    ("z00", 0, 4200),
    ("p08", 8, 1900),
    ("p25", 25, 600),
)
RUNG_ORDER = {label: index for index, (label, _, _) in enumerate(RUNGS)}
RUNG_PRIOR = {label: prior for label, _, prior in RUNGS}
RUNG_TENTHS = {label: tenths for label, tenths, _ in RUNGS}

# metric -> (short code used in question ids, unit)
METRICS: dict[str, tuple[str, str]] = {
    "pool_price": ("px", "rao per alpha"),
    "moving_price": ("mp", "rao per alpha"),
    "tao_in_emission": ("em", "rao per block"),
    "tao_reserve": ("tr", "rao"),
}


def metric_value(metric: str, subnet: dict | None) -> int | None:
    """The metric from one subnet row of a section, or None when undefined."""
    if not subnet:
        return None
    tao, alpha = int(subnet.get("tao") or 0), int(subnet.get("alpha") or 0)
    if metric == "pool_price":
        return tao * RAO // alpha if tao > 0 and alpha > 0 else None
    if metric == "moving_price":
        bits = int(subnet.get("moving_price_bits") or 0)
        return (bits * RAO) >> 32 if bits > 0 else None
    if metric == "tao_in_emission":
        value = int(subnet.get("tao_in_emission") or 0)
        return value if value > 0 else None
    if metric == "tao_reserve":
        return tao if tao > 0 else None
    raise ValueError(f"unknown metric {metric}")


def pool_price(subnet: dict | None) -> int | None:
    return metric_value("pool_price", subnet)


@dataclass(frozen=True)
class FactoryParams:
    subnets: int = 16  # top-N by TAO-in emission at the open anchor
    # (metric, horizon in seconds); a horizon must be one of the schedule's.
    families: tuple[tuple[str, int], ...] = (
        ("moving_price", 24 * HOUR),
        ("tao_in_emission", 6 * HOUR),
        ("tao_in_emission", 24 * HOUR),
        ("tao_reserve", 24 * HOUR),
        ("pool_price", 24 * HOUR),
    )
    min_samples: int = 8  # changes needed to estimate a volatility scale
    lookback_rounds: int = 28  # 7 days of 6-hour rounds
    min_scale_ppm: int = 500  # 0.05%
    max_scale_ppm: int = 250000  # 25%
    prior_weight: int = 100  # pseudo-observations behind each rung prior
    min_reference_bp: int = 300
    max_reference_bp: int = 9700


DEFAULT_FACTORY = FactoryParams()


@dataclass(frozen=True)
class Question:
    id: str
    round_index: int
    netuid: int
    registered_at: int  # the subnet occupying this netuid; a re-registration voids the question
    metric: str
    horizon: int  # seconds from close to resolution
    rung: str
    base_value: int  # the metric at the open anchor
    scale_ppm: int  # the metric's volatility scale on this subnet for this horizon
    threshold: int  # YES iff the metric at the resolve anchor >= threshold
    reference_bp: int
    resolves_at: int  # Unix seconds
    batch: str

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict) -> Question:
        return cls(**{name: data[name] for name in cls.__dataclass_fields__})

    @property
    def family(self) -> str:
        return family_key(self.metric, self.horizon)

    @property
    def base_rate_key(self) -> str:
        return f"{self.family}:{self.rung}"


def family_key(metric: str, horizon: int) -> str:
    return f"{metric}:{horizon}"


def _median(values: list[int]) -> int:
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[middle]
    return (ordered[middle - 1] + ordered[middle]) // 2


def history_values(
    metric: str, netuid: int, registered_at: int, sections: list[dict]
) -> list[int | None]:
    """The metric at each section, None where it is undefined or the netuid
    was occupied by a different subnet."""
    key = str(netuid)
    values: list[int | None] = []
    for section in sections:
        row = section["subnets"].get(key)
        if not row or int(row.get("registered_at") or 0) != registered_at:
            values.append(None)
        else:
            values.append(metric_value(metric, row))
    return values


def volatility_scale(
    metric: str,
    netuid: int,
    registered_at: int,
    sections: list[dict],
    lag: int,
    params: FactoryParams = DEFAULT_FACTORY,
) -> int | None:
    """Median absolute relative change of the metric over ``lag`` rounds, in ppm.

    ``sections`` are consecutive round-open sections, oldest first, ending with
    the current round. Returns None when there are fewer than ``min_samples``
    usable pairs.
    """
    values = history_values(
        metric, netuid, registered_at, sections[-(params.lookback_rounds + 1) :]
    )
    changes = [
        abs(values[index] - values[index - lag]) * PPM // values[index - lag]
        for index in range(lag, len(values))
        if values[index] is not None and values[index - lag] is not None
    ]
    if len(changes) < params.min_samples:
        return None
    return min(params.max_scale_ppm, max(params.min_scale_ppm, _median(changes)))


def select_subnets(section: dict, params: FactoryParams = DEFAULT_FACTORY) -> list[int]:
    """Top subnets by TAO-in emission at the open anchor (ties: lower netuid first)."""
    ranked = sorted(
        (-int(row.get("tao_in_emission") or 0), int(netuid))
        for netuid, row in section["subnets"].items()
        if int(netuid) != 0 and pool_price(row) is not None
    )
    return [netuid for _, netuid in ranked[: params.subnets]]


def reference_bp(
    family: str,
    rung: str,
    base_rates: dict[str, tuple[int, int]] | None,
    params: FactoryParams = DEFAULT_FACTORY,
) -> int:
    """Base rate of a rung in a family, shrunk toward its prior.

    ``base_rates["<metric>:<horizon>:<rung>"] = (yes, total)`` counts the
    questions that resolved before the round opened.
    """
    yes, total = (base_rates or {}).get(f"{family}:{rung}", (0, 0))
    value = (RUNG_PRIOR[rung] * params.prior_weight + 10000 * yes) // (params.prior_weight + total)
    return min(params.max_reference_bp, max(params.min_reference_bp, value))


def build_round(
    schedule: Schedule,
    round_index: int,
    sections: list[dict],
    base_rates: dict[str, tuple[int, int]] | None = None,
    params: FactoryParams = DEFAULT_FACTORY,
) -> list[Question]:
    """The questions of one round, in sheet order.

    ``sections`` are the round-open sections of consecutive rounds, oldest
    first, ending with this round's own open section. Sheet order is
    (netuid, family in ``params.families`` order, rung).
    """
    if not sections:
        raise ValueError("a round needs its open section")
    for metric, horizon in params.families:
        if metric not in METRICS:
            raise ValueError(f"unknown metric {metric}")
        if horizon not in schedule.horizons:
            raise ValueError(f"family horizon {horizon} is not in the schedule")
    current = sections[-1]
    questions: list[Question] = []
    for netuid in sorted(select_subnets(current, params)):
        row = current["subnets"][str(netuid)]
        registered_at = int(row.get("registered_at") or 0)
        for metric, horizon in params.families:
            base_value = metric_value(metric, row)
            if base_value is None:
                continue
            lag = max(1, round(horizon / schedule.period))
            scale = volatility_scale(metric, netuid, registered_at, sections, lag, params)
            if scale is None:
                continue
            family = family_key(metric, horizon)
            code = METRICS[metric][0]
            seen: set[int] = set()
            for rung, tenths, _prior in RUNGS:
                threshold = base_value + floor_div(base_value * tenths * scale, 10 * PPM)
                if threshold <= 0 or threshold in seen:
                    continue
                seen.add(threshold)
                questions.append(
                    Question(
                        id=f"r{round_index:05d}-sn{netuid:03d}-{code}{horizon // HOUR:02d}-{rung}",
                        round_index=round_index,
                        netuid=netuid,
                        registered_at=registered_at,
                        metric=metric,
                        horizon=horizon,
                        rung=rung,
                        base_value=base_value,
                        scale_ppm=scale,
                        threshold=threshold,
                        reference_bp=reference_bp(family, rung, base_rates, params),
                        resolves_at=schedule.resolves_at(round_index, horizon),
                        batch=schedule.batch_id(round_index, horizon),
                    )
                )
    if len(questions) > MAX_QUESTIONS:
        raise ValueError(f"round has {len(questions)} questions, a sheet carries {MAX_QUESTIONS}")
    return questions


def resolve(question: Question, section: dict) -> int | None:
    """Outcome from the resolve-anchor section: 1, 0, or None when void.

    Void when the netuid is gone, was re-registered, or the metric is undefined
    (an empty pool, a zero emission, an unset moving price).
    """
    row = section["subnets"].get(str(question.netuid))
    if not row or int(row.get("registered_at") or 0) != question.registered_at:
        return None
    value = metric_value(question.metric, row)
    if value is None:
        return None
    return 1 if value >= question.threshold else 0


def add_base_rates(
    base_rates: dict[str, tuple[int, int]], question: Question, outcome: int
) -> None:
    yes, total = base_rates.get(question.base_rate_key, (0, 0))
    base_rates[question.base_rate_key] = (yes + outcome, total + 1)


_METRIC_PHRASE = {
    "pool_price": "the pool price",
    "moving_price": "the moving (EMA) price",
    "tao_in_emission": "the TAO emission into the pool",
    "tao_reserve": "the pool's TAO reserve",
}


def title(question: Question) -> str:
    unit = METRICS[question.metric][1]
    if question.metric in ("pool_price", "moving_price"):
        amount = f"{question.threshold / RAO:.9f} TAO per alpha"
    elif question.metric == "tao_reserve":
        amount = f"{question.threshold / RAO:,.2f} TAO"
    else:
        amount = f"{question.threshold:,} {unit}"
    return (
        f"Will {_METRIC_PHRASE[question.metric]} of subnet {question.netuid} be at or above "
        f"{amount} at {iso(question.resolves_at)}?"
    )
