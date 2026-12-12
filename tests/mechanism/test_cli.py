from __future__ import annotations

import json
from pathlib import Path

import pytest
from helpers import (
    CLOSE_NOW,
    FINALIZE_NOW,
    MINER_A,
    NONCE,
    OPEN_NOW,
    OPERATOR,
    REASON_A,
    RESOLVE_NOW,
    SNAPSHOT_PATH,
    chain_question,
)

from taotell.mechanism.cli import main
from taotell.mechanism.live_loop import bootstrap_hotkey, ss58_address
from taotell.mechanism.store import safe_hotkey


def run(capsys, argv):
    code = main(argv)
    captured = capsys.readouterr()
    return code, json.loads(captured.out)


def _add_question(tmp_path, capsys, data):
    question_file = tmp_path / "question.json"
    question_file.write_text(json.dumps(chain_question()), encoding="utf-8")
    code, out = run(capsys, ["--data", data, "question-add", "--file", str(question_file), "--now", OPEN_NOW])
    assert code == 0 and out["ok"] is True
    return out["question"]["id"]


def test_cli_closed_loop(tmp_path, capsys):
    data = str(tmp_path / "data")
    question_id = _add_question(tmp_path, capsys, data)

    code, out = run(
        capsys,
        [
            "--data", data, "commit",
            "--question", question_id,
            "--keypair-uri", "//Alice",
            "--probability-bp", "7000",
            "--reason", REASON_A,
            "--nonce", NONCE,
            "--now", OPEN_NOW,
        ],
    )
    assert code == 0 and out["commit"]["commit"].startswith("sha256:")
    submission_id = out["commit"]["submission_id"]

    code, out = run(
        capsys,
        [
            "--data", data, "reveal",
            "--question", question_id,
            "--keypair-uri", "//Alice",
            "--submission-id", submission_id,
            "--probability-bp", "7000",
            "--reason", REASON_A,
            "--nonce", NONCE,
            "--now", CLOSE_NOW,
        ],
    )
    assert code == 0 and out["reveal"]["probability_bp"] == 7000

    code, out = run(capsys, ["--data", data, "consensus", "--question", question_id])
    assert code == 0 and out["consensus"]["n"] == 1

    code, out = run(
        capsys,
        [
            "--data", data, "resolve",
            "--question", question_id,
            "--snapshot", str(SNAPSHOT_PATH),
            "--operator-uri", "//Dave",
            "--dispute-window-hours", "1",
            "--now", RESOLVE_NOW,
        ],
    )
    assert code == 0 and out["resolution"]["observed"]["value"] == 256
    assert out["resolution"]["status"] == "proposed"

    code, out = run(
        capsys,
        ["--data", data, "finalize", "--question", question_id, "--operator-uri", "//Dave", "--now", FINALIZE_NOW],
    )
    assert code == 0 and out["resolution"]["status"] == "finalized"

    stakes = tmp_path / "stakes.json"
    stakes.write_text(json.dumps({MINER_A.ss58_address: 10 * 10**9}))
    code, out = run(
        capsys,
        [
            "--data", data, "score", "--question", question_id,
            "--operator-uri", "//Dave", "--stakes", str(stakes), "--now", FINALIZE_NOW,
        ],
    )
    assert code == 0 and out["scores"]["scores"][0]["score_bp"] == 9100

    code, out = run(capsys, ["--data", data, "record", "--question", question_id, "--now", FINALIZE_NOW])
    assert code == 0 and out["record"]["n_scores"] == 1

    code, out = run(capsys, ["--data", data, "verify", "--question", question_id, "--now", FINALIZE_NOW])
    assert code == 0 and out["ok"] is True

    code, out = run(capsys, ["--data", data, "weights", "--now", FINALIZE_NOW])
    assert code == 0 and out["rows"] == 1

    code, out = run(capsys, ["--data", data, "show", "--question", question_id])
    assert code == 0 and out["n_scores"] == 1 and out["records"]


