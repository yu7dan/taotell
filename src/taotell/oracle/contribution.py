"""Contribution scoring: pay each miner for the error it removes.

The subnet's commodity is one probability per question, the *oracle forecast*:

    oracle_q = reference_q + sum_i c_i * (p_iq - reference_q)

``reference_q`` is a public, deterministic baseline every validator computes
from chain history. A miner's sheet enters only as its deviation from that
baseline, so copying the baseline is a zero vector and earns nothing.

One epoch, over the resolved questions in the scoring window:

1. Gate. A miner is eligible only when its own Brier skill over the reference
   is positive beyond ``Z`` standard errors, with the standard error clustered
   by resolution batch (questions resolved at one block share the market move,
   so they are not independent draws).
2. Rank. Eligible miners start in order of seniority. A miner moves ahead of a
   more senior one only when its *rate* — skill per question over the batches
   resolved since it registered, unanswered questions counting zero — is higher
   by a margin (5%) *and* the paired difference over the same span is
   significant under the same batch-clustered test. Normalising by the batches
   a miner could have answered keeps a newcomer from being charged for the days
   before it existed; an older miner that abstains still pays for it. Proven
   skill ranks first; among miners the data cannot tell apart, the one who was
   there first.
3. Pay. Walk the ranking once. Each miner is fitted against what the miners
   ranked above it left unexplained,

       c_i   = clamp( <d_i, res> / <d_i, d_i>, 0, 1 )
       pay_i = |res|^2 - |res - c_i d_i|^2
       res  <- res - c_i d_i

   with ``d_iq = p_iq - reference_q`` and ``res`` starting at
   ``r_q = outcome_q - reference_q``. ``pay_i`` is exactly the squared error the
   oracle loses when miner ``i`` is added, so the pays sum to the oracle's total
   improvement over the reference.
4. Burn. Miners collectively receive ``min(1, skill / FULL_PAYOUT_SKILL)`` of
   the emission, where ``skill`` is the oracle's relative Brier improvement
   over the reference. The remainder goes to the burn UID.

Two consequences follow from the walk, not from tuning:

* A miner's pay depends only on itself and the miners ranked above it. Nothing
  a lower-ranked identity submits can reduce it.
* A copy of a sheet — exact, jittered, or re-derived from the same model —
  ranks below the original unless it is significantly better, finds nothing
  left to explain, and is paid nothing.

Why not fit all coefficients jointly? A joint least-squares fit is free to put
weight on the noise that separates a jittered copy from its original: with
``Q`` questions that noise direction earns a coefficient of order
``sigma_r / (sigma_noise * sqrt(Q))``, which is *larger* for smaller jitter. On
27 days of mainnet history a +-1% copy of the best miner took 86% of that
miner's credit under a joint fit. The walk gives it 0.

All arithmetic is integer. Probabilities are basis points (0..10000), sums are
exact, and the only divisions are floor divisions of non-negative integers plus
one explicit floored signed division (:func:`floor_div`), so a second
implementation in another language reproduces every number bit for bit.
"""

from __future__ import annotations

from calendar import timegm
from dataclasses import dataclass, field
from datetime import datetime

BP = 10000
# Seconds per block, the slot the chain timestamps anchors on. Seniority is
# kept in blocks; this converts it to the time a hotkey has been registered.
SLOT_SECONDS = 12
# Fixed-point scale of the fitted coefficients (1.0 == COEF_ONE).
COEF_ONE = 10**9
U16_MAX = 65535


@dataclass(frozen=True)
class Params:
    """Mechanism constants. Changing any of them changes the weight vector."""

    # Gate: mean batch skill must exceed Z standard errors, Z^2 = z2_num / z2_den.
    # 25/2 is Z ~ 3.54, the one-sided 5% family-wise level across 256 UID slots:
    # it is what keeps an army of no-skill identities from passing by luck.
    z2_num: int = 25
    z2_den: int = 2
    # Ranking: a miner overtakes a more senior one when its skill is higher by
    # rank_min_gain_bp and the paired difference clears Z = 2. The margin, not
    # the test, is what stops a jittered copy: tiny jitter cannot produce a 5%
    # skill gain, and jitter large enough to vary that much costs more skill
    # than luck returns.
    rank_z2_num: int = 4
    rank_z2_den: int = 1
    rank_min_gain_bp: int = 500
    # A t-test on a handful of batches has heavy tails, and a model near the
    # threshold can land on either side by luck; require this many batches.
    min_batches: int = 20
    # ...and at least this many answered questions inside the window.
    min_answered: int = 40
    # Miners receive the full emission once the oracle removes this share of
    # the reference's Brier loss (basis points); below it, pro rata. On 27 days
    # of mainnet history the reference miners together remove about 9%.
    full_payout_skill_bp: int = 1000


