"""Contribution scoring: pay each miner for the edge it adds to the oracle.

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
2. Fit. ``c = argmin sum_q (r_q - sum_i c_i d_iq)^2 + ridge``, ``0 <= c_i <= 1``,
   with ``d_iq = p_iq - reference_q`` and ``r_q = outcome_q - reference_q``.
   Sheets that are identical over the whole window are one sheet: only the
   most senior identity enters the fit. The ridge is one millionth of the
   reference loss for the most senior miner and inversely proportional to
   seniority for the rest: far too small to move the fit, it only decides how
   near-identical sheets share one credit. (A larger ridge would reward
   splitting one sheet across identities, because sum c_i^2 falls when a
   coefficient is divided; the attack lab pins this.)
3. Pay. ``pay_i = c_i * <d_i, r>``: the miner's additive share of the loss the
   oracle removed. N copies of one model split one payment, noise earns nothing,
   and a model that adds no information beyond the others gets no coefficient.
4. Burn. Miners collectively receive ``min(1, skill / FULL_PAYOUT_SKILL)`` of
   the emission, where ``skill`` is the oracle's relative Brier improvement
   over the reference. The remainder goes to the burn UID.

All arithmetic is integer. Probabilities are basis points (0..10000), sums are
exact, and the only division is floor division of non-negative integers plus
one explicit floored signed division (:func:`floor_div`), so a second
implementation in another language reproduces every number bit for bit.
"""

from __future__ import annotations

from dataclasses import dataclass, field

BP = 10000
# Fixed-point scale of the fitted coefficients (1.0 == COEF_ONE).
COEF_ONE = 10**9
U16_MAX = 65535


@dataclass(frozen=True)
class Params:
    """Mechanism constants. Changing any of them changes the weight vector."""

    # Gate: mean batch skill must exceed Z standard errors, Z^2 = Z2_NUM / Z2_DEN.
    # 25/2 is Z ~ 3.54, the one-sided 5% family-wise level across 256 UID slots.
    z2_num: int = 25
    z2_den: int = 2
    # A t-test on a handful of batches has heavy tails, and a model near the
    # threshold can land on either side by luck; require this many batches.
    min_batches: int = 20
    # ...and at least this many answered questions inside the window.
    min_answered: int = 40
    # Ridge of the most senior miner: ridge_num / ridge_den of the reference loss.
    ridge_num: int = 1
    ridge_den: int = 1000000
    # Seniority (blocks since registration) is floored and capped before use.
    seniority_floor: int = 7200
    seniority_cap: int = 7200 * 90
    # Miners receive the full emission once the oracle removes this share of
    # the reference's Brier loss (basis points); below it, pro rata. On 27 days
    # of mainnet history the four reference miners together remove about 9.4%.
    full_payout_skill_bp: int = 1000
    max_sweeps: int = 2000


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
    coefficient: int = 0  # c_i * COEF_ONE
    pay: int = 0  # c_i * <d_i, r>, scaled by COEF_ONE
    weight_bp: int = 0


@dataclass
class EpochResult:
    questions: int = 0
    batches: int = 0
    reference_loss: int = 0  # sum_q r_q^2, bp^2
    oracle_loss: int = 0  # sum_q (r_q - oracle deviation)^2, bp^2
    skill_bp: int = 0  # relative loss removed by the oracle, basis points
    miners_total_bp: int = 0
    burn_bp: int = BP
    weights_bp: dict[str, int] = field(default_factory=dict)
    miners: dict[str, MinerReport] = field(default_factory=dict)
    sweeps: int = 0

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


def _seniority(blocks: int, params: Params) -> int:
    return min(max(int(blocks), 0), params.seniority_cap) + params.seniority_floor


def _gate(
    report: MinerReport,
    batch_skill: dict[str, int],
    batch_sizes: dict[str, int],
    params: Params,
) -> None:
    """Batch-clustered one-sided t-test of mean skill > 0, in integers.

    ``m_t`` is the floored mean skill of batch ``t`` (0 where the miner did not
    answer), ``Sm = sum m_t`` and ``T`` the number of batches in the window.
    ``mean > Z * se`` is equivalent to ``Sm > 0`` and
    ``Sm^2 * T * (T - 1) > Z^2 * sum_t (T * m_t - Sm)^2``.
    """
    total_batches = len(batch_sizes)
    if total_batches < params.min_batches:
        report.reason = f"window has {total_batches} batches, needs {params.min_batches}"
        return
    if report.answered < params.min_answered:
        report.reason = f"answered {report.answered}, needs {params.min_answered}"
        return
    means = [
        floor_div(batch_skill.get(batch, 0), size) for batch, size in sorted(batch_sizes.items())
    ]
    total = sum(means)
    if total <= 0:
        report.reason = "no skill over the reference"
        return
    report.gate_stat_num = total * total * total_batches * (total_batches - 1)
    report.gate_stat_den = sum((total_batches * mean - total) ** 2 for mean in means)
    if report.gate_stat_num * params.z2_den > params.z2_num * report.gate_stat_den:
        report.eligible = True
        report.reason = "eligible"
    else:
        report.reason = "skill not significant"


