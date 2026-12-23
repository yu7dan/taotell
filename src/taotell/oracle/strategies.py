"""Reference miner strategies.

These are real forecasters, not fixtures: each one fits a regularised logistic
model on the questions that have already resolved and answers the open round
from chain history alone. They differ in what they look at and which families
they answer, so they carry different information — which is what the scoring
pays for.

    trend       every family. Recent changes and volatility of the metric
                itself, plus the spot price move.
    ema         moving-price family only. Knows the moving price is an EMA of
                the pool price, so the gap between the two says where it goes.
    flow        emission and pool-depth families. Uses recent changes of
                emission and of the pool's TAO reserve.
    momentum    every family, last-change features only (a weaker trend).
    generalist  every family, every feature above in one model. Not part of the
                testnet fleet: it carries what trend, ema and flow know between
                them, so next to it they would be paid almost nothing.
    regime      every family. trend's features plus two non-linear terms: the
                product of the short and long moves, and the gap weighted by its
                own size. On the recorded history it lifts own skill over the
                reference from +6.5% to +8.6%. Built to be beaten.

A strategy abstains (answers nothing) on a family until it has enough resolved
questions to fit, and always on families it does not model. Abstaining is
scored as the public reference.

numpy is required here and only here (``uv sync --extra miner``); the scoring
core and the validator stay dependency-free.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from taotell.oracle.contribution import monotone
from taotell.oracle.factory import (
    PPM,
    RUNG_ORDER,
    Question,
    history_values,
    metric_value,
)
from taotell.oracle.sheet import STEP_BP, value_from_bp

MIN_TRAINING_ROWS = 400
L2 = 5.0
NEWTON_STEPS = 25
CLIP = 6.0

FeatureFn = Callable[[Question, list[dict], int], list[float]]


def _relative(before: int | None, after: int | None) -> float:
    if not before or after is None:
        return 0.0
    return (after - before) / before


def _clip(value: float, bound: float = CLIP) -> float:
    return max(-bound, min(bound, value))


def _own_changes(question: Question, sections: list[dict], lag: int) -> list[float]:
    """[last 1-round change, last 4-round change, recent volatility ratio] of the
    question's own metric, in units of its volatility scale."""
    values = history_values(question.metric, question.netuid, question.registered_at, sections[-33:])
    scale = question.scale_ppm / PPM
    now = values[-1]
    one = _relative(values[-2], now) if len(values) >= 2 else 0.0
    four = _relative(values[-5], now) if len(values) >= 5 else 0.0
    recent = [
        abs(_relative(values[i - lag], values[i]))
        for i in range(max(lag, len(values) - 4), len(values))
        if values[i] is not None and values[i - lag] is not None
    ]
    ratio = (sum(recent) / len(recent) / scale) if recent else 1.0
    return [_clip(one / scale), _clip(four / scale), _clip(ratio) - 1.0]


def _gap(question: Question, sections: list[dict]) -> float:
    """(pool price - moving price) / moving price, in units of the scale."""
    row = sections[-1]["subnets"].get(str(question.netuid))
    spot, moving = metric_value("pool_price", row), metric_value("moving_price", row)
    return _clip(_relative(moving, spot) / (question.scale_ppm / PPM), 30.0)


def _reserve_change(question: Question, sections: list[dict]) -> float:
    values = history_values("tao_reserve", question.netuid, question.registered_at, sections[-5:])
    change = _relative(values[0], values[-1]) if len(values) >= 5 else 0.0
    return _clip(change * 50.0)


def _spot_change(question: Question, sections: list[dict]) -> float:
    values = history_values("pool_price", question.netuid, question.registered_at, sections[-5:])
    change = _relative(values[0], values[-1]) if len(values) >= 5 else 0.0
    return _clip(change / (question.scale_ppm / PPM))


def features_ema(question: Question, sections: list[dict], lag: int) -> list[float]:
    return [_gap(question, sections), _own_changes(question, sections, lag)[1], _spot_change(question, sections)]


def features_flow(question: Question, sections: list[dict], lag: int) -> list[float]:
    own = _own_changes(question, sections, lag)
    return [own[0], own[1], _reserve_change(question, sections), _gap(question, sections) / 5.0]


def features_all(question: Question, sections: list[dict], lag: int) -> list[float]:
    own = _own_changes(question, sections, lag)
    return [
        own[0],
        own[1],
        own[2],
        _gap(question, sections) / 5.0,
        _reserve_change(question, sections),
        _spot_change(question, sections),
    ]


def features_trend(question: Question, sections: list[dict], lag: int) -> list[float]:
    own = _own_changes(question, sections, lag)
    return [own[0], own[1], own[2], _spot_change(question, sections)]


def features_momentum(question: Question, sections: list[dict], lag: int) -> list[float]:
    own = _own_changes(question, sections, lag)
    return [own[0], own[1]]


def features_regime(question: Question, sections: list[dict], lag: int) -> list[float]:
    own = _own_changes(question, sections, lag)
    gap = _gap(question, sections) / 5.0
    spot = _spot_change(question, sections)
    return [
        own[0],
        own[1],
        own[2],
        gap,
        _reserve_change(question, sections),
        spot,
        own[0] * own[1] * 4.0,
        abs(gap) * gap,
    ]