def test_cli_commit_refuses_a_domainless_exchange_question(tmp_path, capsys):
    """A venue question with no declared domain exits 2 with a clear error."""
    data = tmp_path / "data"
    question_id = "taousdt-close-150-20261225"
    question = {
        "id": question_id,
        "schema": 2,
        "resolution_source": {
            "kind": "exchange",
            "exchange": "gateio",
            "pair": "TAO_USDT",
            "interval": "1d",
            "candle_open": "2026-12-05T00:00:00Z",
            "field": "close",
            "must_be_closed": True,
        },
        "opens_at": OPEN_NOW,
        "closes_at": CLOSE_NOW,
        "reveal_ends_at": "2026-12-05T22:44:00Z",
        "resolves_at": "2026-12-05T22:48:00Z",
        "status": "open",
    }
    (data / "questions").mkdir(parents=True)
    (data / "questions" / f"{question_id}.json").write_text(
        json.dumps(question), encoding="utf-8"
    )

    code, out = run(
        capsys,
        [
            "--data", str(data), "commit",
            "--question", question_id,
            "--keypair-uri", "//Alice",
            "--probability-bp", "6000",
            "--reason", REASON_A,
            "--nonce", NONCE,
            "--now", OPEN_NOW,
        ],
    )
    assert code == 2
    assert out == {
        "ok": False,
        "error": "SubmissionError: question has no chain_id; refusing to sign (exchange source)",
    }


def test_cli_commit_generates_and_prints_a_usable_nonce(tmp_path, capsys):
    data = str(tmp_path / "data")
    question_id = _add_question(tmp_path, capsys, data)
    code, out = run(
        capsys,
        [
            "--data", data, "commit",
            "--question", question_id,
            "--keypair-uri", "//Alice",
            "--probability-bp", "7000",
            "--reason", REASON_A,
            "--now", OPEN_NOW,
        ],
    )
    assert code == 0 and out["ok"] is True
    assert out["nonce"] and len(out["nonce"]) == 64
    assert out["commit_hash"] == out["commit"]["commit"]
    assert out["submission_id"] == out["commit"]["submission_id"]
    # The printed nonce is the one the reveal needs.
    code, out = run(
        capsys,
        [
            "--data", data, "reveal",
            "--question", question_id,
            "--keypair-uri", "//Alice",
            "--submission-id", out["submission_id"],
            "--probability-bp", "7000",
            "--reason", REASON_A,
            "--nonce", out["nonce"],
            "--now", CLOSE_NOW,
        ],
    )
    assert code == 0 and out["reveal"]["probability_bp"] == 7000


def test_cli_reports_rejections_as_json(tmp_path, capsys):
    data = str(tmp_path / "data")
    question_id = _add_question(tmp_path, capsys, data)
    code, out = run(
        capsys,
        [
            "--data", data, "commit",
            "--question", question_id,
            "--keypair-uri", "//Alice",
            "--probability-bp", "10001",
            "--reason", REASON_A,
            "--nonce", NONCE,
            "--now", OPEN_NOW,
        ],
    )
    assert code == 2 and out["ok"] is False and "InvalidProbability" in out["error"]


