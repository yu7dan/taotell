"""The ``taotell`` entry point: real commands now, delegated commands after the merge."""

from __future__ import annotations

import importlib.util
import json
import sys
import tomllib
import types

import pytest

import taotell
from taotell import cli

from .conftest import HOTKEY_A, REPO_ROOT

COMMANDS = (
    "doctor",
    "serve",
    "question",
    "miner",
    "validator",
    "resolve",
    "finalize",
    "score",
    "verify",
    "consensus",
    "weights",
)


@pytest.fixture(autouse=True)
def _isolate_default_data_dir(monkeypatch):
    """Keep CLI default-data assertions independent of this host's live-root.

    Production ``resolve_default_data_dir`` follows ``TAOTELL_DATA_DIR`` and
    ``~/.config/taotell/live-root`` (covered by test_export_json); here the
    default should be the plain ``data`` argument these tests forward.
    """
    from taotell.api import paths as api_paths

    monkeypatch.delenv("TAOTELL_DATA_DIR", raising=False)
    monkeypatch.setenv("TAOTELL_LIVE_ROOT_FILE", "/nonexistent/taotell-live-root")
    monkeypatch.setattr(api_paths, "live_root_candidates", list)


def test_version(capsys) -> None:
    with pytest.raises(SystemExit) as caught:
        cli.main(["--version"])
    assert caught.value.code == 0
    assert capsys.readouterr().out.strip() == f"taotell {taotell.__version__}"


def test_help_lists_every_documented_command(capsys) -> None:
    with pytest.raises(SystemExit) as caught:
        cli.main(["--help"])
    assert caught.value.code == 0
    out = capsys.readouterr().out
    for command in COMMANDS:
        assert command in out, command


def test_no_arguments_prints_help(capsys) -> None:
    assert cli.main([]) == 0
    assert "usage: taotell" in capsys.readouterr().out


