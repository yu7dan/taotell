"""The JSON exporter: ``build/*.json`` is what the Next.js site renders.

Every assertion here is about the page's data contract, not the page: the same
dataset must produce the same counts through :mod:`taotell.api.views`, the API
and the exporter. A number that differs between them is a bug, not a rounding
difference.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from taotell import cli
from taotell.api import Dataset, export, handle, views

from .conftest import CHAIN_QUESTION, HOTKEY_A, OBSERVED_AT, PRICE_QUESTION, REPO_ROOT


def read_export(root: Path, relative: str) -> dict:
    return json.loads((root / relative).read_text(encoding="utf-8"))


@pytest.fixture
def exported(settled_data: Path, tmp_path: Path) -> dict:
    out = tmp_path / "build"
    summary = export.write_export(settled_data, out, now=OBSERVED_AT)
    return {"out": out, "summary": summary}


def test_export_writes_the_documented_file_groups(exported: dict) -> None:
    out, summary = exported["out"], exported["summary"]
    assert (out / "questions.json").is_file()
    assert (out / "scores.json").is_file()
    assert (out / "status.json").is_file()
    assert (out / "questions" / f"{CHAIN_QUESTION['id']}.json").is_file()
    assert (out / "questions" / f"{PRICE_QUESTION['id']}.json").is_file()
    assert summary["files"] == sorted(summary["files"])
    assert summary["question_files"] == 2
    assert summary["questions"] == 2
    assert summary["settled"] == 1


def test_export_writes_the_frozen_health_envelope(
    settled_dataset: Dataset, exported: dict
) -> None:
    """``build/api/health.json`` is the live router's /health, frozen to a file."""
    health = read_export(exported["out"], "api/health.json")
    assert health == handle(settled_dataset, "GET", "/health")[1]
    assert health["ok"] is True
    assert sorted(health) == ["data", "next_cursor", "ok", "updated_at"]
    assert health["data"]["questions"] == 2
    assert health["data"]["settled"] == 1
    assert health["updated_at"] == settled_dataset.updated_at()


def test_questions_file_matches_the_board_view(settled_dataset: Dataset, exported: dict) -> None:
    payload = read_export(exported["out"], "questions.json")
    board = views.board(settled_dataset, now=OBSERVED_AT)
    assert [row["id"] for row in payload["questions"]] == [row["id"] for row in board["rows"]]
    for row, expected in zip(payload["questions"], board["rows"], strict=True):
        assert row["title"] == expected["title"]
        assert row["status"] == expected["status"]
        assert row["consensus_pct"] == expected["consensus_pct"]
        assert row["participants"] == expected["participants"]
    assert payload["counts"] == board["counts"]
    assert payload["waves"] == board["waves"]
    assert payload["next_event"] == board["next_event"]
    assert payload["generated_at"] == OBSERVED_AT


def test_scores_file_matches_the_track_record(settled_dataset: Dataset, exported: dict) -> None:
    payload = read_export(exported["out"], "scores.json")
    track = views.track_record(settled_dataset, now=OBSERVED_AT)
    assert payload["settled_questions"] == track["settled_questions"] == 1
    assert payload["scored_questions"] == track["scored_questions"] == 1
    assert payload["scores"] == track["scores"] == 3
    assert payload["per_question"] == track["per_question"]
    assert payload["leaderboard"] == track["leaderboard"]
    assert payload["calibration"] == track["calibration"]
    assert payload["min_ranked_questions"] == track["min_ranked_questions"]
    # the cumulative series is derived, never a second reading of the store
    assert len(payload["cumulative"]) == payload["scored_questions"]
    assert payload["cumulative"][0]["mean_brier"] == payload["per_question"][0]["mean_brier"]


def test_question_file_matches_the_question_view(settled_dataset: Dataset, exported: dict) -> None:
    payload = read_export(exported["out"], f"questions/{CHAIN_QUESTION['id']}.json")
    view = views.question_view(settled_dataset, CHAIN_QUESTION["id"])
    assert view is not None
    for key in ("question", "status", "rules", "timeline", "histogram", "settlement", "scores"):
        assert payload[key] == view[key], key
    assert payload["id"] == CHAIN_QUESTION["id"]
    assert payload["settlement"]["anchor"]["block_number"] == 9659014