def test_cli_verify_returns_nonzero_on_tampering(tmp_path, capsys):
    data = str(tmp_path / "data")
    question_id = _add_question(tmp_path, capsys, data)
    _, out = run(
        capsys,
        [
            "--data", data, "commit", "--question", question_id, "--keypair-uri", "//Alice",
            "--probability-bp", "7000", "--reason", REASON_A, "--nonce", NONCE, "--now", OPEN_NOW,
        ],
    )
    submission_id = out["commit"]["submission_id"]
    run(
        capsys,
        [
            "--data", data, "reveal", "--question", question_id, "--keypair-uri", "//Alice",
            "--submission-id", submission_id, "--probability-bp", "7000", "--reason", REASON_A,
            "--nonce", NONCE, "--now", CLOSE_NOW,
        ],
    )
    run(
        capsys,
        [
            "--data", data, "resolve", "--question", question_id, "--snapshot", str(SNAPSHOT_PATH),
            "--operator-uri", "//Dave", "--dispute-window-hours", "1", "--now", RESOLVE_NOW,
        ],
    )
    run(
        capsys,
        ["--data", data, "finalize", "--question", question_id, "--operator-uri", "//Dave", "--now", FINALIZE_NOW],
    )
    run(capsys, ["--data", data, "score", "--question", question_id, "--operator-uri", "//Dave", "--now", FINALIZE_NOW])
    run(capsys, ["--data", data, "record", "--question", question_id, "--now", FINALIZE_NOW])

    records_dir = Path(data) / "records" / question_id
    score_path = min(records_dir.glob("*.json"))
    for path in records_dir.glob("*.json"):
        if json.loads(path.read_text()).get("type") == "score":
            score_path = path
            break
    raw = json.loads(score_path.read_text())
    raw["score_bp"] = 1
    score_path.write_text(json.dumps(raw))

    code, out = run(capsys, ["--data", data, "verify", "--question", question_id, "--now", FINALIZE_NOW])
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
    assert out["count"] == 30 and len(out["settlements"]) == 20
    assert not any(out["baseline_checks"].values())
    assert set(out["baseline_skipped"]) == {
        "sn674-uids-8-20261209",
        "sn674-emission-300-20261209",
        "sn674-validators-2-20261210",
        "sn674-top1-emission-4500-20261210",
        "sn674-top1-emission-8700-20261214",
        "sn674-uids-8-20261214",
        "sn674-validators-7-20261215",
        "sn674-emission-295p2-20261215",
        "sn674-top1-emission-8900-20261216",
        "sn674-uids-7-20261216",
    }
    by_id = {item["question_id"]: item for item in out["settlements"]}
    assert by_id["sn42-uids-450-20261224"]["outcome"] == 0
    assert by_id["sn58-uids-600-20261224"]["outcome"] == 0
    assert by_id["sn42-uids-700-20261231"]["outcome"] == 0
    assert by_id["sn18-top1-incentive-5500-20261231"]["outcome"] == 1
    assert by_id["taousdt-close-150-20261225"]["void"] is True
    assert by_id["taousdt-close-160-20270101"]["void"] is True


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


def test_question_add_stores_a_document_the_validator_can_load(tmp_path, capsys):
    """P1: `question add` used to write a sealed envelope nothing could load.

    The validator, the exporter and `verify` all validate the question file
    against the question schema, so the extra ``sha256`` key made the documented
    authoring command unusable: ``QuestionSchemaError: unknown keys ['sha256']``,
    the question never loaded, and every later ``verify --all`` failed on the
    resolution that could never be written. The digest is evidence about the
    document, so it is recorded beside it instead of inside it.
    """
    from taotell.mechanism.questions_v2 import check_question
    from taotell.mechanism.store import Store
    from taotell.mechanism.verify import verify_all
    from taotell.subnet.runtime import RuntimeValidator, load_questions

    data = tmp_path / "data"
    question = chain_question()
    question_file = tmp_path / "question.json"
    question_file.write_text(json.dumps(question), encoding="utf-8")
    code, out = run(
        capsys,
        ["--data", str(data), "question-add", "--file", str(question_file), "--now", OPEN_NOW],
    )
    assert code == 0 and out["ok"] is True

    stored = json.loads((data / "questions" / f"{question['id']}.json").read_text(encoding="utf-8"))
    assert "sha256" not in stored, "the file is the question, not a sealed envelope"
    assert check_question(stored) == []

    questions, errors = load_questions(data)
    assert errors == []
    assert [item["id"] for item in questions] == [question["id"]]

    validator = RuntimeValidator(
        data_dir=data,
        network="test",
        netuid=64,
        wallet=object(),
        operator=OPERATOR,
        chain=object(),
    )
    assert question["id"] in validator.services
    assert validator.question_errors == []

    # The digest is not lost: it is printed and recorded beside the question.
    events = [
        json.loads(line) for line in (data / "events.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    created = [event for event in events if event["event"] == "question_created"]
    assert created[-1]["data"]["sha256"] == out["sha256"]

    # ... and verify stays green on the store the command produced.
    report = verify_all(Store.open(data), now=OPEN_NOW)
    assert report["ok"] is True
    assert report["n_pending"] == 1
    assert report["n_failed"] == 0


def test_a_legacy_sealed_question_still_loads(tmp_path):
    """Older stores seal the question file; the reader unwraps it."""
    from taotell.mechanism.store import Store, write_sealed
    from taotell.subnet.runtime import load_questions

    data = tmp_path / "data"
    question = chain_question()
    write_sealed(Store.open(data).question_path(question["id"]), question)

    questions, errors = load_questions(data)
    assert errors == []
    assert questions == [question]
