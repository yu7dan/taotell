"""Consensus, miner aggregation and validator weights.

Two different aggregations, deliberately:

* **Consensus** (what the board shows) is a stake-weighted median with a
  per-hotkey stake cap. Median resists a single extreme forecast; the cap
  stops one whale from owning the median.
* **Emission weights** (what the validator sets) are time-decayed scores with
  a maturity ramp and a bounded stake multiplier. Skill dominates; stake can
  move a weight by at most 2x and never rescues a bad score.

Every constant used is echoed in the output ``params`` so a reviewer can
recompute the vector without reading this file.
"""

from __future__ import annotations

from decimal import Decimal
from statistics import median as _median
from statistics import quantiles
from typing import Any, Iterable

from .canonical import parse_utc

DEFAULT_HALFLIFE_DAYS = 30.0
DEFAULT_MIN_QUESTIONS = 5
DEFAULT_STAKE_EXPONENT = 0.5
DEFAULT_CONSENSUS_CAP_MULTIPLE = 3.0
DEFAULT_MIN_CAP_TAO = 1.0
STAKE_MULT_FLOOR = 0.5
STAKE_MULT_CEILING = 2.0
SYBIL_MIN_SHARED = 5
SYBIL_TOLERANCE = 0.01


def _dec(value: Any) -> Decimal:
    return Decimal(str(value))