def test_status_file_carries_live_state_and_both_networks(exported: dict) -> None:
    status = read_export(exported["out"], "status.json")
    assert status["counts"]["questions"] == 2
    assert status["counts"]["settled"] == 1
    settlement = status["last_settlement"]
    assert settlement["question_id"] == CHAIN_QUESTION["id"]
    assert settlement["anchor_block"] == 9659014
    assert settlement["outcome_label"] == "YES"
    assert settlement["mean_brier"] == pytest.approx(0.096967)
    assert status["settlements"] == 1
    # two network states, never merged (P0-4)
    assert status["chains"]["scoring"]["chain_id"] == "test"
    assert status["chains"]["data"]["chain_id"] == "mainnet"
    assert status["chains"]["scoring"]["genesis_hash"].startswith("0x")
    assert len(status["chains"]["scoring"]["genesis_hash"]) == 66
    assert status["chains"]["data"]["genesis_hash"] != status["chains"]["scoring"]["genesis_hash"]
    assert status["chains"]["scoring"]["genesis_hash"] == (
        "0x8f9cf856bf558a14440e75569c9e58594757048d7b3a84b5d25f6bd978263105"
    )
    assert status["chains"]["data"]["genesis_hash"] == (
        "0x2f0555cc76fc2840a25a6ea3b9637146806f1f44b090c175ffde2a7e5ab36c03"
    )
    assert status["verify"]["record_store"].startswith("uv run taotell verify")
    assert status["network"]["netuid"] == 674
    assert status["generated_at"] == OBSERVED_AT


def test_question_network_marks_a_chain_question_signable(exported: dict) -> None:
    payload = read_export(exported["out"], f"questions/{CHAIN_QUESTION['id']}.json")
    network = payload["network"]
    assert network["kind"] == "chain"
    assert network["chain_id"] == "mainnet"
    assert network["signable"] is True
    assert network["genesis_hash"].startswith("0x")
    assert payload["scoring_chain"]["chain_id"] == "test"


def test_question_network_reports_a_missing_chain_id(exported: dict) -> None:
    """A runtime-built price question without a declared domain stays unsignable."""
    payload = read_export(exported["out"], f"questions/{PRICE_QUESTION['id']}.json")
    network = payload["network"]
    assert network["kind"] == "exchange"
    assert network["chain_id"] is None
    assert network["signable"] is False
    assert network["signable_note"]


def test_question_network_shows_a_price_question_record_domain() -> None:
    """The venue is the value source; ``chain_id`` is the record's network."""
    network = export.question_network({**PRICE_QUESTION, "chain_id": "mainnet"})
    assert network["kind"] == "exchange"
    assert network["chain_id"] == "mainnet"
    assert network["genesis_hash"].startswith("0x")
    assert network["source"] == "exchange candle close"
    assert "gateio" in network["label"]
    assert network["signable"] is True
    assert "signable_note" not in network


def test_registry_price_questions_are_signable_in_the_export(tmp_path: Path) -> None:
    """End to end: the four published price files now carry a domain."""
    out = tmp_path / "build"
    export.write_export(REPO_ROOT / "data", out, now=OBSERVED_AT)
    for question_id in (
        "btcusdt-close-45000-20261225",
        "btcusdt-close-48000-20270101",
        "taousdt-close-150-20261225",
        "taousdt-close-160-20270101",
    ):
        payload = read_export(out, f"questions/{question_id}.json")
        network = payload["network"]
        assert network["kind"] == "exchange"
        assert network["chain_id"] == "mainnet"
        assert network["signable"] is True
        assert "signable_note" not in network


def test_export_is_deterministic(settled_data: Path, tmp_path: Path) -> None:
    first, second = tmp_path / "a", tmp_path / "b"
    export.write_export(settled_data, first, now=OBSERVED_AT)
    export.write_export(settled_data, second, now=OBSERVED_AT)
    files = sorted(path.relative_to(first) for path in first.rglob("*.json"))
    assert files
    for relative in files:
        assert (first / relative).read_bytes() == (second / relative).read_bytes(), relative


