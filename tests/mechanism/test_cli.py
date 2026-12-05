from __future__ import annotations

import json
from pathlib import Path

import pytest

from taotell.mechanism.cli import main
from taotell.mechanism.live_loop import bootstrap_hotkey, ss58_address
from taotell.mechanism.store import safe_hotkey

from helpers import (
    CLOSE_NOW,
    HOTKEY_A,
    NONCE,
    OPEN_NOW,
    REASON_A,
    RESOLVE_NOW,
    SNAPSHOT_PATH,
    chain_question,
)


def run(capsys, argv):
    code = main(argv)
    captured = capsys.readouterr()
    return code, json.loads(captured.out)


def test_cli_closed_loop(tmp_path, capsys):
    data = str(tmp_path / "data")
    question_file = tmp_path / "question.json"
    question_file.write_text(json.dumps(chain_question()), encoding="utf-8")

    code, out = run(capsys, ["--data", data, "question-add", "--file", str(question_file), "--now", OPEN_NOW])
    assert code == 0 and out["ok"] is True
    question_id = out["question"]["id"]

    code, out = run(
        capsys,
        [
            "--data", data,
            "commit",
            "--question", question_id,
            "--hotkey", HOTKEY_A,
            "--probability", "0.7",
            "--reason", REASON_A,
            "--nonce", NONCE,
            "--stake", "12.5",
            "--block", "100",
            "--now", OPEN_NOW,
        ],
    )
    assert code == 0 and out["submission"]["commit"].startswith("sha256:")

    code, out = run(
        capsys,
        [
            "--data", data,
            "reveal",
            "--question", question_id,
            "--hotkey", HOTKEY_A,
            "--probability", "0.70",
            "--reason", REASON_A,
            "--nonce", NONCE,
            "--now", CLOSE_NOW,
        ],
    )
    assert code == 0 and out["submission"]["probability"] == 0.7

    code, out = run(capsys, ["--data", data, "consensus", "--question", question_id])
    assert code == 0 and out["consensus"]["n"] == 1

    code, out = run(
        capsys,
        ["--data", data, "resolve", "--question", question_id, "--snapshot", str(SNAPSHOT_PATH), "--now", RESOLVE_NOW],
    )
    assert code == 0 and out["resolution"]["observed"] == 256

    for command in ("score", "record"):
        code, out = run(capsys, ["--data", data, command, "--question", question_id, "--now", RESOLVE_NOW])
        assert code == 0 and out["ok"] is True

    code, out = run(capsys, ["--data", data, "verify", "--question", question_id, "--now", RESOLVE_NOW])
    assert code == 0 and out["ok"] is True

    code, out = run(capsys, ["--data", data, "question-list"])
    assert code == 0 and [item["id"] for item in out["questions"]] == [question_id]

    code, out = run(capsys, ["--data", data, "weights", "--now", RESOLVE_NOW])
    assert code == 0 and out["rows"] == 1

    code, out = run(capsys, ["--data", data, "show", "--question", question_id])
    assert code == 0 and out["n_scores"] == 1 and out["record_sha256"].startswith("sha256:")


def test_cli_reports_rejections_as_json(tmp_path, capsys):
    data = str(tmp_path / "data")
    question_file = tmp_path / "question.json"
    question_file.write_text(json.dumps(chain_question()), encoding="utf-8")
    run(capsys, ["--data", data, "question-add", "--file", str(question_file), "--now", OPEN_NOW])
    code, out = run(
        capsys,
        [
            "--data", data,
            "commit",
            "--question", "netu64-registered-miners-250-20261205",
            "--hotkey", HOTKEY_A,
            "--probability", "0.712",
            "--reason", REASON_A,
            "--nonce", NONCE,
            "--now", OPEN_NOW,
        ],
    )
    assert code == 2 and out["ok"] is False and "InvalidProbability" in out["error"]


def test_cli_verify_returns_nonzero_on_tampering(tmp_path, capsys):
    data = str(tmp_path / "data")
    question_file = tmp_path / "question.json"
    question_file.write_text(json.dumps(chain_question()), encoding="utf-8")
    run(capsys, ["--data", data, "question-add", "--file", str(question_file), "--now", OPEN_NOW])
    question_id = "netu64-registered-miners-250-20261205"
    run(
        capsys,
        [
            "--data", data,
            "commit",
            "--question", question_id,
            "--hotkey", HOTKEY_A,
            "--probability", "0.7",
            "--reason", REASON_A,
            "--nonce", NONCE,
            "--stake", "1",
            "--block", "1",
            "--now", OPEN_NOW,
        ],
    )
    run(
        capsys,
        [
            "--data", data,
            "reveal",
            "--question", question_id,
            "--hotkey", HOTKEY_A,
            "--probability", "0.7",
            "--reason", REASON_A,
            "--nonce", NONCE,
            "--now", CLOSE_NOW,
        ],
    )
    run(capsys, ["--data", data, "resolve", "--question", question_id, "--snapshot", str(SNAPSHOT_PATH), "--now", RESOLVE_NOW])
    run(capsys, ["--data", data, "score", "--question", question_id, "--now", RESOLVE_NOW])
    run(capsys, ["--data", data, "record", "--question", question_id, "--now", RESOLVE_NOW])

    scores_path = Path(data) / "scores" / f"{question_id}.json"
    raw = json.loads(scores_path.read_text())
    raw["scores"][0]["score"] = 0.123
    scores_path.write_text(json.dumps(raw))

    code, out = run(capsys, ["--data", data, "verify", "--question", question_id, "--now", RESOLVE_NOW])
    assert code == 1 and out["ok"] is False


def test_cli_validates_and_settles_the_v2_question_registry(capsys):
    repo = Path(__file__).resolve().parents[2]
    code, out = run(
        capsys,
        [
            "questions-v2",
            "--dir", str(repo / "data" / "questions"),
            "--baseline", str(repo / "data" / "baselines" / "mainnet" / "9659014.json"),
        ],
    )
    assert code == 0 and out["ok"] is True
    assert out["count"] == 10 and len(out["settlements"]) == 10
    assert out["baseline"]["block_number"] == 9659014
    assert not any(out["baseline_checks"].values())
    by_id = {item["question_id"]: item for item in out["settlements"]}
    assert by_id["sn42-uids-450-20261224"]["outcome"] == 0
    assert by_id["sn130-uids-256-20261224"]["outcome"] == 1
    assert by_id["taousdt-close-150-20261225"]["void"] is True


def test_bootstrap_hotkeys_are_valid_and_deterministic():
    addresses = [bootstrap_hotkey(index) for index in (1, 2, 3)]
    assert len(set(addresses)) == 3
    for address in addresses:
        assert len(address) == 48 and address.startswith("5")
        safe_hotkey(address)
    assert bootstrap_hotkey(1) == addresses[0]


def test_ss58_checksum_rejects_a_wrong_length_key():
    with pytest.raises(ValueError):
        ss58_address(b"\x01" * 31)
    with pytest.raises(ValueError):
        ss58_address(b"\x01" * 32, prefix=128)
