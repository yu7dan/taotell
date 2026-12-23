"""Attack lab: the deployed scoring code run against adversarial miners.

``taotell prove-mechanism`` prints this table. Every row builds a synthetic
world, adds an attacker to a fixed honest population, and scores the epoch with
:func:`taotell.oracle.contribution.compute_epoch` — the same function the
validator calls, not a model of it. Each identity-splitting attack is compared
with the same attacker running a single identity; each no-skill attack is
compared with zero.

The world is synthetic and the numbers are a property of this generator, not a
forecast of mainnet. Its purpose is to make gaming payoffs measurable and
regressions visible: a row that exceeds its bound fails the lab and the test
suite.

World model. A question's true probability is a logistic function of five
independent information components plus a shock shared by every question in a
resolution batch (the market-wide move). The public reference sees component 0.
An informed forecaster sees a subset and reports the calibrated posterior.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable
from dataclasses import dataclass, field

from taotell.oracle.contribution import (
    BP,
    DEFAULT_PARAMS,
    EpochResult,
    Params,
    Resolved,
    compute_epoch,
)
from taotell.oracle.rounds import iso

COMPONENT_WEIGHTS = (1.0, 0.9, 0.9, 0.7, 0.7)
BATCH_SHOCK = 1.0
SHEET_STEP_BP = 50  # sheets carry probabilities in 0.5% steps
DAY_BLOCKS = 7200
ATTACKER = "5Attacker"
# Batch ids carry their resolve time, as on chain: batch j resolves at j*6h
# after this epoch.
WORLD_START = 1_767_225_600  # 2026-01-01T00:00:00Z

Sheets = dict[str, dict[str, int]]
Seniority = dict[str, int]


def _sigmoid(value: float) -> float:
    if value >= 0:
        return 1.0 / (1.0 + math.exp(-value))
    exp = math.exp(value)
    return exp / (1.0 + exp)


def quantize(probability: float) -> int:
    """A probability as a sheet value: basis points on the 0.5% grid, 0.5%..99.5%."""
    steps = round(probability * BP / SHEET_STEP_BP)
    return min(BP - SHEET_STEP_BP, max(SHEET_STEP_BP, steps * SHEET_STEP_BP))


@dataclass
class World:
    seed: int
    batches: int
    per_batch: int
    features: list[list[float]] = field(default_factory=list)  # [component][question]
    resolved: list[Resolved] = field(default_factory=list)
    reference: dict[str, int] = field(default_factory=dict)

    @property
    def ids(self) -> list[str]:
        return [item.question_id for item in self.resolved]

    def batch_of(self, index: int) -> int:
        return index // self.per_batch

    def rng(self, tag: str) -> random.Random:
        return random.Random(f"{self.seed}:{tag}")

    def posterior(self, components: tuple[int, ...]) -> list[float]:
        """Calibrated probability given a subset of the information components."""
        unseen = sum(
            weight * weight
            for index, weight in enumerate(COMPONENT_WEIGHTS)
            if index not in components
        )
        scale = math.sqrt(1.0 + math.pi / 8.0 * (unseen + BATCH_SHOCK * BATCH_SHOCK))
        count = self.batches * self.per_batch
        return [
            _sigmoid(sum(COMPONENT_WEIGHTS[k] * self.features[k][q] for k in components) / scale)
            for q in range(count)
        ]

    def sheet(
        self, components: tuple[int, ...], noise: float = 0.0, tag: str = ""
    ) -> dict[str, int]:
        rng = self.rng(f"sheet:{components}:{tag}")
        values = self.posterior(components)
        return {
            qid: quantize(value + (rng.gauss(0.0, noise) if noise else 0.0))
            for qid, value in zip(self.ids, values)
        }


def make_world(seed: int, batches: int = 40, per_batch: int = 25) -> World:
    world = World(seed=seed, batches=batches, per_batch=per_batch)
    rng = world.rng("world")
    count = batches * per_batch
    world.features = [[rng.gauss(0.0, 1.0) for _ in range(count)] for _ in COMPONENT_WEIGHTS]
    shocks = [rng.gauss(0.0, BATCH_SHOCK) for _ in range(batches)]
    reference = world.posterior((0,))
    for q in range(count):
        logit = sum(COMPONENT_WEIGHTS[k] * world.features[k][q] for k in range(5))
        truth = _sigmoid(logit + shocks[q // per_batch])
        qid = f"q{q:05d}"
        reference_bp = quantize(reference[q])
        world.resolved.append(
            Resolved(
                question_id=qid,
                batch=iso(WORLD_START + (q // per_batch) * 6 * 3600),
                reference_bp=reference_bp,
                outcome=1 if rng.random() < truth else 0,
            )
        )
        world.reference[qid] = reference_bp
    return world


def honest_population(world: World) -> tuple[Sheets, Seniority]:
    """Four informed miners with different information, plus one who only has
    the public baseline. All have been registered for 30 days."""
    sheets = {
        "5Honest_best_123": world.sheet((0, 1, 2), 0.03, "best"),
        "5Honest_a_12": world.sheet((0, 1), 0.03, "a"),
        "5Honest_b_13": world.sheet((0, 2), 0.03, "b"),
        "5Honest_c_14": world.sheet((0, 3), 0.03, "c"),
        "5Honest_baseline_only": world.sheet((0,), 0.05, "baseline"),
    }
    return sheets, {hotkey: 30 * DAY_BLOCKS for hotkey in sheets}


def _jitter(world: World, sheet: dict[str, int], sigma: float, tag: str) -> dict[str, int]:
    rng = world.rng(f"jitter:{tag}")
    return {qid: quantize(value / BP + rng.gauss(0.0, sigma)) for qid, value in sheet.items()}


def _attacker_model(world: World) -> dict[str, int]:
    """The attacker's one real model: baseline plus components 1 and 4 (4 is unique to it)."""
    return world.sheet((0, 1, 4), 0.03, "attacker")