def test_export_prunes_a_removed_question(settled_data: Path, tmp_path: Path) -> None:
    out = tmp_path / "build"
    export.write_export(settled_data, out, now=OBSERVED_AT)
    stale = out / "questions" / "gone-20261231.json"
    stale.write_text("{}", encoding="utf-8")
    summary = export.write_export(settled_data, out, now=OBSERVED_AT)
    assert not stale.exists()
    assert summary["removed_files"] == 1


def test_empty_store_invents_nothing(empty_data: Path, tmp_path: Path) -> None:
    out = tmp_path / "build"
    summary = export.write_export(empty_data, out, now=OBSERVED_AT)
    questions = read_export(out, "questions.json")
    scores = read_export(out, "scores.json")
    status = read_export(out, "status.json")
    assert questions["questions"] == []
    assert questions["counts"]["questions"] == 0
    assert scores["settled_questions"] == 0
    assert scores["per_question"] == []
    assert scores["cumulative"] == []
    assert status["last_settlement"] is None
    assert status["settlements"] == 0
    assert status["sample_settlement"] is None
    assert summary["question_files"] == 0


def test_cli_build_site_writes_the_export(settled_data: Path, tmp_path: Path, capsys) -> None:
    out = tmp_path / "build"
    code = cli.main(
        ["build-site", "--data", str(settled_data), "--out", str(out), "--format", "json", "--now", OBSERVED_AT]
    )
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["question_files"] == 2
    assert (out / "status.json").is_file()
    assert payload["sample_settlement"] is False  # no evidence store next to this fixture


def test_cli_build_site_rejects_html_format(settled_data: Path) -> None:
    with pytest.raises(SystemExit):
        cli.main(["build-site", "--data", str(settled_data), "--format", "html"])


def test_script_format_json_writes_the_same_files(settled_data: Path, tmp_path: Path, capsys) -> None:
    from .conftest import load_build_site

    build_site = load_build_site()
    out = tmp_path / "build"
    code = build_site.main(
        ["--data", str(settled_data), "--out", str(out), "--format", "json", "--now", OBSERVED_AT]
    )
    assert code == 0
    printed = capsys.readouterr().out
    assert "questions.json" in printed
    assert (out / "status.json").is_file()
    assert (out / "questions" / f"{PRICE_QUESTION['id']}.json").is_file()


def test_real_store_exports_every_question(tmp_path: Path) -> None:
    """The committed data/ must export without a warning and with one file per question."""
    data = REPO_ROOT / "data"
    out = tmp_path / "build"
    summary = export.write_export(data, out, now=OBSERVED_AT)
    assert summary["skipped_files"] == 0
    assert summary["warnings"] == []
    dataset = Dataset.load(data, now=OBSERVED_AT)
    assert summary["questions"] == len(dataset.questions) == len(dataset.question_ids())
    assert summary["question_files"] == len(dataset.questions)
    payload = read_export(out, "questions.json")
    assert {row["id"] for row in payload["questions"]} == set(dataset.questions)
    # Display strings are prose, not exporter markup: every question page renders
    # `rules[].value` verbatim, so a backtick, an empty formula call or a raw JSON
    # anchor would reach the reader exactly as written.
    for question_id in dataset.question_ids():
        detail = read_export(out, f"questions/{question_id}.json")
        assert [row["label"] for row in detail["rules"]] == [
            "Source",
            "Anchor",
            "Rule",
            "Window",
        ]
        for row in detail["rules"]:
            value = row["value"]
            assert "`" not in value, (question_id, row)
            assert "();" not in value, (question_id, row)
            assert not value.lstrip().startswith("{"), (question_id, row)