DEFAULT_PARAMS = Params()


@dataclass(frozen=True)
class Resolved:
    """One resolved question inside the scoring window."""

    question_id: str
    batch: str  # questions resolved from the same pinned block share a batch
    reference_bp: int
    outcome: int  # 0 or 1


@dataclass
class MinerReport:
    hotkey: str
    answered: int = 0
    batches: int = 0
    skill_sum: int = 0  # sum over questions of (ref loss - own loss), bp^2
    brier_sum: int = 0  # own loss over answered questions, bp^2
    reference_brier_sum: int = 0  # reference loss over the same questions, bp^2
    gate_stat_num: int = 0  # Sm^2 * T * (T - 1), 0 when Sm <= 0
    gate_stat_den: int = 0  # sum_t (T * m_t - Sm)^2
    eligible: bool = False
    reason: str = ""
    rank: int = 0  # 1 = first in the walk; 0 = not ranked
    coefficient: int = 0  # c_i * COEF_ONE
    pay: int = 0  # squared error removed, in bp^2 * COEF_ONE^2
    weight_bp: int = 0


@dataclass
class EpochResult:
    questions: int = 0
    batches: int = 0
    reference_loss: int = 0  # sum_q r_q^2, bp^2
    oracle_loss: int = 0  # sum_q res_q^2 after the walk, bp^2
    skill_bp: int = 0  # relative loss removed by the oracle, basis points
    miners_total_bp: int = 0
    burn_bp: int = BP
    weights_bp: dict[str, int] = field(default_factory=dict)
    miners: dict[str, MinerReport] = field(default_factory=dict)
    ranking: list[str] = field(default_factory=list)

    @property
    def eligible(self) -> list[str]:
        return sorted(h for h, report in self.miners.items() if report.eligible)

    def coefficients(self) -> dict[str, int]:
        return {h: r.coefficient for h, r in self.miners.items() if r.coefficient > 0}


def floor_div(numerator: int, denominator: int) -> int:
    """Floored signed division with a positive denominator.

    Spelled out because languages disagree on negative operands (Python floors,
    C/JavaScript BigInt truncate). Every signed division in this module goes
    through here.
    """
    if denominator <= 0:
        raise ValueError("denominator must be positive")
    quotient = abs(numerator) // denominator
    if numerator >= 0:
        return quotient
    return -quotient if abs(numerator) % denominator == 0 else -quotient - 1


def brier_units(probability_bp: int, outcome: int) -> int:
    """Squared error in bp^2 (0..10^8). No rounding."""
    delta = probability_bp - outcome * BP
    return delta * delta


def significant(
    batch_sums: dict[str, int], batch_sizes: dict[str, int], z2_num: int, z2_den: int
) -> tuple[bool, int, int]:
    """One-sided batch-clustered t-test that a mean is positive, in integers.

    ``batch_sums[t]`` is the sum of a per-question quantity over batch ``t``
    (missing batches count as 0) and ``batch_sizes[t]`` the number of questions
    in it. With ``m_t`` the floored batch mean, ``Sm = sum m_t`` and ``T`` the
    number of batches, ``mean > Z * se`` is equivalent to ``Sm > 0`` and

        Sm^2 * T * (T - 1) > Z^2 * sum_t (T * m_t - Sm)^2

    Returns ``(passed, left side, sum on the right)``.
    """
    count = len(batch_sizes)
    means = [
        floor_div(batch_sums.get(batch, 0), size) for batch, size in sorted(batch_sizes.items())
    ]
    total = sum(means)
    if total <= 0 or count < 2:
        return False, 0, 0
    left = total * total * count * (count - 1)
    right = sum((count * mean - total) ** 2 for mean in means)
    return left * z2_den > z2_num * right, left, right


def _gate(report: MinerReport, batch_skill: dict[str, int], batch_sizes: dict[str, int], params: Params) -> None:
    total_batches = len(batch_sizes)
    if total_batches < params.min_batches:
        report.reason = f"window has {total_batches} batches, needs {params.min_batches}"
        return
    if report.answered < params.min_answered:
        report.reason = f"answered {report.answered}, needs {params.min_answered}"
        return
    passed, report.gate_stat_num, report.gate_stat_den = significant(
        batch_skill, batch_sizes, params.z2_num, params.z2_den
    )
    if report.gate_stat_num == 0:
        report.reason = "no skill over the reference"
    elif passed:
        report.eligible = True
        report.reason = "eligible"
    else:
        report.reason = "skill not significant"