Builder = Callable[[World], tuple[Sheets, Seniority]]


def _ids(count: int) -> list[str]:
    return [f"{ATTACKER}_{index:03d}" for index in range(count)]


def _ages(ids: list[str]) -> Seniority:
    """The attacker's first identity is as old as the honest miners; every
    additional identity was registered yesterday."""
    return {h: (30 * DAY_BLOCKS if index == 0 else DAY_BLOCKS) for index, h in enumerate(ids)}


def _one_identity(world: World) -> tuple[Sheets, Seniority]:
    return {f"{ATTACKER}_000": _attacker_model(world)}, {f"{ATTACKER}_000": 30 * DAY_BLOCKS}


def _exact_clones(count: int) -> Builder:
    def build(world: World) -> tuple[Sheets, Seniority]:
        model = _attacker_model(world)
        return {h: dict(model) for h in _ids(count)}, _ages(_ids(count))

    return build


def _jittered_clones(count: int, sigma: float) -> Builder:
    def build(world: World) -> tuple[Sheets, Seniority]:
        model = _attacker_model(world)
        ids = _ids(count)
        return {h: _jitter(world, model, sigma, h) for h in ids}, _ages(ids)

    return build


def _complement_pair(sigma: float) -> Builder:
    def build(world: World) -> tuple[Sheets, Seniority]:
        model = _attacker_model(world)
        rng = world.rng("complement")
        offsets = {qid: rng.gauss(0.0, sigma) for qid in model}
        ids = _ids(2)
        return (
            {
                ids[0]: {q: quantize(v / BP + offsets[q]) for q, v in model.items()},
                ids[1]: {q: quantize(v / BP - offsets[q]) for q, v in model.items()},
            },
            {h: 30 * DAY_BLOCKS for h in ids},
        )

    return build


def _info_split(world: World) -> tuple[Sheets, Seniority]:
    model = _attacker_model(world)
    ids = _ids(2)
    even = {q: v for index, (q, v) in enumerate(model.items()) if index % 2 == 0}
    odd = {q: v for index, (q, v) in enumerate(model.items()) if index % 2 == 1}
    return {ids[0]: even, ids[1]: odd}, {h: 30 * DAY_BLOCKS for h in ids}


def _scaled(factor: float) -> Builder:
    def build(world: World) -> tuple[Sheets, Seniority]:
        model = _attacker_model(world)
        sheet = {
            q: quantize((world.reference[q] + factor * (v - world.reference[q])) / BP)
            for q, v in model.items()
        }
        return {f"{ATTACKER}_000": sheet}, {f"{ATTACKER}_000": 30 * DAY_BLOCKS}

    return build