def _f9(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.000000001")))


def weighted_quantile(pairs: list[tuple[float, Decimal]], q: float) -> float:
    """Quantile of ``q`` over (value, weight) pairs, weights > 0, sorted by value."""
    if not pairs:
        raise ValueError("no pairs")
    if not 0 < q <= 1:
        raise ValueError("q must be in (0, 1]")
    ordered = sorted(pairs, key=lambda item: item[0])
    total = sum((weight for _, weight in ordered), Decimal(0))
    if total <= 0:
        raise ValueError("total weight must be positive")
    target = total * Decimal(str(q))
    cumulative = Decimal(0)
    for value, weight in ordered:
        cumulative += weight
        if cumulative >= target:
            return float(value)
    return float(ordered[-1][0])


def weighted_median(pairs: list[tuple[float, Decimal]]) -> float:
    """Weighted median; a tie at exactly half weight interpolates the neighbours."""
    if not pairs:
        raise ValueError("no pairs")
    ordered = sorted(pairs, key=lambda item: item[0])
    total = sum((weight for _, weight in ordered), Decimal(0))
    if total <= 0:
        raise ValueError("total weight must be positive")
    half = total / 2
    cumulative = Decimal(0)
    for index, (value, weight) in enumerate(ordered):
        cumulative += weight
        if cumulative > half:
            return float(value)
        if cumulative == half:
            if index + 1 < len(ordered):
                return (float(value) + float(ordered[index + 1][0])) / 2
            return float(value)
    return float(ordered[-1][0])


def consensus(
    question_id: str,
    submissions: Iterable[dict[str, Any]],
    *,
    stake_cap_tao: float | None = None,
    cap_multiple: float = DEFAULT_CONSENSUS_CAP_MULTIPLE,
    min_cap_tao: float = DEFAULT_MIN_CAP_TAO,
) -> dict[str, Any]:
    """Stake-weighted median with a dynamic per-hotkey cap.

    The cap is ``max(min_cap_tao, cap_multiple * median(stake))``, optionally
    lowered by an absolute ``stake_cap_tao``. With the default 3x multiple one
    hotkey can hold at most ~3x the median stake, so a whale cannot own the
    median even with a large balance.
    """
    valid: list[tuple[float, Decimal]] = []
    for submission in submissions:
        if not submission.get("valid") or submission.get("probability") is None:
            continue
        probability = float(submission["probability"])
        stake = _dec(submission["stake"])
        if stake < 0:
            raise ValueError("negative stake")
        valid.append((probability, stake))

    if not valid:
        return {
            "question_id": question_id,
            "n": 0,
            "stake_cap_tao": None,
            "cap_multiple": cap_multiple,
            "min_cap_tao": min_cap_tao,
            "median_stake_tao": None,
            "stake_mode": "empty",
            "weighted_median": None,
            "median": None,
            "mean": None,
            "p25": None,
            "p75": None,
            "iqr": None,
            "weighted_iqr": None,
            "min": None,
            "max": None,
            "total_effective_stake": 0.0,
            "effective_n": None,
        }

    nonzero = sorted(stake for _, stake in valid if stake > 0)
    median_stake = _median([float(stake) for stake in nonzero]) if nonzero else None
    if median_stake is None:
        cap = _dec(min_cap_tao)
        stake_mode = "unweighted"
    else:
        dynamic_cap = max(_dec(min_cap_tao), _dec(cap_multiple) * _dec(str(median_stake)))
        cap = dynamic_cap if stake_cap_tao is None else min(dynamic_cap, _dec(stake_cap_tao))
        stake_mode = "capped"

    pairs = [(probability, min(stake, cap)) for probability, stake in valid]
    total_effective = sum((weight for _, weight in pairs), Decimal(0))
    unweighted = total_effective == 0
    if unweighted:
        pairs = [(value, Decimal(1)) for value, _ in pairs]
        total_effective = Decimal(len(pairs))

    probabilities = sorted(probability for probability, _ in valid)
    if len(probabilities) >= 2:
        p25, _, p75 = quantiles(probabilities, n=4, method="inclusive")
    else:
        p25 = p75 = probabilities[0]
    weighted_p25 = weighted_quantile(pairs, 0.25)
    weighted_p75 = weighted_quantile(pairs, 0.75)
    weights = [weight for _, weight in pairs]
    sum_w = sum(weights, Decimal(0))
    sum_w2 = sum((weight * weight for weight in weights), Decimal(0))

    return {
        "question_id": question_id,
        "n": len(probabilities),
        "stake_cap_tao": _f9(float(cap)),
        "cap_multiple": cap_multiple,
        "min_cap_tao": min_cap_tao,
        "median_stake_tao": None if median_stake is None else _f9(median_stake),
        "stake_mode": "unweighted" if unweighted else stake_mode,
        "weighted_median": _f9(weighted_median(pairs)),
        "median": _f9(_median(probabilities)),
        "mean": _f9(sum(probabilities) / len(probabilities)),
        "p25": _f9(p25),
        "p75": _f9(p75),
        "iqr": _f9(p75 - p25),
        "weighted_iqr": _f9(weighted_p75 - weighted_p25),
        "min": _f9(min(probabilities)),
        "max": _f9(max(probabilities)),
        "total_effective_stake": _f9(float(total_effective)),
        "effective_n": _f9(float(sum_w * sum_w / sum_w2)) if sum_w2 > 0 else None,
    }


def decay_factor(resolved_at: str, now: str, halflife_days: float = DEFAULT_HALFLIFE_DAYS) -> float:
    if halflife_days <= 0:
        raise ValueError("halflife_days must be positive")
    resolved = parse_utc(resolved_at)
    now_dt = parse_utc(now)
    age_days = max(0.0, (now_dt - resolved).total_seconds() / 86400.0)
    return 0.5 ** (age_days / halflife_days)


def calibration(rows: list[dict[str, Any]], buckets: int = 10) -> list[dict[str, Any]]:
    """Predicted vs realized frequency per probability bucket."""
    out = []
    for index in range(buckets):
        low = index / buckets
        high = (index + 1) / buckets
        members = [
            row
            for row in rows
            if low <= float(row["probability"]) < high or (index == buckets - 1 and float(row["probability"]) == 1.0)
        ]
        if not members:
            out.append({"bucket": index, "low": low, "high": high, "n": 0, "mean_probability": None, "observed_rate": None})
            continue
        mean_p = sum(float(row["probability"]) for row in members) / len(members)
        rate = sum(int(row["outcome"]) for row in members) / len(members)
        out.append(
            {
                "bucket": index,
                "low": low,
                "high": high,
                "n": len(members),
                "mean_probability": _f9(mean_p),
                "observed_rate": _f9(rate),
            }
        )
    return out


def miner_aggregates(
    rows: Iterable[dict[str, Any]],
    *,
    now: str,
    halflife_days: float = DEFAULT_HALFLIFE_DAYS,
    min_questions: int = DEFAULT_MIN_QUESTIONS,
) -> list[dict[str, Any]]:
    """Time-decayed per-miner aggregate over settled, non-void questions."""
    by_hotkey: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        if row.get("void"):
            continue
        by_hotkey.setdefault(row["miner_hotkey"], []).append(row)

    aggregates = []
    for hotkey, members in sorted(by_hotkey.items()):
        seen: dict[str, dict[str, Any]] = {}
        for row in members:
            seen[row["question_id"]] = row
        questions = list(seen.values())
        weights = [decay_factor(row["resolved_at"], now, halflife_days) for row in questions]
        total_weight = sum(weights)
        decayed_score = sum(w * float(row["score"]) for w, row in zip(weights, questions)) / total_weight
        decayed_brier = sum(w * float(row["brier"]) for w, row in zip(weights, questions)) / total_weight
        latest = max(questions, key=lambda row: parse_utc(row["resolved_at"]))
        aggregates.append(
            {
                "miner_hotkey": hotkey,
                "n_questions": len(questions),
                "eligible": len(questions) >= min_questions,
                "decayed_score": _f9(decayed_score),
                "decayed_brier": _f9(decayed_brier),
                "mean_score": _f9(sum(float(row["score"]) for row in questions) / len(questions)),
                "mean_brier": _f9(sum(float(row["brier"]) for row in questions) / len(questions)),
                "total_decay_weight": _f9(total_weight),
                "stake": round(float(latest["stake"]), 9),
                "last_resolved_at": latest["resolved_at"],
                "calibration": calibration(questions),
            }
        )
    return aggregates


def cluster_hotkeys(
    rows: Iterable[dict[str, Any]],
    *,
    min_shared: int = SYBIL_MIN_SHARED,
    tolerance: float = SYBIL_TOLERANCE,
) -> list[list[str]]:
    """Group hotkeys whose forecasts are near-identical on many shared questions."""
    predictions: dict[str, dict[str, float]] = {}
    for row in rows:
        if row.get("void") or row.get("probability") is None:
            continue
        predictions.setdefault(row["miner_hotkey"], {})[row["question_id"]] = float(row["probability"])

    hotkeys = sorted(hotkey for hotkey, values in predictions.items() if len(values) >= min_shared)
    parent = {hotkey: hotkey for hotkey in hotkeys}

    def find(item: str) -> str:
        while parent[item] != item:
            parent[item] = parent[parent[item]]
            item = parent[item]
        return item

    def union(left: str, right: str) -> None:
        root_left, root_right = find(left), find(right)
        if root_left != root_right:
            parent[max(root_left, root_right)] = min(root_left, root_right)

    for i, left in enumerate(hotkeys):
        for right in hotkeys[i + 1 :]:
            shared = set(predictions[left]) & set(predictions[right])
            if len(shared) < min_shared:
                continue
            mean_abs_diff = sum(abs(predictions[left][q] - predictions[right][q]) for q in shared) / len(shared)
            if mean_abs_diff <= tolerance:
                union(left, right)

    groups: dict[str, list[str]] = {}
    for hotkey in hotkeys:
        groups.setdefault(find(hotkey), []).append(hotkey)
    return sorted((sorted(group) for group in groups.values() if len(group) > 1), key=lambda group: group[0])


def validator_weights(
    aggregates: Iterable[dict[str, Any]],
    *,
    min_questions: int = DEFAULT_MIN_QUESTIONS,
    stake_cap_tao: float = 100.0,
    stake_exponent: float = DEFAULT_STAKE_EXPONENT,
    clusters: list[list[str]] | None = None,
) -> dict[str, Any]:
    """Normalized per-hotkey weights, plus the params needed to recompute them."""
    items = [item for item in aggregates if item["n_questions"] > 0]
    if not items:
        return {
            "weights": {},
            "params": {
                "min_questions": min_questions,
                "stake_cap_tao": float(stake_cap_tao),
                "stake_exponent": stake_exponent,
                "stake_multiplier_range": [STAKE_MULT_FLOOR, STAKE_MULT_CEILING],
                "formula": "skill * maturity * stake_multiplier, normalized",
            },
            "clusters": clusters or [],
            "note": "no settled questions",
        }

    effective = {item["miner_hotkey"]: min(_dec(item["stake"]), _dec(stake_cap_tao)) for item in items}
    positive = sorted(value for value in effective.values() if value > 0)
    all_zero_stake = not positive
    reference = _dec(str(_median([float(value) for value in positive]))) if positive else Decimal(1)

    raw: dict[str, float] = {}
    detail: dict[str, dict[str, Any]] = {}
    for item in items:
        skill = min(1.0, max(0.0, float(item["decayed_score"])))
        maturity = min(1.0, item["n_questions"] / min_questions)
        stake_value = effective[item["miner_hotkey"]]
        if all_zero_stake:
            stake_multiplier = 1.0
        elif stake_value == 0:
            stake_multiplier = 0.0
        else:
            stake_multiplier = min(
                STAKE_MULT_CEILING,
                max(STAKE_MULT_FLOOR, float((stake_value / reference) ** Decimal(str(stake_exponent)))),
            )
        value = skill * maturity * stake_multiplier
        raw[item["miner_hotkey"]] = value
        detail[item["miner_hotkey"]] = {
            "skill": _f9(skill),
            "maturity": _f9(maturity),
            "effective_stake": _f9(float(stake_value)),
            "stake_multiplier": _f9(stake_multiplier),
        }

    adjustments = []
    if clusters:
        for group in clusters:
            members = [hotkey for hotkey in group if raw.get(hotkey, 0) > 0]
            if len(members) < 2:
                continue
            group_total = sum(raw[hotkey] for hotkey in members)
            strongest = max(raw[hotkey] for hotkey in members)
            if group_total > strongest > 0:
                scale = strongest / group_total
                for hotkey in members:
                    raw[hotkey] *= scale
                adjustments.append(
                    {
                        "hotkeys": members,
                        "cluster_weight_before": _f9(group_total),
                        "cluster_weight_after": _f9(strongest),
                        "scale": _f9(scale),
                    }
                )

    total = sum(raw.values())
    weights = {hotkey: _f9(value / total) for hotkey, value in raw.items()} if total > 0 else {}
    return {
        "weights": weights,
        "detail": detail,
        "params": {
            "min_questions": min_questions,
            "stake_cap_tao": float(stake_cap_tao),
            "stake_exponent": stake_exponent,
            "stake_multiplier_range": [STAKE_MULT_FLOOR, STAKE_MULT_CEILING],
            "formula": "skill * maturity * stake_multiplier, then sybil cluster cap, then normalize",
            "stake_reference": _f9(float(reference)),
            "all_stake_zero": all_zero_stake,
        },
        "clusters": clusters or [],
        "cluster_adjustments": adjustments,
        "note": None if weights else "all raw weights are zero",
    }