def batch_time(batch: str) -> int:
    """Unix seconds of a resolution batch id (the ``rounds.iso`` format)."""
    return timegm(datetime.strptime(batch, "%Y-%m-%dT%H:%M:%SZ").timetuple())


def rank(
    hotkeys: list[str],
    batch_skill: dict[str, dict[str, int]],
    batch_sizes: dict[str, int],
    seniority_blocks: dict[str, int],
    params: Params,
) -> list[str]:
    """Order eligible miners: seniority, overridden only by significant skill.

    A miner's rate is its skill per question over the batches resolved since it
    registered (an unanswered question counts zero), so the window is the same
    for a newcomer and an old hand: both are measured over the time they could
    have answered. Miners are inserted from most to least senior (ties on the
    hotkey). Each new miner starts last and moves up past the miner above it
    for as long as its rate exceeds that miner's by ``rank_min_gain_bp`` and
    the paired, batch-clustered difference over the mover's own span is
    significant.
    """
    times = {batch: batch_time(batch) for batch in batch_sizes}
    latest = max(times.values())
    spans = {
        hotkey: [
            batch
            for batch in sorted(batch_sizes)
            if times[batch] > latest - int(seniority_blocks.get(hotkey, 0)) * SLOT_SECONDS
        ]
        for hotkey in hotkeys
    }
    rates = {
        hotkey: (
            sum(batch_skill[hotkey].get(batch, 0) for batch in spans[hotkey]),
            sum(batch_sizes[batch] for batch in spans[hotkey]),
        )
        for hotkey in hotkeys
    }
    order: list[str] = []
    for hotkey in sorted(hotkeys, key=lambda h: (-int(seniority_blocks.get(h, 0)), h)):
        position = len(order)
        own = batch_skill[hotkey]
        span = spans[hotkey]
        own_skill, own_questions = rates[hotkey]
        while position > 0 and len(span) >= 2:
            rival = order[position - 1]
            rival_skill, rival_questions = rates[rival]
            # own rate >= rival rate * (BP + gain) / BP, cross-multiplied
            if own_questions == 0 or rival_questions == 0:
                break
            if (
                own_skill * rival_questions * BP
                < rival_skill * own_questions * (BP + params.rank_min_gain_bp)
            ):
                break
            above = batch_skill[rival]
            difference = {batch: own.get(batch, 0) - above.get(batch, 0) for batch in span}
            sizes = {batch: batch_sizes[batch] for batch in span}
            if not significant(difference, sizes, params.rank_z2_num, params.rank_z2_den)[0]:
                break
            position -= 1
        order.insert(position, hotkey)
    return order


