"""Two validators, same season: identical bytes or a named difference."""

from __future__ import annotations

from pathlib import Path

from taotell.oracle.cli import main
from taotell.oracle.compare import compare_bundles
from taotell.oracle.store import Bundle


def _bundle(root: Path, *, epoch_weights: dict[str, int] | None = None) -> Bundle:
    bundle = Bundle(root)
    bundle.write("config.json", {"netuid": 674, "schema": 1})
    bundle.write(Bundle.section_path(1_000), {"block": 5, "subnets": {}})
    bundle.write(Bundle.round_path(0, "round"), {"index": 0, "questions": []})
    bundle.write(Bundle.round_path(0, "sealed"), {"sealed": [], "registry": {}})
    bundle.write(
        Bundle.epoch_path(2_000),
        {
            "batch_time": 2_000,
            "inputs_digest": "a" * 64,
            "weights_bp": epoch_weights or {},
            "burn_bp": 10_000 if not epoch_weights else 0,
        },
    )
    return bundle


def test_identical_bundles_compare_equal(tmp_path: Path) -> None:
    first = _bundle(tmp_path / "one" / "oracle")
    second = _bundle(tmp_path / "two" / "oracle")
    report = compare_bundles(first, second)
    assert report["ok"]
    assert report["compared"] == {"config": 1, "epoch": 1, "round": 1, "sealed": 1, "section": 1}
    assert report["compared_total"] == 5
    assert report["latest_epoch"]["same"]


def test_operator_local_files_are_ignored(tmp_path: Path) -> None:
    first = _bundle(tmp_path / "one" / "oracle")
    second = _bundle(tmp_path / "two" / "oracle")
    first.write("miners/5Mine/00000.json", {"sheet": 1})
    first.write("validator/weights.json", {"pushed": True})
    first.write("validator/heartbeat.json", {"at": 1})
    second.write("miners/5Other/00000.json", {"sheet": 2})
    assert compare_bundles(first, second)["ok"]


def test_a_different_byte_is_named(tmp_path: Path) -> None:
    first = _bundle(tmp_path / "one" / "oracle")
    second = _bundle(tmp_path / "two" / "oracle")
    second.write(Bundle.round_path(0, "round"), {"index": 0, "questions": [{"id": "q"}]})
    report = compare_bundles(first, second)
    assert not report["ok"]
    assert report["different"] == ["rounds/00000/round.json"]


def test_a_missing_file_fails_on_both_sides(tmp_path: Path) -> None:
    first = _bundle(tmp_path / "one" / "oracle")
    second = _bundle(tmp_path / "two" / "oracle")
    second.write(Bundle.section_path(3_000), {"block": 6, "subnets": {}})
    report = compare_bundles(first, second)
    assert not report["ok"]
    assert report["only_second"] == ["sections/3000.json"]
    (tmp_path / "two" / "oracle" / "sections" / "3000.json").unlink()
    (tmp_path / "one" / "oracle" / "config.json").unlink()
    report = compare_bundles(first, second)
    assert report["only_second"] == ["config.json"]
    assert report["compared_total"] == 4


def test_a_diverging_weight_vector_fails_even_with_equal_files(tmp_path: Path) -> None:
    hotkey = "5GrwvaEF5zXb26Fz9rcQpDWS57CtERHpNehXCPcNoHGKutQY"
    first = _bundle(tmp_path / "one" / "oracle", epoch_weights={hotkey: 5_000})
    second = _bundle(tmp_path / "two" / "oracle", epoch_weights={hotkey: 4_000})
    report = compare_bundles(first, second)
    assert not report["ok"]
    assert report["different"] == ["epochs/2000.json"]
    assert not report["latest_epoch"]["same"]


def test_the_command_exits_non_zero_on_a_difference(tmp_path: Path, capsys) -> None:
    _bundle(tmp_path / "one" / "oracle")
    second = _bundle(tmp_path / "two" / "oracle")
    assert main(["compare", "--data", str(tmp_path / "one"), "--other", str(tmp_path / "two")]) == 0
    second.write(Bundle.section_path(1_000), {"block": 7})
    assert main(["compare", "--data", str(tmp_path / "one"), "--other", str(tmp_path / "two")]) == 1
    assert "sections/1000.json" in capsys.readouterr().out