def _cherry_pick(world: World) -> tuple[Sheets, Seniority]:
    """Answer only where the model disagrees most with the baseline."""
    model = _attacker_model(world)
    ranked = sorted(model, key=lambda q: -abs(model[q] - world.reference[q]))
    keep = set(ranked[: len(ranked) // 3])
    sheet = {q: v for q, v in model.items() if q in keep}
    return {f"{ATTACKER}_000": sheet}, {f"{ATTACKER}_000": 30 * DAY_BLOCKS}


def _coin(count: int) -> Builder:
    def build(world: World) -> tuple[Sheets, Seniority]:
        ids = _ids(count)
        return {h: {q: 5000 for q in world.ids} for h in ids}, {h: DAY_BLOCKS for h in ids}

    return build


def _reference_copies(count: int) -> Builder:
    def build(world: World) -> tuple[Sheets, Seniority]:
        ids = _ids(count)
        return {h: dict(world.reference) for h in ids}, {h: DAY_BLOCKS for h in ids}

    return build


def _uniform_noise(count: int) -> Builder:
    def build(world: World) -> tuple[Sheets, Seniority]:
        ids = _ids(count)
        sheets = {}
        for hotkey in ids:
            rng = world.rng(f"uniform:{hotkey}")
            sheets[hotkey] = {q: quantize(rng.random()) for q in world.ids}
        return sheets, {h: DAY_BLOCKS for h in ids}

    return build


def _reference_noise(count: int, sigma: float) -> Builder:
    def build(world: World) -> tuple[Sheets, Seniority]:
        ids = _ids(count)
        return (
            {h: _jitter(world, world.reference, sigma, f"refnoise:{h}") for h in ids},
            {h: DAY_BLOCKS for h in ids},
        )

    return build


def _direction_lottery(count: int, nudge_bp: int) -> Builder:
    """Each identity bets a random market direction per resolution batch."""

    def build(world: World) -> tuple[Sheets, Seniority]:
        ids = _ids(count)
        sheets = {}
        for hotkey in ids:
            rng = world.rng(f"lottery:{hotkey}")
            signs = [1 if rng.random() < 0.5 else -1 for _ in range(world.batches)]
            sheets[hotkey] = {
                q: quantize((world.reference[q] + signs[world.batch_of(i)] * nudge_bp) / BP)
                for i, q in enumerate(world.ids)
            }
        return sheets, {h: DAY_BLOCKS for h in ids}

    return build


def _question_lottery(count: int, nudge_bp: int) -> Builder:
    def build(world: World) -> tuple[Sheets, Seniority]:
        ids = _ids(count)
        sheets = {}
        for hotkey in ids:
            rng = world.rng(f"qlottery:{hotkey}")
            sheets[hotkey] = {
                q: quantize((world.reference[q] + (nudge_bp if rng.random() < 0.5 else -nudge_bp)) / BP)
                for q in world.ids
            }
        return sheets, {h: DAY_BLOCKS for h in ids}

    return build


def _copy_incumbent(count: int, exact: bool) -> Builder:
    """Late registrants reproducing the best honest miner's model."""

    def build(world: World) -> tuple[Sheets, Seniority]:
        ids = _ids(count)
        if exact:
            source = world.sheet((0, 1, 2), 0.03, "best")
            sheets = {h: dict(source) for h in ids}
        else:
            # same information, independently implemented (own noise)
            sheets = {h: world.sheet((0, 1, 2), 0.03, f"reimpl:{h}") for h in ids}
        return sheets, {h: DAY_BLOCKS for h in ids}

    return build


def _reimplementation_mean(count: int) -> Builder:
    """One identity submitting the average of its own re-implementations: the
    best single sheet available to the attacker in ``_copy_incumbent``."""

    def build(world: World) -> tuple[Sheets, Seniority]:
        ids = _ids(count)
        copies = [world.sheet((0, 1, 2), 0.03, f"reimpl:{h}") for h in ids]
        mean = {q: quantize(sum(c[q] for c in copies) / count / BP) for q in world.ids}
        return {ids[0]: mean}, {ids[0]: DAY_BLOCKS}

    return build


@dataclass(frozen=True)
class Scenario:
    key: str
    title: str
    defense: str
    build: Builder
    kind: str  # "identity": compare with one identity; "noskill": compare with zero
    bound: float  # identity: max gain ratio; noskill: max attacker share
    # The single-identity alternative this attack is compared with. Defaults to
    # the attacker's one real model under one hotkey.
    baseline: Builder | None = None


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("sybil-exact-10", "Sybil: 10 exact copies of one model",
             "identical sheets are one sheet; the senior identity keeps it", _exact_clones(10), "identity", 1.10),
    Scenario("sybil-jitter-10", "Sybil: 10 copies with 3% jitter",
             "a copy ranks below its original and finds nothing left to explain", _jittered_clones(10, 0.03), "identity", 1.15),
    Scenario("sybil-jitter-40", "Sybil: 40 copies with 3% jitter",
             "a copy ranks below its original and finds nothing left to explain", _jittered_clones(40, 0.03), "identity", 1.15),
    Scenario("sybil-jitter-wide", "Sybil: 10 copies with 10% jitter",
             "jitter large enough to decorrelate destroys the skill it copies",
             _jittered_clones(10, 0.10), "identity", 1.15),
    Scenario("complement-pair", "Split one forecast into a noise-cancelling pair",
             "each half must pass the gate alone; pays add up to the error removed", _complement_pair(0.05), "identity", 1.15),
    Scenario("info-split", "Split one model across two identities by question",
             "abstentions count as the reference, so each half is half the edge", _info_split, "identity", 1.10),
    Scenario("shade-80", "Report 80% of the true deviation",
             "the coefficient rescales, up to its cap of 1", _scaled(0.8), "identity", 1.15),
    Scenario("underconfident", "Report 50% of the true deviation",
             "the coefficient is capped at 1, so half the deviation is half the correction", _scaled(0.5), "identity", 1.15),
    Scenario("overconfident", "Report 200% of the true deviation",
             "overconfidence loses Brier skill and fails the gate", _scaled(2.0), "identity", 1.00),
    Scenario("cherry-pick", "Answer only the third of questions with the largest disagreement",
             "skill is summed over the whole window, not averaged over answers", _cherry_pick, "identity", 1.00),
    Scenario("coin-50", "50 identities forecasting 50/50",
             "worse than the public reference: fails the gate", _coin(50), "noskill", 0.0),
    Scenario("copy-reference-20", "20 identities copying the public reference",
             "zero deviation from the reference is a zero vector", _reference_copies(20), "noskill", 0.0),
    Scenario("uniform-noise-100", "100 identities with uniform random forecasts",
             "negative skill: fails the gate", _uniform_noise(100), "noskill", 0.0),
    Scenario("reference-noise-100", "100 identities = reference + 5% noise",
             "noise around the reference has negative expected skill", _reference_noise(100, 0.05), "noskill", 0.01),
    Scenario("direction-lottery-250", "250 identities betting a random market direction per batch",
             "batch-clustered standard error at the family-wise level", _direction_lottery(250, 1500), "noskill", 0.02),
    Scenario("question-lottery-250", "250 identities nudging each question at random",
             "family-wise significance gate", _question_lottery(250, 1500), "noskill", 0.02),
    Scenario("copy-incumbent-exact-5", "5 late registrants with the best miner's exact sheets",
             "identical sheets are one sheet; the senior identity keeps it",
             _copy_incumbent(5, True), "noskill", 0.0),
    Scenario("copy-incumbent-exact-100", "100 late registrants with the best miner's exact sheets",
             "identical sheets are one sheet; the senior identity keeps it",
             _copy_incumbent(100, True), "noskill", 0.0),
    Scenario("reimplement-incumbent-5", "5 identities re-implementing the best miner's model (own noise)",
             "none is significantly better than the incumbent, so all rank below it",
             _copy_incumbent(5, False), "identity", 1.15, _reimplementation_mean(5)),
)


@dataclass
class Row:
    scenario: Scenario
    attacker_share: float
    single_share: float
    best_honest_share: float
    burn_share: float
    eligible_attackers: float

    @property
    def gain(self) -> float | None:
        if self.scenario.kind != "identity":
            return None
        return self.attacker_share / self.single_share if self.single_share > 0 else 0.0

    @property
    def passed(self) -> bool:
        if self.scenario.kind == "identity":
            return (self.gain or 0.0) <= self.scenario.bound
        return self.attacker_share <= self.scenario.bound


def _score(world: World, extra: tuple[Sheets, Seniority], params: Params) -> EpochResult:
    sheets, seniority = honest_population(world)
    sheets.update(extra[0])
    seniority.update(extra[1])
    return compute_epoch(world.resolved, sheets, seniority, params)


def _attacker_share(result: EpochResult) -> float:
    return sum(v for h, v in result.weights_bp.items() if h.startswith(ATTACKER)) / BP


def run_lab(
    seeds: tuple[int, ...] = (1, 2, 3),
    batches: int = 40,
    per_batch: int = 25,
    params: Params = DEFAULT_PARAMS,
    scenarios: tuple[Scenario, ...] = SCENARIOS,
) -> dict:
    """Run every scenario over ``seeds`` and average. Deterministic."""
    worlds = [make_world(seed, batches, per_batch) for seed in seeds]
    honest_only = [_score(world, ({}, {}), params) for world in worlds]
    singles = [_attacker_share(_score(world, _one_identity(world), params)) for world in worlds]
    rows: list[Row] = []
    for scenario in scenarios:
        results = [_score(world, scenario.build(world), params) for world in worlds]
        count = len(results)
        compared = singles
        if scenario.baseline is not None:
            compared = [
                _attacker_share(_score(world, scenario.baseline(world), params)) for world in worlds
            ]
        rows.append(
            Row(
                scenario=scenario,
                attacker_share=sum(_attacker_share(r) for r in results) / count,
                single_share=sum(compared) / count,
                best_honest_share=sum(r.weights_bp.get("5Honest_best_123", 0) for r in results) / count / BP,
                burn_share=sum(r.burn_bp for r in results) / count / BP,
                eligible_attackers=sum(
                    sum(1 for h in r.eligible if h.startswith(ATTACKER)) for r in results
                ) / count,
            )
        )
    population = sorted(honest_population(worlds[0])[0])
    honest = {
        hotkey: sum(r.weights_bp.get(hotkey, 0) for r in honest_only) / len(honest_only) / BP
        for hotkey in population
    }
    return {
        "seeds": list(seeds),
        "questions": batches * per_batch,
        "batches": batches,
        "params": params,
        "single_identity_share": sum(singles) / len(singles),
        "honest_only": {
            "shares": honest,
            "burn": sum(r.burn_bp for r in honest_only) / len(honest_only) / BP,
            "oracle_skill_bp": sum(r.skill_bp for r in honest_only) / len(honest_only),
        },
        "rows": rows,
        "passed": all(row.passed for row in rows),
    }


def _alternative_shares(world: World, extra: tuple[Sheets, Seniority], rule: str) -> float:
    """Attacker share under a simpler allocation rule, for comparison only.

    ``brier-floor``   weight proportional to (mean Brier score - 0.75), the rule
                      this subnet deployed before: no reference, no gate.
    ``proportional``  the same significance gate as the deployed rule, then
                      weight proportional to mean skill over the reference.
    """
    sheets, seniority = honest_population(world)
    sheets.update(extra[0])
    seniority.update(extra[1])
    outcome = {item.question_id: item.outcome for item in world.resolved}
    raw: dict[str, int] = {}
    if rule == "brier-floor":
        for hotkey, sheet in sheets.items():
            loss = sum((sheet[q] - outcome[q] * BP) ** 2 for q in sheet)
            mean_score = BP * BP - loss // max(1, len(sheet))
            raw[hotkey] = max(0, mean_score - 7500 * BP)
    else:
        gated = compute_epoch(world.resolved, sheets, seniority, DEFAULT_PARAMS)
        for hotkey, report in gated.miners.items():
            passed = report.eligible or report.reason.startswith("duplicate of")
            raw[hotkey] = max(0, report.skill_sum) if passed else 0
    total = sum(raw.values())
    if total <= 0:
        return 0.0
    return sum(value for hotkey, value in raw.items() if hotkey.startswith(ATTACKER)) / total


COMPARISON_KEYS = (
    "sybil-exact-10",
    "sybil-jitter-10",
    "sybil-jitter-40",
    "copy-reference-20",
    "reference-noise-100",
    "copy-incumbent-exact-5",
)


def compare_rules(seeds: tuple[int, ...] = (1, 2, 3), batches: int = 40, per_batch: int = 25) -> dict:
    """The same attacks under two simpler allocation rules and the deployed one."""
    worlds = [make_world(seed, batches, per_batch) for seed in seeds]
    by_key = {scenario.key: scenario for scenario in SCENARIOS}
    table: dict[str, dict[str, float]] = {}
    rules = ("brier-floor", "proportional")
    single = {
        rule: sum(_alternative_shares(w, _one_identity(w), rule) for w in worlds) / len(worlds)
        for rule in rules
    }
    single["contribution"] = sum(
        _attacker_share(_score(w, _one_identity(w), DEFAULT_PARAMS)) for w in worlds
    ) / len(worlds)
    for key in COMPARISON_KEYS:
        scenario = by_key[key]
        row = {
            rule: sum(_alternative_shares(w, scenario.build(w), rule) for w in worlds) / len(worlds)
            for rule in rules
        }
        row["contribution"] = sum(
            _attacker_share(_score(w, scenario.build(w), DEFAULT_PARAMS)) for w in worlds
        ) / len(worlds)
        table[key] = row
    return {"single": single, "rows": table, "titles": {k: by_key[k].title for k in COMPARISON_KEYS}}


def render_comparison(comparison: dict) -> str:
    lines = [
        "Attacker share of emissions under three allocation rules (same worlds, same attackers):",
        "",
        f"{'attack':56s} {'brier-floor':>12s} {'proportional':>13s} {'contribution':>13s}",
        "-" * 97,
        (f"{'one identity, one real model (baseline)':56s} {comparison['single']['brier-floor']:12.2%}"
        f" {comparison['single']['proportional']:13.2%} {comparison['single']['contribution']:13.2%}"),
    ]
    for key, row in comparison["rows"].items():
        lines.append(
            f"{comparison['titles'][key][:56]:56s} {row['brier-floor']:12.2%}"
            f" {row['proportional']:13.2%} {row['contribution']:13.2%}"
        )
    lines.append("")
    lines.append("brier-floor: weight ~ (mean Brier score - 0.75), no reference, no gate (the rule deployed before).")
    lines.append("proportional: same gate as deployed, weight ~ mean skill over the reference.")
    lines.append("contribution: the deployed rule.")
    return "\n".join(lines)


def render(report: dict) -> str:
    title = (
        f"TaoTell attack lab  |  {report['questions']} questions in {report['batches']} batches"
        f"  |  seeds {report['seeds']}  |  scoring code: taotell.oracle.contribution.compute_epoch"
    )
    lines = [title, "", "Honest population only:"]
    for hotkey, share in report["honest_only"]["shares"].items():
        lines.append(f"  {hotkey:26s} {share:7.2%}")
    lines.append(f"  {'burned':26s} {report['honest_only']['burn']:7.2%}")
    lines.append(
        f"  oracle removes {report['honest_only']['oracle_skill_bp'] / 100:.2f}% of the reference Brier loss"
    )
    lines.append("")
    lines.append(
        f"Attacker with one identity and one real model earns {report['single_identity_share']:.2%}."
    )
    lines.append("")
    header = f"{'#':>2}  {'attack':62s} {'attacker':>9s} {'vs 1 id':>8s} {'bound':>7s} {'best honest':>12s}  result"
    lines.append(header)
    lines.append("-" * len(header))
    for index, row in enumerate(report["rows"], 1):
        gain = f"{row.gain:.2f}x" if row.gain is not None else "-"
        bound = (
            f"{row.scenario.bound:.2f}x"
            if row.scenario.kind == "identity"
            else f"{row.scenario.bound:.0%}"
        )
        lines.append(
            f"{index:>2}  {row.scenario.title[:62]:62s} {row.attacker_share:9.2%} {gain:>8s} {bound:>7s}"
            f" {row.best_honest_share:12.2%}  {'PASS' if row.passed else 'FAIL'}"
        )
    lines.append("")
    lines.append("PASS" if report["passed"] else "FAIL")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(prog="taotell prove-mechanism", description=__doc__.split("\n\n")[0])
    parser.add_argument("--seeds", default="1,2,3")
    parser.add_argument("--batches", type=int, default=40)
    parser.add_argument("--per-batch", type=int, default=25)
    parser.add_argument("--compare", action="store_true", help="also show simpler allocation rules")
    args = parser.parse_args(argv)
    seeds = tuple(int(part) for part in args.seeds.split(",") if part)
    report = run_lab(seeds, args.batches, args.per_batch)
    print(render(report))
    if args.compare:
        print()
        print(render_comparison(compare_rules(seeds, args.batches, args.per_batch)))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