def design_row(question: Question, features: list[float]) -> list[float]:
    """Rung intercepts, then for each feature a shift column (moves the whole
    distribution) and two spread columns (widen or narrow it)."""
    rung = RUNG_ORDER[question.rung]
    row = [0.0] * 5
    row[rung] = 1.0
    distance = abs(rung - 2)
    side = -1.0 if rung < 2 else (1.0 if rung > 2 else 0.0)
    for value in features:
        row.append(value)
        row.append(-side * value if distance == 2 else 0.0)
        row.append(-side * value if distance == 1 else 0.0)
    return row


def fit_logistic(rows: list[list[float]], labels: list[int]) -> list[float]:
    """L2-regularised logistic regression by Newton's method."""
    import numpy as np

    x = np.asarray(rows, dtype=float)
    y = np.asarray(labels, dtype=float)
    weights = np.zeros(x.shape[1])
    for _ in range(NEWTON_STEPS):
        p = 1.0 / (1.0 + np.exp(-np.clip(x @ weights, -30.0, 30.0)))
        gradient = x.T @ (p - y) + L2 * weights
        hessian = (x * (p * (1.0 - p))[:, None]).T @ x + L2 * np.eye(x.shape[1])
        step = np.linalg.solve(hessian, gradient)
        weights -= step
        if float(np.abs(step).max()) < 1e-8:
            break
    return [float(value) for value in weights]


def predict(weights: list[float], row: list[float]) -> float:
    import math

    z = max(-30.0, min(30.0, sum(w * v for w, v in zip(weights, row))))
    return 1.0 / (1.0 + math.exp(-z))


@dataclass
class Strategy:
    """A forecaster with memory: design rows of the rounds it has seen, fitted
    on the ones that have resolved."""

    name: str
    families: tuple[str, ...] | None  # metrics it answers; None = all
    feature_fn: FeatureFn
    rows: dict[str, list[float]] = field(default_factory=dict)  # question id -> design row
    family_of: dict[str, str] = field(default_factory=dict)
    labels: dict[str, int] = field(default_factory=dict)
    seen_rounds: set[int] = field(default_factory=set)

    def answers(self, question: Question) -> bool:
        return self.families is None or question.metric in self.families

    def observe(self, question_id: str, outcome: int) -> None:
        """Record a resolved outcome for a question this strategy has seen."""
        if question_id in self.rows:
            self.labels[question_id] = int(outcome)

    def forecast(self, questions: list[Question], sections: list[dict], period: int) -> dict[str, int]:
        """Probabilities in basis points for the families this strategy models.

        ``sections`` end with the round's open section. Questions of a family
        with too little resolved history are left out (abstain).
        """
        fresh: dict[str, list[float]] = {}
        for question in questions:
            if not self.answers(question):
                continue
            lag = max(1, round(question.horizon / period))
            fresh[question.id] = design_row(question, self.feature_fn(question, sections, lag))
        models: dict[str, list[float]] = {}
        for family in {q.family for q in questions if q.id in fresh}:
            ids = [i for i, fam in self.family_of.items() if fam == family and i in self.labels]
            if len(ids) < MIN_TRAINING_ROWS:
                continue
            models[family] = fit_logistic([self.rows[i] for i in ids], [self.labels[i] for i in ids])
        raw: dict[str, int] = {}
        ladders: dict[tuple, list[Question]] = {}
        self.seen_rounds.update(question.round_index for question in questions)
        for question in questions:
            if question.id not in fresh:
                continue
            self.rows[question.id] = fresh[question.id]
            self.family_of[question.id] = question.family
            if question.family in models:
                raw[question.id] = round(predict(models[question.family], fresh[question.id]) * 10000)
                ladders.setdefault((question.netuid, question.family), []).append(question)
        # Each rung is predicted on its own; a ladder's answers must still fall
        # as its threshold rises. Project before sealing.
        sheet: dict[str, int] = {}
        for ladder in ladders.values():
            ordered = sorted(ladder, key=lambda question: question.threshold)
            for question, value in zip(ordered, monotone([raw[q.id] for q in ordered])):
                sheet[question.id] = value_from_bp(value) * STEP_BP
        return sheet

    def state(self) -> dict:
        return {"rows": self.rows, "family_of": self.family_of, "labels": self.labels}

    def load(self, state: dict) -> None:
        self.rows = {k: list(v) for k, v in state.get("rows", {}).items()}
        self.family_of = dict(state.get("family_of", {}))
        self.labels = {k: int(v) for k, v in state.get("labels", {}).items()}


def make(name: str) -> Strategy:
    if name == "trend":
        return Strategy("trend", None, features_trend)
    if name == "ema":
        return Strategy("ema", ("moving_price",), features_ema)
    if name == "flow":
        return Strategy("flow", ("tao_in_emission", "tao_reserve"), features_flow)
    if name == "generalist":
        return Strategy("generalist", None, features_all)
    if name == "momentum":
        return Strategy("momentum", None, features_momentum)
    if name == "regime":
        return Strategy("regime", None, features_regime)
    raise ValueError(f"unknown strategy {name}")


STRATEGIES = ("trend", "ema", "flow", "momentum", "generalist", "regime")
# The strategies the testnet fleet and the default backtest run.
FLEET = ("trend", "ema", "flow", "momentum")