def normalize(raw: dict[str, int], total: int) -> dict[str, int]:
    """Scale non-negative integers to sum exactly to ``total`` (largest remainder)."""
    grand = sum(raw.values())
    if grand <= 0 or total <= 0:
        return {key: 0 for key in raw}
    floors = {key: value * total // grand for key, value in raw.items()}
    remainders = sorted(raw, key=lambda key: (-(raw[key] * total % grand), key))
    for key in remainders[: total - sum(floors.values())]:
        floors[key] += 1
    return floors


def compute_epoch(
    resolved: list[Resolved],
    sheets: dict[str, dict[str, int]],
    seniority_blocks: dict[str, int] | None = None,
    params: Params = DEFAULT_PARAMS,
) -> EpochResult:
    """Score one epoch.

    ``sheets[hotkey][question_id]`` is a probability in basis points; a missing
    entry is an abstention and counts as the reference forecast (deviation 0).
    ``seniority_blocks[hotkey]`` is blocks since the hotkey registered.
    """
    seniority_blocks = seniority_blocks or {}
    questions = sorted(resolved, key=lambda item: item.question_id)
    if len({item.question_id for item in questions}) != len(questions):
        raise ValueError("duplicate question_id in the scoring window")
    for item in questions:
        if item.outcome not in (0, 1) or not 0 <= item.reference_bp <= BP:
            raise ValueError(f"malformed resolved question {item.question_id}")

    result = EpochResult(questions=len(questions))
    batch_sizes: dict[str, int] = {}
    for item in questions:
        batch_sizes[item.batch] = batch_sizes.get(item.batch, 0) + 1
    result.batches = len(batch_sizes)
    residual = [item.outcome * BP - item.reference_bp for item in questions]
    result.reference_loss = sum(value * value for value in residual)
    result.oracle_loss = result.reference_loss

    deviations: dict[str, list[int]] = {}
    skills: dict[str, dict[str, int]] = {}
    signatures: dict[str, tuple] = {}
    for hotkey in sorted(sheets):
        sheet = sheets[hotkey]
        report = MinerReport(hotkey=hotkey)
        deviation = [0] * len(questions)
        batch_skill: dict[str, int] = {}
        answered_batches: set[str] = set()
        signature = []
        for index, item in enumerate(questions):
            if item.question_id not in sheet:
                continue
            probability = int(sheet[item.question_id])
            if not 0 <= probability <= BP:
                raise ValueError(f"{hotkey}: probability out of range on {item.question_id}")
            own = brier_units(probability, item.outcome)
            reference = brier_units(item.reference_bp, item.outcome)
            report.answered += 1
            report.brier_sum += own
            report.reference_brier_sum += reference
            report.skill_sum += reference - own
            batch_skill[item.batch] = batch_skill.get(item.batch, 0) + reference - own
            answered_batches.add(item.batch)
            deviation[index] = probability - item.reference_bp
            signature.append((item.question_id, probability))
        report.batches = len(answered_batches)
        _gate(report, batch_skill, batch_sizes, params)
        result.miners[hotkey] = report
        if report.eligible:
            deviations[hotkey] = deviation
            skills[hotkey] = batch_skill
            signatures[hotkey] = tuple(signature)

    # Identical sheets are one sheet. The most senior identity keeps it (ties
    # break on the hotkey), so re-registering a model never adds a second claim.
    owner: dict[tuple, str] = {}
    for hotkey in sorted(deviations, key=lambda h: (-int(seniority_blocks.get(h, 0)), h)):
        first = owner.setdefault(signatures[hotkey], hotkey)
        if first != hotkey:
            report = result.miners[hotkey]
            report.eligible = False
            report.reason = f"duplicate of {first}"
            del deviations[hotkey]

    if deviations and result.reference_loss > 0:
        result.ranking = rank(sorted(deviations), skills, batch_sizes, seniority_blocks, params)
        # The walk, in fixed point: ``scaled`` is the residual times COEF_ONE.
        scaled = [value * COEF_ONE for value in residual]
        pays: dict[str, int] = {}
        for position, hotkey in enumerate(result.ranking, start=1):
            column = deviations[hotkey]
            report = result.miners[hotkey]
            report.rank = position
            energy = sum(value * value for value in column)
            projection = sum(a * b for a, b in zip(column, scaled))
            if energy > 0 and projection > 0:
                coefficient = min(COEF_ONE, projection // energy)
                report.coefficient = coefficient
                report.pay = max(0, 2 * coefficient * projection - coefficient * coefficient * energy)
                if coefficient:
                    scaled = [value - coefficient * step for value, step in zip(scaled, column)]
            pays[hotkey] = report.pay
        result.oracle_loss = sum(value * value for value in scaled) // (COEF_ONE * COEF_ONE)
        removed = max(0, result.reference_loss - result.oracle_loss)
        result.skill_bp = removed * BP // result.reference_loss
        if sum(pays.values()) > 0 and removed > 0:
            total = min(BP, removed * BP * BP // (result.reference_loss * params.full_payout_skill_bp))
            result.weights_bp = {
                hotkey: value for hotkey, value in normalize(pays, total).items() if value > 0
            }
            for hotkey, value in result.weights_bp.items():
                result.miners[hotkey].weight_bp = value
    result.miners_total_bp = sum(result.weights_bp.values())
    result.burn_bp = BP - result.miners_total_bp
    return result


def oracle_forecast_bp(
    reference_bp: int,
    sheet_values: dict[str, int],
    coefficients: dict[str, int],
) -> int:
    """The published oracle probability for one open question.

    ``sheet_values[hotkey]`` is the revealed probability for this question and
    ``coefficients`` come from the latest epoch. Clamped to 1%..99%.
    """
    combined = 0
    for hotkey, coefficient in sorted(coefficients.items()):
        if hotkey in sheet_values:
            combined += coefficient * (int(sheet_values[hotkey]) - reference_bp)
    value = reference_bp + floor_div(2 * combined + COEF_ONE, 2 * COEF_ONE)
    return min(9900, max(100, value))


def monotone(values: list[int]) -> list[int]:
    """The closest non-increasing sequence (pool adjacent violators, integers).

    A ladder asks "at or above X" for rising X, so its probabilities must not
    rise. Miners answer rungs independently and their combination need not
    obey that; the published forecast does. Violating neighbours are pooled to
    their floored mean, which is the least-squares projection up to rounding.
    """
    blocks: list[list[int]] = []  # [sum, count]
    for value in values:
        blocks.append([int(value), 1])
        # non-increasing: an earlier block must not have a smaller mean than a later one
        while len(blocks) > 1 and blocks[-2][0] * blocks[-1][1] < blocks[-1][0] * blocks[-2][1]:
            total, count = blocks.pop()
            blocks[-1][0] += total
            blocks[-1][1] += count
    out: list[int] = []
    for total, count in blocks:
        out.extend([total // count] * count)
    return out


def compute_epoch_per_family(
    resolved: list[Resolved],
    sheets: dict[str, dict[str, int]],
    family_of: dict[str, str],
    seniority_blocks: dict[str, int] | None = None,
    params: Params = DEFAULT_PARAMS,
) -> tuple[EpochResult, dict[str, EpochResult]]:
    """Season-2 experimental rule: run :func:`compute_epoch` independently per
    question family, then combine each miner's removed squared error across
    families.

    Inside each family, the gate, seniority-first ranking, sequential
    orthogonal walk, and anti-copy guarantees are identical to the deployed
    global walk. Partitioning by family prevents a generalist's coverage on
    other families from ranking it ahead of a specialist on the specialist's
    own domain.
    """
    grouped: dict[str, list[Resolved]] = {}
    for item in resolved:
        family = family_of.get(item.question_id)
        if not family:
            raise ValueError(f"missing family for question {item.question_id}")
        grouped.setdefault(family, []).append(item)

    sub_results: dict[str, EpochResult] = {}
    miner_removed: dict[str, int] = {hotkey: 0 for hotkey in sorted(sheets)}
    combined = EpochResult(questions=len(resolved), batches=len({item.batch for item in resolved}))

    for family in sorted(grouped):
        items = grouped[family]
        ids = {item.question_id for item in items}
        scoped = {
            hotkey: {qid: value for qid, value in answers.items() if qid in ids}
            for hotkey, answers in sheets.items()
        }
        sub = compute_epoch(items, scoped, seniority_blocks, params)
        sub_results[family] = sub
        combined.reference_loss += sub.reference_loss
        combined.oracle_loss += sub.oracle_loss
        removed_f = max(0, sub.reference_loss - sub.oracle_loss)
        if removed_f > 0:
            raw_pays = {h: r.pay for h, r in sub.miners.items() if r.pay > 0}
            allocated = normalize(raw_pays, removed_f)
            for hotkey, share in allocated.items():
                miner_removed[hotkey] = miner_removed.get(hotkey, 0) + share

    for hotkey in sorted(sheets):
        report = MinerReport(hotkey=hotkey)
        for sub in sub_results.values():
            sub_r = sub.miners.get(hotkey)
            if not sub_r:
                continue
            report.answered += sub_r.answered
            report.brier_sum += sub_r.brier_sum
            report.reference_brier_sum += sub_r.reference_brier_sum
            report.skill_sum += sub_r.skill_sum
            if sub_r.eligible:
                report.eligible = True
        report.pay = miner_removed.get(hotkey, 0)
        report.reason = "eligible" if report.eligible else "ineligible in all families"
        combined.miners[hotkey] = report

    removed_total = max(0, combined.reference_loss - combined.oracle_loss)
    if combined.reference_loss > 0 and removed_total > 0:
        combined.skill_bp = removed_total * BP // combined.reference_loss
        if sum(miner_removed.values()) > 0:
            total = min(
                BP,
                removed_total * BP * BP // (combined.reference_loss * params.full_payout_skill_bp),
            )
            combined.weights_bp = {
                hotkey: value for hotkey, value in normalize(miner_removed, total).items() if value > 0
            }
            for hotkey, value in combined.weights_bp.items():
                combined.miners[hotkey].weight_bp = value
    combined.miners_total_bp = sum(combined.weights_bp.values())
    combined.burn_bp = BP - combined.miners_total_bp
    combined.ranking = sorted(
        (h for h, r in combined.miners.items() if r.pay > 0),
        key=lambda h: (-combined.miners[h].pay, h),
    )
    return combined, sub_results


def to_u16(weights_bp: dict[str, int], burn_hotkey: str | None, burn_bp: int) -> dict[str, int]:
    """On-chain u16 weights; the burn share goes to ``burn_hotkey`` when given."""
    merged = dict(weights_bp)
    if burn_hotkey and burn_bp > 0:
        merged[burn_hotkey] = merged.get(burn_hotkey, 0) + burn_bp
    return {
        hotkey: (value * U16_MAX + BP // 2) // BP for hotkey, value in merged.items() if value > 0
    }