def test_doctor_reports_json(empty_data, capsys) -> None:
    assert cli.main(["--data", str(empty_data), "doctor", "--network", "test"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["taotell"] == taotell.__version__
    assert payload["python"]
    assert "bittensor" in payload
    assert payload["network"]["requested"] == "test"
    assert payload["network"]["endpoint"].startswith("wss://")
    assert payload["data"]["questions"] == 0
    assert payload["data"]["exists"] is True


def test_doctor_counts_the_record_store(settled_data, capsys) -> None:
    assert cli.main(["--data", str(settled_data), "doctor"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["data"]["questions"] == 2
    assert payload["data"]["settled"] == 1
    assert payload["data"]["records"] == 11


def test_serve_hands_its_arguments_to_the_api(monkeypatch, capsys) -> None:
    import taotell.api.server as server_module

    seen: dict[str, object] = {}

    class FakeServer:
        server_address = ("127.0.0.1", 4321)

        def serve_forever(self) -> None:
            raise KeyboardInterrupt

        def server_close(self) -> None:
            seen["closed"] = True

    def fake_serve(data_dir, *, host, port, web_dir):
        seen.update(data=str(data_dir), host=host, port=port, web=str(web_dir))
        return FakeServer()

    monkeypatch.setattr(server_module, "serve", fake_serve)
    assert cli.main(["serve", "--data", "somewhere", "--web", "web", "--port", "4321"]) == 0
    assert seen == {"data": "somewhere", "host": "127.0.0.1", "port": 4321, "web": "web", "closed": True}
    assert "http://127.0.0.1:4321" in capsys.readouterr().out


def test_miner_status_reads_records(settled_data, capsys) -> None:
    assert cli.main(["--data", str(settled_data), "miner", "status", "--hotkey", HOTKEY_A]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["miner"]["miner_hotkey"] == HOTKEY_A
    assert payload["miner"]["summary"]["n_forecasts"] == 2


def test_miner_status_unknown_hotkey_fails_cleanly(settled_data, capsys) -> None:
    assert cli.main(["--data", str(settled_data), "miner", "status", "--hotkey", "5Nobody"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is False
    assert "no records" in payload["error"]


def _fake_mechanism(monkeypatch) -> list[list[str]]:
    calls: list[list[str]] = []
    package = types.ModuleType("taotell.mechanism")
    module = types.ModuleType("taotell.mechanism.cli")

    def fake_main(argv=None):
        calls.append(list(argv or []))
        return 0

    module.main = fake_main
    package.cli = module
    monkeypatch.setitem(sys.modules, "taotell.mechanism", package)
    monkeypatch.setitem(sys.modules, "taotell.mechanism.cli", module)
    return calls


def test_question_add_is_forwarded_to_the_mechanism_cli(monkeypatch) -> None:
    calls = _fake_mechanism(monkeypatch)
    assert cli.main(["--data", "/tmp/store", "question", "add", "--file", "q.json", "--force"]) == 0
    assert calls == [["--data", "/tmp/store", "question-add", "--file", "q.json", "--force"]]


def test_question_show_maps_to_the_mechanism_show_command(monkeypatch) -> None:
    calls = _fake_mechanism(monkeypatch)
    assert cli.main(["question", "show", "--question", "q1"]) == 0
    assert calls == [["--data", "data", "show", "--question", "q1"]]


def test_miner_commit_and_reveal_forward_every_flag(monkeypatch) -> None:
    calls = _fake_mechanism(monkeypatch)
    commit_argv = [
        "miner",
        "commit",
        "--question",
        "q1",
        "--keypair-uri",
        "//Alice",
        "--probability-bp",
        "7200",
        "--reason",
        "baseline scan",
        "--nonce",
        "a1b2c3d4",
    ]
    assert cli.main(commit_argv) == 0
    assert calls[-1] == [
        "--data",
        "data",
        "commit",
        "--question",
        "q1",
        "--keypair-uri",
        "//Alice",
        "--probability-bp",
        "7200",
        "--reason",
        "baseline scan",
        "--nonce",
        "a1b2c3d4",
    ]

    assert cli.main(["miner", "reveal", "--question", "q1", "--submission-id", "sid"]) == 0
    assert calls[-1] == ["--data", "data", "reveal", "--question", "q1", "--submission-id", "sid"]


def test_operator_commands_map_one_to_one(monkeypatch) -> None:
    calls = _fake_mechanism(monkeypatch)
    for name in ("resolve", "finalize", "score", "verify", "consensus", "weights"):
        assert cli.main([name, "--question", "q1"]) == 0
        assert calls[-1] == ["--data", "data", name, "--question", "q1"]


def test_mechanism_help_is_delegated_unchanged(monkeypatch) -> None:
    calls = _fake_mechanism(monkeypatch)
    assert cli.main(["miner", "commit", "--help"]) == 0
    assert calls == [["--data", "data", "commit", "--help"]]


def test_missing_mechanism_module_is_one_clear_line(monkeypatch, capsys) -> None:
    if importlib.util.find_spec("taotell.mechanism") is not None:
        pytest.skip("mechanism is merged; the delegation test above covers this path")
    monkeypatch.delitem(sys.modules, "taotell.mechanism", raising=False)
    monkeypatch.delitem(sys.modules, "taotell.mechanism.cli", raising=False)
    assert cli.main(["question", "list"]) == 2
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["ok"] is False
    assert "mechanism" in payload["error"]
    assert "Traceback" not in out


def test_missing_runtime_module_is_one_clear_line(monkeypatch, capsys) -> None:
    if importlib.util.find_spec("taotell.subnet.runtime") is not None:
        pytest.skip("core runtime is merged; the loop is no longer missing")
    for kind in ("miner", "validator"):
        assert cli.main([kind, "run", "--netuid", "674"]) == 2
        payload = json.loads(capsys.readouterr().out)
        assert payload["ok"] is False
        assert "taotell.subnet.runtime" in payload["error"]
        assert "Traceback" not in payload["error"]


def test_packaging_declares_the_console_script() -> None:
    pyproject = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["build-system"]["build-backend"] == "hatchling.build"
    assert pyproject["project"]["scripts"]["taotell"] == "taotell.cli:main"
    assert pyproject["tool"]["hatch"]["build"]["targets"]["wheel"]["packages"] == ["src/taotell"]
    assert pyproject["tool"]["uv"]["package"] is True
    assert pyproject["project"]["version"] == taotell.__version__
    assert callable(cli.main)


def test_delegated_question_list_runs_after_the_merge(capsys) -> None:
    if importlib.util.find_spec("taotell.mechanism") is None:
        pytest.skip("mechanism is not merged into this branch yet")
    assert cli.main(["--data", str(REPO_ROOT / "data"), "question", "list"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    ids = [question["id"] for question in payload["questions"]]
    assert "sn58-uids-600-20261224" in ids
    assert len(ids) >= 10


def test_delegated_help_comes_from_the_mechanism_parser(capsys) -> None:
    if importlib.util.find_spec("taotell.mechanism") is None:
        pytest.skip("mechanism is not merged into this branch yet")
    assert cli.main(["miner", "commit", "--help"]) == 0
    out = capsys.readouterr().out
    assert "--probability-bp" in out
    assert "--keypair-uri" in out


def test_cli_verify_all_default_data_reproduces_live_snapshot(monkeypatch, capsys) -> None:
    monkeypatch.chdir(REPO_ROOT)
    monkeypatch.setenv("TAOTELL_LIVE_ROOT_FILE", "/nonexistent/taotell-live-root")
    assert cli.main(["verify", "--all", "--now", "2026-12-19T00:00:00Z"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["n_failed"] == 0
    assert payload["n_questions"] == 30