def test_sample_settlement_reads_the_published_g1_store(tmp_path: Path) -> None:
    sample_data = REPO_ROOT / "docs" / "evidence" / "g1" / "data"
    if not sample_data.is_dir():
        pytest.skip("published G1 store is not in this checkout")
    summary = export.write_export(REPO_ROOT / "data", tmp_path / "build", now=OBSERVED_AT, sample_data=sample_data)
    status = read_export(tmp_path / "build", "status.json")
    sample = status["sample_settlement"]
    assert summary["sample_settlement"] is True
    assert sample["source"] == "docs/evidence/g1/data"
    assert sample["settlement"]["anchor_block"] == 8599429
    assert sample["settlement"]["status"] == "finalized"
    assert sample["settlement"]["finalized_at"] == "2026-12-06T05:56:01.87255Z"
    assert sample["settlement"]["outcome_label"] == "YES"
    assert sample["settlement"]["n_scores"] >= 1
    assert sample["commits"][0]["submission_id"]
    assert sample["reveals"][0]["probability_bp"] == 8000
    assert sample["reveals"][0]["nonce"]
    assert sample["reveals"][0]["submission_id"] == sample["commits"][0]["submission_id"]
    assert sample["score_records"][0]["brier"] == pytest.approx(0.04)
    assert sample["verify"].startswith("uv run python -m taotell.cli verify")


def test_exported_settlement_uses_only_finalized_records(settled_data: Path) -> None:
    """A proposed resolution is not a settlement: the production store must not count it."""
    path = next((settled_data / "resolutions" / CHAIN_QUESTION["id"]).glob("*.json"))
    record = json.loads(path.read_text(encoding="utf-8"))
    record["status"] = "proposed"
    record["finalized_at"] = None
    path.write_text(json.dumps(record), encoding="utf-8")

    dataset = Dataset.load(settled_data, now=OBSERVED_AT)
    assert export.settlements(dataset) == []
    rows = export.settlements(dataset, finalized_only=False)
    assert [row["status"] for row in rows] == ["proposed"]
    assert rows[0]["finalized_at"] is None


def test_exported_question_count_matches_the_api(tmp_path: Path) -> None:
    """Same numbers through the API router and the exporter (one projection, not two)."""
    data = REPO_ROOT / "data"
    out = tmp_path / "build"
    export.write_export(data, out, now=OBSERVED_AT)
    dataset = Dataset.load(data, now=OBSERVED_AT)
    from taotell.api import server

    envelope, _ = server.route(dataset, "/questions", {"limit": ["100"]})
    api_ids = [row["id"] for row in envelope["data"]["questions"]]
    exported_ids = [row["id"] for row in read_export(out, "questions.json")["questions"]]
    assert api_ids == exported_ids


def test_export_creates_the_directory_for_a_fresh_out(tmp_path: Path) -> None:
    fresh = tmp_path / "nested" / "build"
    assert not fresh.exists()
    export.write_export(REPO_ROOT / "data", fresh, now=OBSERVED_AT)
    assert (fresh / "status.json").is_file()


def test_settled_fixture_has_a_resolution_and_scores(settled_data: Path) -> None:
    """Guard the fixture itself: a test that passes because the store is empty proves nothing."""
    dataset = Dataset.load(settled_data, now=OBSERVED_AT)
    assert dataset.settled() == [CHAIN_QUESTION["id"]]
    scores = dataset.scores[CHAIN_QUESTION["id"]]
    assert {row["miner_hotkey"] for row in scores} == {HOTKEY_A, "5GYZJnTTe9FikD9xnpARDhdJFGNeap3KaU5U4pjJvCTEjohn", "5Gmz73uKijcMgdzpnGcxrFDUgNdnCdndKsCC5vzHne6FYbps"}


