"""Miner SDK: bring a strategy file instead of editing the repository.

A strategy is one Python file. It defines either

    forecast(questions, history, period) -> {question_id: probability}

(optionally ``observe(question_id, outcome)`` to learn from resolutions, and
``NAME`` for the label in reports), or

    strategy() -> Strategy

returning a stateful forecaster built on ``taotell.oracle.strategies``.

``questions`` are this round's :class:`~taotell.oracle.factory.Question`
objects; ``history`` is a list of data-chain sections ending with the round's
open section; ``period`` is the round period in seconds. A probability is
either an integer in basis points (0..10000) or a float in 0..1; missing
questions are abstentions and count as the public reference.

Try a file offline on the recorded mainnet history, then run it live:

    taotell oracle backtest --strategies plugin:my_strategy.py
    taotell oracle miner --data live --mode plugin:my_strategy.py \\
        --wallet-name <wallet> --hotkey <hotkey> --bundle-url <bundle>
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from taotell.oracle.strategies import (
    Strategy,
    design_row,
    features_all,
    features_ema,
    features_flow,
    features_momentum,
    features_regime,
    features_trend,
    make,
)

__all__ = [
    "PluginStrategy",
    "Strategy",
    "design_row",
    "features_all",
    "features_ema",
    "features_flow",
    "features_momentum",
    "features_regime",
    "features_trend",
    "load_plugin",
    "resolve_strategy",
]

BP = 10_000
PLUGIN_PREFIX = "plugin:"


@dataclass
class PluginStrategy:
    """A module-level ``forecast`` function wrapped for the miner and backtest."""

    name: str
    module: Any
    seen_rounds: set[int] = field(default_factory=set)

    def observe(self, question_id: str, outcome: int) -> None:
        observer = getattr(self.module, "observe", None)
        if callable(observer):
            observer(question_id, int(outcome))

    def forecast(self, questions: list[Any], sections: list[dict], period: int) -> dict[str, int]:
        raw = self.module.forecast(questions, sections, period) or {}
        wanted = {question.id for question in questions}
        sheet: dict[str, int] = {}
        for question_id, value in raw.items():
            if question_id not in wanted:
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise TypeError(f"{self.name}: probability for {question_id} is not a number: {value!r}")
            if isinstance(value, float) and 0.0 <= value <= 1.0:
                basis = round(value * BP)
            elif 0 <= value <= BP:
                basis = int(value)
            else:
                raise ValueError(f"{self.name}: probability out of range for {question_id}: {value!r}")
            sheet[question_id] = min(BP, max(0, basis))
        self.seen_rounds.update(question.round_index for question in questions)
        return sheet


def load_plugin(spec: str) -> Any:
    """Import a strategy file and return the forecaster it describes."""
    path = Path(spec).expanduser()
    if not path.is_file():
        raise FileNotFoundError(f"strategy file not found: {path}")
    module_name = f"taotell_plugin_{path.stem}".replace("-", "_")
    descriptor = importlib.util.spec_from_file_location(module_name, path)
    if descriptor is None or descriptor.loader is None:
        raise ValueError(f"cannot load a python module from {path}")
    module = importlib.util.module_from_spec(descriptor)
    descriptor.loader.exec_module(module)
    factory = getattr(module, "strategy", None)
    if callable(factory):
        built = factory()
        if not callable(getattr(built, "forecast", None)):
            raise TypeError(f"{path}: strategy() returned an object without forecast()")
        if not hasattr(built, "seen_rounds"):
            raise ValueError(f"{path}: strategy() must return a Strategy (it tracks seen_rounds)")
        return built
    if callable(getattr(module, "forecast", None)):
        return PluginStrategy(str(getattr(module, "NAME", path.stem)), module)
    raise ValueError(f"{path}: define forecast(questions, history, period) or strategy()")


def resolve_strategy(spec: str) -> Any:
    """``plugin:<file>`` loads a file; any other name is a built-in strategy."""
    if spec.startswith(PLUGIN_PREFIX):
        return load_plugin(spec[len(PLUGIN_PREFIX) :])
    return make(spec)
