"""The static build: real files from real records, honest empty states, no CDN."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from .conftest import CHAIN_QUESTION, HOTKEY_A, REPO_ROOT

SPEC = importlib.util.spec_from_file_location("build_site", REPO_ROOT / "scripts" / "build_site.py")
assert SPEC and SPEC.loader
build_site = importlib.util.module_from_spec(SPEC)
sys.modules["build_site"] = build_site
SPEC.loader.exec_module(build_site)


def html_files(out: Path) -> list[Path]:
    return sorted(out.rglob("*.html"))


def test_empty_data_builds_empty_state(tmp_path: Path, empty_data: Path) -> None:
    out = tmp_path / "web"
    summary = build_site.build(empty_data, out, now="2026-12-06T00:00:00Z")
    assert summary["questions"] == 0
    assert summary["pages"] == ["how-it-works.html", "index.html", "track-record.html"]
    assert (out / "assets" / "style.css").is_file()
    assert not (out / "questions").exists()

    index = (out / "index.html").read_text(encoding="utf-8")
    assert "No questions yet." in index
    assert "TaoTell is a prediction subnet on Bittensor" in index
    assert "assets/style.css" in index

    track = (out / "track-record.html").read_text(encoding="utf-8")
    assert "No settled questions yet." in track
    assert "No Brier history yet." in track

    how = (out / "how-it-works.html").read_text(encoding="utf-8")
    assert "674" in how
    assert "not run" in how


def test_settled_data_builds_the_three_pages_and_question_pages(tmp_path: Path, settled_data: Path) -> None:
    out = tmp_path / "web"
    build_site.build(settled_data, out, now="2026-12-06T00:00:00Z")

    index = (out / "index.html").read_text(encoding="utf-8")
    assert CHAIN_QUESTION["title"] in index
    assert f'href="questions/{CHAIN_QUESTION["id"]}.html"' in index
    assert "72%" in index
    assert "subnet growth" in index.lower()
    assert "2026-12-19T12:00:00Z" in index

    question_path = out / "questions" / f"{CHAIN_QUESTION['id']}.html"
    question = question_path.read_text(encoding="utf-8")
    for expected in (
        "72%",
        "Settlement rules",
        "SubnetworkN",
        "Void conditions",
        "Distribution of miner forecasts",
        "Timeline",
        "Settlement record",
        "YES",
        "312",
        "0.0784",
        "0.9216",
        "read-only",
    ):
        assert expected in question, expected
    assert "Miner entry" in question

    track = (out / "track-record.html").read_text(encoding="utf-8")
    assert "Calibration" in track
    assert "Hit rate by category" in track
    assert "Miner leaderboard" in track
    assert "not ranked" in track

    how = (out / "how-it-works.html").read_text(encoding="utf-8")
    assert "Attack checks" in how
    assert "Bittensor testnet" in how
    assert "8597537" in how
    assert "chosen by this project" in how


def test_no_external_resources(tmp_path: Path, settled_data: Path) -> None:
    out = tmp_path / "web"
    build_site.build(settled_data, out)
    for path in html_files(out):
        text = path.read_text(encoding="utf-8")
        assert "http://" not in text, path
        assert "https://" not in text, path
        assert 'src="http' not in text, path
    css = (out / "assets" / "style.css").read_text(encoding="utf-8")
    assert "http://" not in css and "https://" not in css


def test_pages_are_responsive_ready(tmp_path: Path, settled_data: Path) -> None:
    out = tmp_path / "web"
    build_site.build(settled_data, out)
    for path in html_files(out):
        assert '<meta name="viewport" content="width=device-width, initial-scale=1">' in path.read_text(
            encoding="utf-8"
        ), path
    css = (out / "assets" / "style.css").read_text(encoding="utf-8")
    assert "@media (max-width: 720px)" in css
    assert "@media (max-width: 520px)" in css
    assert "overflow-wrap: break-word" in css


def test_markup_is_escaped(tmp_path: Path, settled_data: Path) -> None:
    path = settled_data / "questions" / f"{CHAIN_QUESTION['id']}.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["title"] = '<script>alert("x")</script> 450 UIDs'
    path.write_text(json.dumps(payload), encoding="utf-8")

    out = tmp_path / "web"
    build_site.build(settled_data, out)
    index = (out / "index.html").read_text(encoding="utf-8")
    assert "<script>alert" not in index
    assert "&lt;script&gt;" in index


def test_removed_questions_are_cleaned_up(tmp_path: Path, settled_data: Path) -> None:
    out = tmp_path / "web"
    stale = out / "questions" / "gone-20261201.html"
    stale.parent.mkdir(parents=True)
    stale.write_text("old", encoding="utf-8")
    keep = out / "questions" / "notes.md"
    keep.write_text("not generated", encoding="utf-8")

    build_site.build(settled_data, out)
    assert not stale.exists()
    assert keep.exists()


def test_generated_query_links_are_built(tmp_path: Path, settled_data: Path) -> None:
    out = tmp_path / "web"
    build_site.build(settled_data, out)
    question = (out / "questions" / f"{CHAIN_QUESTION['id']}.html").read_text(encoding="utf-8")
    # Question pages sit one level down and must link back to the board.
    assert 'href="../index.html"' in question
    assert 'href="../assets/style.css"' in question


@pytest.mark.parametrize("page", ["index.html", "track-record.html", "how-it-works.html"])
def test_navigation_marks_the_current_page(tmp_path: Path, settled_data: Path, page: str) -> None:
    out = tmp_path / "web"
    build_site.build(settled_data, out)
    html = (out / page).read_text(encoding="utf-8")
    assert f'href="{page}" aria-current="page"' in html
    if page != "track-record.html":
        # Miner hotkeys belong to the question page and the API, not to the board.
        assert HOTKEY_A not in html


def test_summary_is_stable(tmp_path: Path, settled_data: Path) -> None:
    out = tmp_path / "web"
    summary = build_site.build(settled_data, out, now="2026-12-06T00:00:00Z")
    assert summary["questions"] == 2
    assert summary["settled"] == 1
    assert summary["records"] == 11
    assert summary["skipped_files"] == 0
    assert summary["generated_at"] == "2026-12-06T00:00:00Z"
