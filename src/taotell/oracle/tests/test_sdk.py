"""The miner SDK: a strategy file loads, is validated, and plugs into the replay."""

from __future__ import annotations

from pathlib import Path

import pytest

from taotell.oracle import sdk
from taotell.oracle.factory import Question  # noqa: F401 - part of the contract docstring
from taotell.oracle.sdk import PluginStrategy, Strategy, load_plugin, resolve_strategy


def _question(qid: str, round_index: int = 0):
    class Q:
        id = qid
        round_index = 0

    Q.round_index = round_index
    return Q()


def test_a_forecast_function_is_wrapped_and_normalised(tmp_path: Path):
    file = tmp_path / "mine.py"
    file.write_text(
        "NAME = 'mine'\n"
        "def forecast(questions, history, period):\n"
        "    ids = [q.id for q in questions]\n"
        "    return {ids[0]: 0.62, ids[1]: 4200, 'unknown': 5000, ids[2]: 11}\n"
    )
    plugin = load_plugin(str(file))
    assert isinstance(plugin, PluginStrategy) and plugin.name == "mine"
    questions = [_question("a"), _question("b"), _question("c")]
    sheet = plugin.forecast(questions, [], 21600)
    assert sheet == {"a": 6200, "b": 4200, "c": 11}
    assert plugin.seen_rounds == {0}


def test_observe_is_forwarded_when_present(tmp_path: Path):
    file = tmp_path / "learn.py"
    file.write_text(
        "SEEN = []\n"
        "def observe(question_id, outcome):\n"
        "    SEEN.append((question_id, outcome))\n"
        "def forecast(questions, history, period):\n"
        "    return {}\n"
    )
    plugin = load_plugin(str(file))
    plugin.observe("q1", 1)
    assert plugin.module.SEEN == [("q1", 1)]


def test_probabilities_are_checked(tmp_path: Path):
    file = tmp_path / "bad.py"
    file.write_text("def forecast(questions, history, period):\n    return {questions[0].id: 12000}\n")
    plugin = load_plugin(str(file))
    with pytest.raises(ValueError, match="out of range"):
        plugin.forecast([_question("a")], [], 1)
    file.write_text("def forecast(questions, history, period):\n    return {questions[0].id: 'half'}\n")
    with pytest.raises(TypeError, match="not a number"):
        load_plugin(str(file)).forecast([_question("a")], [], 1)


def test_a_strategy_factory_returns_the_reference_machinery(tmp_path: Path):
    file = tmp_path / "built.py"
    file.write_text(
        "from taotell.oracle.sdk import Strategy, features_trend\n"
        "def strategy():\n"
        "    return Strategy('built', None, features_trend)\n"
    )
    plugin = resolve_strategy(f"plugin:{file}")
    assert isinstance(plugin, Strategy) and plugin.name == "built"


def test_a_file_without_a_contract_is_rejected(tmp_path: Path):
    file = tmp_path / "empty.py"
    file.write_text("x = 1\n")
    with pytest.raises(ValueError, match="forecast"):
        load_plugin(str(file))
    with pytest.raises(FileNotFoundError):
        load_plugin(str(tmp_path / "nope.py"))
    file.write_text("def strategy():\n    return object()\n")
    with pytest.raises(TypeError, match="forecast"):
        load_plugin(str(file))


def test_the_bundled_example_loads_and_backtests():
    root = Path(__file__).resolve().parents[4]
    plugin = resolve_strategy(f"plugin:{root / 'examples' / 'strategy_regime.py'}")
    assert isinstance(plugin, Strategy) and plugin.name == "regime"
    assert sdk.resolve_strategy("trend").name == "trend"
