"""The static build: real files from real records, honest empty states, no CDN."""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

from .conftest import CHAIN_QUESTION, HOTKEY_A, PRICE_QUESTION, REPO_ROOT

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
    assert "No questions yet" in index
    assert "The open forecast record for Bittensor." in index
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
    assert "19 Dec 2026, 12:00 UTC" in index
    assert 'datetime="2026-12-19T12:00:00Z"' in index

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
    """Links to the project pages are fine; nothing may load from another host."""
    allowed = ("https://github.com/yu7dan/taotell", "https://taotell-site.vercel.app")
    out = tmp_path / "web"
    build_site.build(settled_data, out)
    for path in html_files(out):
        text = path.read_text(encoding="utf-8")
        assert "<script" not in text, path
        assert 'src="http' not in text, path
        assert "url(http" not in text, path
        for url in re.findall(r"https?://[^\"'\s]+", text):
            assert url.startswith(allowed), (path, url)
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


# --- structure, banners and honest runtime facts ----------------------------

H1_RE = re.compile(r"<h1\b[^>]*>(.*?)</h1>", re.DOTALL)


def test_every_page_has_one_h1_and_a_main_landmark(tmp_path: Path, settled_data: Path) -> None:
    out = tmp_path / "web"
    build_site.build(settled_data, out, now="2026-12-06T00:00:00Z")
    pages = html_files(out)
    assert len(pages) == 5  # board, track record, how it works, two questions
    for path in pages:
        html = path.read_text(encoding="utf-8")
        assert len(H1_RE.findall(html)) == 1, f"{path}: expected exactly one <h1>"
        assert html.count("<main") == 1, f"{path}: expected one <main>"
        assert html.count("</main>") == 1, f"{path}: unclosed <main>"
        assert html.index("<main") < html.index("</main>")
        assert html.index("<main") > html.index("<header")
        assert html.index("</main>") < html.index("<footer")


def test_board_headings_state_the_page_purpose(tmp_path: Path, settled_data: Path) -> None:
    out = tmp_path / "web"
    build_site.build(settled_data, out, now="2026-12-06T00:00:00Z")
    board_html = (out / "index.html").read_text(encoding="utf-8")
    track_html = (out / "track-record.html").read_text(encoding="utf-8")
    how_html = (out / "how-it-works.html").read_text(encoding="utf-8")
    assert H1_RE.findall(board_html)[0] == "The open forecast record for Bittensor."
    assert H1_RE.findall(track_html)[0] == "The public scoreboard for TaoTell forecasts."
    assert H1_RE.findall(how_html)[0] == "The open forecast record for Bittensor."
    # the plain-language sentence is the subhead, not the heading
    for html in (board_html, how_html):
        assert 'class="hero-sub"' in html
        assert "Miners submit one probability per question." in html


def test_empty_build_has_the_same_structure(tmp_path: Path, empty_data: Path) -> None:
    out = tmp_path / "web"
    build_site.build(empty_data, out, now="2026-12-06T00:00:00Z")
    for path in html_files(out):
        html = path.read_text(encoding="utf-8")
        assert len(H1_RE.findall(html)) == 1, path
        assert html.count("<main") == 1, path


def test_labelled_build_shows_a_visible_banner(tmp_path: Path, settled_data: Path) -> None:
    out = tmp_path / "web"
    summary = build_site.build(
        settled_data, out, now="2026-12-06T00:00:00Z", label="SYNTHETIC FIXTURE"
    )
    assert summary["label"] == "SYNTHETIC FIXTURE"
    for path in html_files(out):
        html = path.read_text(encoding="utf-8")
        assert 'class="banner"' in html, path
        assert "SYNTHETIC FIXTURE" in html, path
        assert "not production subnet data" in html, path
        # the banner sits above the site header, so it cannot be missed
        assert html.index('class="banner"') < html.index("<header")


def test_normal_build_has_no_banner(tmp_path: Path, settled_data: Path) -> None:
    out = tmp_path / "web"
    summary = build_site.build(settled_data, out)
    assert summary["label"] is None
    for path in html_files(out):
        assert 'class="banner"' not in path.read_text(encoding="utf-8"), path


def test_weights_state_is_the_revealed_row(tmp_path: Path, settled_data: Path) -> None:
    # drand round 34571430: block 8597956 holds weights_storage {"0": {"1": 1.0}}.
    out = tmp_path / "web"
    build_site.build(settled_data, out, now="2026-12-06T00:00:00Z")
    how = (out / "how-it-works.html").read_text(encoding="utf-8")
    assert "First weights set · block 8597956 · UID 0 -&gt; UID 1 (1.0)" in how
    assert "commit extrinsic 8597707-0005" in how
    assert "reveal pending" not in how
    assert "Weight commit submitted" not in how


def test_pending_weight_state_is_still_supported(tmp_path: Path, settled_data: Path) -> None:
    # Override for a network whose timelocked commit has not been revealed yet.
    from .conftest import write_json

    write_json(
        settled_data / "mechanism" / "facts.json",
        {"network": {"weights_state": "pending_reveal", "weights_reveal_round": 34571430}},
    )
    out = tmp_path / "web"
    build_site.build(settled_data, out, now="2026-12-06T00:00:00Z")
    how = (out / "how-it-works.html").read_text(encoding="utf-8")
    assert "Weight commit submitted; reveal pending" in how
    assert "reveal round 34571430" in how
    assert "First weights set" not in how