def _fit(
    order: list[str],
    gram: list[list[int]],
    linear: list[int],
    ridge: list[int],
    params: Params,
) -> tuple[list[int], int]:
    """Box-constrained least squares by cyclic coordinate descent, in integers.

    Minimises ``c'Gc - 2 b'c + sum ridge_i c_i^2`` over ``0 <= c_i <= 1`` with
    ``c`` stored as integers scaled by ``COEF_ONE``. The sweep order is the
    sorted hotkey order, the update is an exact floored quotient, and the loop
    stops when a full sweep changes nothing, so the result is deterministic.
    """
    size = len(order)
    coefficients = [0] * size
    sweeps = 0
    for sweeps in range(1, params.max_sweeps + 1):
        changed = False
        for i in range(size):
            denominator = gram[i][i] + ridge[i]
            if denominator <= 0:
                continue
            row = gram[i]
            numerator = linear[i] * COEF_ONE - sum(
                row[j] * coefficients[j] for j in range(size) if j != i
            )
            updated = 0 if numerator <= 0 else min(COEF_ONE, numerator // denominator)
            if updated != coefficients[i]:
                coefficients[i] = updated
                changed = True
        if not changed:
            break
    return coefficients, sweeps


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
    signatures: dict[str, tuple] = {}
    for hotkey in sorted(sheets):
        sheet = sheets[hotkey]
        report = MinerReport(hotkey=hotkey)
        deviation = [0] * len(questions)
        batch_skill: dict[str, int] = {}
        answered_batches: set[str] = set()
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
        report.batches = len(answered_batches)
        _gate(report, batch_skill, batch_sizes, params)
        result.miners[hotkey] = report
        if report.eligible:
            deviations[hotkey] = deviation
            signatures[hotkey] = tuple(sorted(
                (item.question_id, int(sheet[item.question_id]))
                for item in questions
                if item.question_id in sheet
            ))

    # Identical sheets are one sheet. The most senior identity keeps it (ties
    # break on the hotkey), so re-registering a model never adds a second claim.
    owner: dict[tuple, str] = {}
    for hotkey in sorted(
        deviations, key=lambda h: (-_seniority(seniority_blocks.get(h, 0), params), h)
    ):
        first = owner.setdefault(signatures[hotkey], hotkey)
        if first != hotkey:
            report = result.miners[hotkey]
            report.eligible = False
            report.reason = f"duplicate of {first}"
            del deviations[hotkey]

    order = sorted(deviations)
    if order and result.reference_loss > 0:
        columns = [deviations[hotkey] for hotkey in order]
        gram = [[sum(a * b for a, b in zip(x, y)) for y in columns] for x in columns]
        linear = [sum(a * b for a, b in zip(x, residual)) for x in columns]
        weights = [_seniority(seniority_blocks.get(hotkey, 0), params) for hotkey in order]
        weight_max = max(weights)
        ridge = [
            params.ridge_num * result.reference_loss * weight_max // (params.ridge_den * weight)
            for weight in weights
        ]
        coefficients, result.sweeps = _fit(order, gram, linear, ridge, params)
        pays: dict[str, int] = {}
        for index, hotkey in enumerate(order):
            report = result.miners[hotkey]
            report.coefficient = coefficients[index]
            report.pay = max(0, coefficients[index] * linear[index])
            pays[hotkey] = report.pay
        # Exact loss of the fitted oracle, kept in COEF_ONE^2 scale until the end.
        scaled_loss = 0
        for q in range(len(questions)):
            combined = sum(coefficients[i] * columns[i][q] for i in range(len(order)))
            error = residual[q] * COEF_ONE - combined
            scaled_loss += error * error
        result.oracle_loss = scaled_loss // (COEF_ONE * COEF_ONE)
        removed = max(0, result.reference_loss - result.oracle_loss)
        result.skill_bp = removed * BP // result.reference_loss
        if sum(pays.values()) > 0 and removed > 0:
            result.miners_total_bp = min(
                BP, removed * BP * BP // (result.reference_loss * params.full_payout_skill_bp)
            )
            result.weights_bp = {
                hotkey: value
                for hotkey, value in normalize(pays, result.miners_total_bp).items()
                if value > 0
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


def to_u16(weights_bp: dict[str, int], burn_hotkey: str | None, burn_bp: int) -> dict[str, int]:
    """On-chain u16 weights; the burn share goes to ``burn_hotkey`` when given."""
    merged = dict(weights_bp)
    if burn_hotkey and burn_bp > 0:
        merged[burn_hotkey] = merged.get(burn_hotkey, 0) + burn_bp
    return {
        hotkey: (value * U16_MAX + BP // 2) // BP for hotkey, value in merged.items() if value > 0
    }