def test_zero_forecast_settlement_is_settled_but_not_scored(tmp_path: Path) -> None:
    """settled counts finalized resolutions; scored_questions counts only scored ones."""
    from .conftest import build_settled, resolution_record, write_json

    root = build_settled(tmp_path / "data")
    zero_id = "sn140-uids-301-20261220"
    zero_question = {
        **CHAIN_QUESTION,
        "id": zero_id,
        "title": "Will subnet 140 have at least 301 registered UIDs at 2026-12-20T00:00:00Z?",
    }
    write_json(root / "questions" / f"{zero_id}.json", zero_question)
    zero_resolution = resolution_record(zero_id, outcome=1, observed="301")
    write_json(
        root / "resolutions" / zero_id / f"{zero_resolution['id'].split(':', 1)[1]}.json",
        zero_resolution,
    )
    dataset = Dataset.load(root, now=OBSERVED_AT)
    assert set(dataset.settled()) == {CHAIN_QUESTION["id"], zero_id}
    assert dataset.scores.get(zero_id, []) == []

    out = tmp_path / "build"
    summary = export.write_export(root, out, now=OBSERVED_AT)
    status = read_export(out, "status.json")
    scores = read_export(out, "scores.json")
    health = read_export(out, "api/health.json")

    # Fixture has 2 settled resolutions; only CHAIN_QUESTION has 3 scored forecasts.
    assert status["counts"]["settled"] == 2
    assert status["counts"]["scored_questions"] == 1
    assert status["scoreboard"]["settled_questions"] == 2
    assert status["scoreboard"]["scored_questions"] == 1
    assert status["scoreboard"]["scores"] == 3
    assert scores["settled_questions"] == 2
    assert scores["scored_questions"] == 1
    assert scores["scores"] == 3
    assert len(scores["per_question"]) == 1
    assert [row["id"] for row in scores["per_question"]] == [CHAIN_QUESTION["id"]]
    assert len(scores["cumulative"]) == 1
    assert all(row["id"] != zero_id for row in scores["per_question"])
    assert health["data"]["settled"] == 2
    assert health["data"]["scored_questions"] == 1
    assert summary["settled"] == 2
    # The zero-forecast settlement has no fabricated score file or score rows.
    assert not (root / "scores" / zero_id).exists()
    track = views.track_record(dataset, now=OBSERVED_AT)
    assert track["settled_questions"] == 2
    assert track["scored_questions"] == 1
    assert len(track["per_question"]) == 1


def test_default_data_dir_env_then_live_root_pointer_then_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from taotell.api.paths import resolve_default_data_dir

    monkeypatch.delenv("TAOTELL_DATA_DIR", raising=False)
    monkeypatch.delenv("TAOTELL_LIVE_ROOT_FILE", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert resolve_default_data_dir("/repo/data") == "/repo/data"

    live = tmp_path / "live-root"
    (live / "data" / "questions").mkdir(parents=True)
    (live / "data" / "questions" / "q.json").write_text("{}\n", encoding="utf-8")
    pointer = tmp_path / "home" / ".config" / "taotell" / "live-root"
    pointer.parent.mkdir(parents=True)
    pointer.write_text(str(live) + "\n", encoding="utf-8")
    assert resolve_default_data_dir("/repo/data") == str(live / "data")

    other = tmp_path / "other-root"
    (other / "data" / "questions").mkdir(parents=True)
    monkeypatch.setenv("TAOTELL_LIVE_ROOT_FILE", str(tmp_path / "pointer-override"))
    (tmp_path / "pointer-override").write_text(str(other), encoding="utf-8")
    assert resolve_default_data_dir("/repo/data") == str(other / "data")

    monkeypatch.setenv("TAOTELL_DATA_DIR", str(tmp_path / "explicit"))
    assert resolve_default_data_dir("/repo/data") == str(tmp_path / "explicit")


def test_cli_build_site_default_follows_live_root_pointer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
) -> None:
    from .conftest import build_settled

    live = tmp_path / "live-root"
    build_settled(live / "data")
    monkeypatch.delenv("TAOTELL_DATA_DIR", raising=False)
    monkeypatch.delenv("TAOTELL_LIVE_ROOT_FILE", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    pointer = tmp_path / "home" / ".config" / "taotell" / "live-root"
    pointer.parent.mkdir(parents=True)
    pointer.write_text(str(live), encoding="utf-8")

    out = tmp_path / "out"
    code = cli.main(["build-site", "--out", str(out), "--format", "json", "--now", OBSERVED_AT])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["questions"] == 2
    assert payload["settled"] == 1