def test_advertised_miner_commands_are_real(tmp_path: Path, settled_data: Path) -> None:
    from taotell import cli

    out = tmp_path / "web"
    build_site.build(settled_data, out, now="2026-12-06T00:00:00Z")
    question = (out / "questions" / f"{CHAIN_QUESTION['id']}.html").read_text(encoding="utf-8")
    assert f"taotell miner commit --question {CHAIN_QUESTION['id']}" in question
    assert "--keypair-uri" in question
    assert "--nonce" in question
    assert f"taotell miner reveal --question {CHAIN_QUESTION['id']}" in question
    assert "taotell miner status --hotkey" in question

    how = (out / "how-it-works.html").read_text(encoding="utf-8")
    assert "<code>taotell miner commit</code>" in how
    assert "`taotell" not in how  # rendered as <code>, not as literal backticks

    # the routes the page advertises exist in the CLI dispatcher
    assert ("miner", "commit") in cli.MECHANISM_ROUTES
    assert ("miner", "reveal") in cli.MECHANISM_ROUTES


def test_hero_heading_is_a_headline(tmp_path: Path, settled_data: Path) -> None:
    out = tmp_path / "web"
    build_site.build(settled_data, out, now="2026-12-19T13:00:00Z")
    css = (out / "assets" / "style.css").read_text(encoding="utf-8")
    hero = css.split(".hero h1 {", 1)[1].split("}", 1)[0]
    assert "font-size: var(--hero)" in hero
    assert "--hero: clamp(26px, 2.9vw, 32px)" in css
    assert "font-weight: 600" in hero
    assert "line-height: 1.22" in hero
    assert "max-width: 980px" in hero


def test_attack_results_are_rendered_when_published(tmp_path: Path, settled_data: Path) -> None:
    from .conftest import write_json

    write_json(
        settled_data / "attacks" / "results.json",
        {
            "generated_at": "2026-12-06T00:52:03Z",
            "checks": [
                {
                    "name": "honest",
                    "status": "pass",
                    "simulated": True,
                    "summary": "3 bootstrap miners.",
                    "evidence": "data/attacks/honest.json",
                },
                {
                    "name": "sybil",
                    "status": "pending_core_fix",
                    "simulated": True,
                    "summary": "10 hotkeys share one coldkey.",
                    "evidence": "data/attacks/sybil.json",
                },
            ],
        },
    )
    out = tmp_path / "web"
    build_site.build(settled_data, out, now="2026-12-19T13:00:00Z")
    how = (out / "how-it-works.html").read_text(encoding="utf-8")
    assert 'pill pill-pass">Pass' in how
    assert 'pill pill-pendingcorefix">Pending core fix' in how
    assert "simulated" in how
    assert "data/attacks/honest.json" in how
    assert "Results read from" in how
    assert "2026-12-06T00:52:03Z" in how
    assert "not run" not in how


def test_attack_checks_stay_not_run_without_results(tmp_path: Path, settled_data: Path) -> None:
    out = tmp_path / "web"
    build_site.build(settled_data, out, now="2026-12-19T13:00:00Z")
    how = (out / "how-it-works.html").read_text(encoding="utf-8")
    assert how.count('pill pill-notrun">not run') == 7
    assert "results.json is absent" in how
    assert "Pass<" not in how


def test_long_question_ids_wrap_inside_table_cells(tmp_path: Path, settled_data: Path) -> None:
    """A 43-character question id must not widen the page at 390 px."""
    out = tmp_path / "web"
    build_site.build(settled_data, out, now="2026-12-19T13:00:00Z")
    css = (out / "assets" / "style.css").read_text(encoding="utf-8")
    # only the short hotkey may stay on one line
    assert "code.hotkey { white-space: nowrap; }" in css
    assert "td code { white-space: nowrap; }" not in css
    cell_rule = css.split("td code {", 1)[1].split("}", 1)[0]
    assert "overflow-wrap: anywhere" in cell_rule
    assert "word-break: break-word" in cell_rule

    track = (out / "track-record.html").read_text(encoding="utf-8")
    assert '<td data-label="Question"><code>' in track
    question = (out / "questions" / f"{CHAIN_QUESTION['id']}.html").read_text(encoding="utf-8")
    assert '<code class="hotkey"' in question


def test_dispute_window_copy_names_the_wave_override(tmp_path: Path, settled_data: Path) -> None:
    """No page may claim a fixed 24-hour window: the waves finalize in 2 hours."""
    out = tmp_path / "web"
    build_site.build(settled_data, out, now="2026-12-19T13:00:00Z")
    pages = {
        "how it works": (out / "how-it-works.html").read_text(encoding="utf-8"),
        "open question": (out / "questions" / f"{PRICE_QUESTION['id']}.html").read_text(
            encoding="utf-8"
        ),
        "settled question": (out / "questions" / f"{CHAIN_QUESTION['id']}.html").read_text(
            encoding="utf-8"
        ),
    }
    for name, text in pages.items():
        assert "24-hour dispute window" not in text, name
    for name in ("how it works", "open question"):
        text = re.sub(r"\s+", " ", pages[name])
        assert "24 hours by default" in text, name
        assert "2 hours for the tournament waves" in text, name
        assert "02:00Z" in text, name
    # the settled page shows the record card instead of the empty state, but the rule
    # it explains is the same one published on the mechanism page
    assert "Settlement record" in pages["settled question"]
