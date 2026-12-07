"""Site polish: wave grouping, pre-open callouts, chrome, logo and responsive chrome."""

from __future__ import annotations

import re
import struct
from pathlib import Path

from taotell.api import Dataset, render, views

from .conftest import REPO_ROOT, load_build_site

NOW = "2026-12-06T00:00:00Z"
CATEGORIES = ("subnet-growth", "concentration", "validators", "emission", "price")


def question(question_id: str, category: str, opens: str, resolves: str) -> dict:
    return {
        "id": question_id,
        "schema": 2,
        "title": f"Question {question_id}",
        "category": category,
        "opens_at": opens,
        "closes_at": opens,
        "reveal_ends_at": opens,
        "resolves_at": resolves,
        "resolution_source": {
            "kind": "chain",
            "chain_id": "mainnet",
            "pallet": "SubtensorModule",
            "item": "SubnetworkN",
            "netuid": 58,
        },
        "resolution_anchor": {
            "kind": "block_time",
            "chain_id": "mainnet",
            "at": resolves,
            "selection": "first_block_at_or_after",
        },
        "resolution_rule": {"kind": "threshold", "unit": "uids", "op": ">=", "threshold": 600},
        "void_conditions": [{"kind": "netuid_missing", "netuid": 58, "at": "anchor"}],
        "status": "draft",
    }


def wave_store(root: Path, *, now: str = NOW) -> Dataset:
    """Two waves of ten questions, all five categories represented."""
    from .conftest import write_json

    for index in range(10):
        payload = question(
            f"w1-q{index}-20261224",
            CATEGORIES[index % len(CATEGORIES)],
            "2026-12-17T00:00:00Z",
            "2026-12-24T00:00:00Z",
        )
        write_json(root / "questions" / f"{payload['id']}.json", payload)
    for index in range(10):
        payload = question(
            f"w2-q{index}-20261231",
            CATEGORIES[index % len(CATEGORIES)],
            "2026-12-24T00:00:00Z",
            "2026-12-31T00:00:00Z",
        )
        write_json(root / "questions" / f"{payload['id']}.json", payload)
    return Dataset.load(root, now=now)


def test_board_groups_rows_by_wave_and_drops_the_per_row_open_time(tmp_path: Path) -> None:
    dataset = wave_store(tmp_path / "data")
    board = views.board(dataset)
    html = render.render_board(board, generated=NOW)

    assert html.count('class="wave-group"') == 2
    assert "10 questions · opens 2026-12-17T00:00Z · settles 2026-12-24" in html
    assert "10 questions · opens 2026-12-24T00:00Z · settles 2026-12-31" in html
    # the opening time appears in the wave header and once in the callout, never
    # on the twenty rows (the rows only carry "Closes ...")
    assert html.count("opens 2026-12-17T00:00Z") == 2
    assert html.count("opens 2026-12-24T00:00Z") == 1
    assert ">Opens " not in html
    # every row still carries category, close time, consensus and status
    assert html.count('class="qrow"') == 20
    assert html.count("Closes 2026-12-17T00:00Z") == 10
    assert html.count('class="status status-scheduled"') == 20
    assert "pre-open" not in html
    assert html.count('class="prob prob-empty"') == 20


def test_preopen_callout_names_the_next_wave(tmp_path: Path) -> None:
    dataset = wave_store(tmp_path / "data")
    event = views.board(dataset)["next_event"]
    assert event["kind"] == "upcoming"
    assert event["text"] == "Next: wave 1 opens 2026-12-17T00:00Z · 10 questions"

    html = render.render_board(views.board(dataset), generated=NOW)
    assert 'class="callout"' in html
    assert "Pre-open" in html
    assert "Next: wave 1 opens 2026-12-17T00:00Z · 10 questions" in html


def test_next_event_follows_the_clock(tmp_path: Path) -> None:
    root = tmp_path / "data"
    wave_store(root)
    during_wave_one = Dataset.load(root, now="2026-12-18T00:00:00Z")
    assert views.board(during_wave_one)["next_event"]["kind"] == "open"
    assert views.board(during_wave_one)["next_event"]["text"].startswith("Open now: wave 1")

    before_wave_two = Dataset.load(root, now="2026-12-25T00:00:00Z")
    assert views.board(before_wave_two)["next_event"]["kind"] == "open"
    assert "wave 2" in views.board(before_wave_two)["next_event"]["text"]

    after = Dataset.load(root, now="2027-01-05T00:00:00Z")
    assert views.board(after)["next_event"]["kind"] == "settled"


def test_flow_strip_links_into_how_it_works(tmp_path: Path) -> None:
    dataset = wave_store(tmp_path / "data")
    html = render.render_board(views.board(dataset), generated=NOW)
    assert 'class="flow"' in html
    assert html.count('class="flow-step"') == 3
    assert html.count('href="how-it-works.html#mechanism"') == 3
    assert "Commit" in html and "Reveal" in html and "Settle &amp; score" in html

    how = render.render_how(
        views.mechanism_view(dataset, now=NOW), generated=NOW
    )
    assert 'id="mechanism"' in how


def test_category_chips_use_one_tinted_class_each(tmp_path: Path) -> None:
    dataset = wave_store(tmp_path / "data")
    html = render.render_board(views.board(dataset), generated=NOW)
    for slug in ("growth", "emission", "concentration", "validators", "price"):
        assert f'class="chip cat-{slug}"' in html, slug
    assert 'class="chip cat-other"' not in html


def test_preopen_question_page_replaces_the_empty_number(tmp_path: Path) -> None:
    dataset = wave_store(tmp_path / "data")
    question_id = dataset.question_ids()[0]
    view = views.question_view(dataset, question_id)
    html = render.render_question(view, generated=NOW)

    assert 'class="card preopen"' in html
    assert "Pre-open" in html
    assert "no forecasts revealed" in html
    assert "taotell miner commit --question" in html
    assert "The first settlement is <strong>2026-12-24</strong>" in html
    assert 'href="../how-it-works.html#mechanism"' in html
    assert 'class="bigprob">—' not in html


def test_footer_links_and_read_only_note(tmp_path: Path) -> None:
    dataset = wave_store(tmp_path / "data")
    html = render.render_board(views.board(dataset), generated=NOW)
    assert 'class="foot-links"' in html
    assert 'href="https://github.com/yu7dan/taotell"' in html
    assert 'href="https://github.com/yu7dan/taotell/tree/main/docs/evidence"' in html
    assert 'href="https://taotell-site.vercel.app"' in html
    assert "Read-only testnet" in html


def test_empty_board_is_an_intentional_preopen_card(tmp_path: Path) -> None:
    from .conftest import write_json  # noqa: F401 - keep imports obvious

    dataset = Dataset.load(tmp_path / "none", now=NOW)
    html = render.render_board(views.board(dataset), generated=NOW)
    assert "No questions yet" in html
    assert 'class="preopen-card"' in html or "preopen-card" in html
    assert "commit a probability hash with the CLI" in html
    assert "How it works" in html
    assert 'href="how-it-works.html#mechanism"' in html


def png_size(path: Path) -> tuple[int, int]:
    raw = path.read_bytes()
    assert raw[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", raw[16:24])
    return width, height


def test_logo_is_built_and_wired_into_the_header(tmp_path: Path) -> None:
    wave_store(tmp_path / "data")
    out = tmp_path / "web"
    load_build_site().build(tmp_path / "data", out, now=NOW)

    svg = out / "assets" / "logo.svg"
    png = out / "assets" / "logo.png"
    assert svg.is_file() and png.is_file()
    assert 'viewBox="0 0 64 64"' in svg.read_text(encoding="utf-8")
    assert png_size(png) == (512, 512)

    index = (out / "index.html").read_text(encoding="utf-8")
    assert 'class="brand-mark"' in index
    assert 'src="assets/logo.svg"' in index
    assert '<link rel="icon" type="image/svg+xml" href="assets/logo.svg">' in index
    assert '<link rel="icon" sizes="512x512" href="assets/logo.png">' in index


def test_logo_source_lives_in_the_package_assets() -> None:
    assets = REPO_ROOT / "src" / "taotell" / "api" / "assets"
    assert (assets / "logo.svg").is_file()
    assert (assets / "logo.png").is_file()
    assert not re.search(r"<text|gradient", (assets / "logo.svg").read_text(encoding="utf-8"))


def test_hero_has_a_plain_title_and_a_subhead(tmp_path: Path) -> None:
    dataset = wave_store(tmp_path / "data")
    html = render.render_board(views.board(dataset), generated=NOW)
    assert '<h1>The open forecast record for Bittensor.</h1>' in html
    assert 'class="hero-sub"' in html
    assert (
        "Miners submit one probability per question. The subnet settles against pinned chain data "
        "or a named exchange candle. The board is read-only." in html
    )

    how = render.render_how(views.mechanism_view(dataset, now=NOW), generated=NOW)
    assert '<h1>The open forecast record for Bittensor.</h1>' in how
    assert 'class="hero-sub"' in how
    # the precise mechanism sentence stays in the body, not the headline
    assert "At the anchor the operator publishes" in how


def test_board_shows_the_evidence_strip() -> None:
    # the shipped labels come from the committed data/ (attacks results included)
    dataset = Dataset.load(REPO_ROOT / "data", now=NOW)
    html = render.render_board(views.board(dataset), generated=NOW)
    assert 'class="evidence-strip"' in html
    assert html.count('class="ev-label"') == 5
    assert "Testnet NetUID 674" in html
    assert "G1 on-chain" in html
    assert "G2 six questions · 18 scores" in html
    assert "Attacks 6 pass · collusion not implemented" in html
    assert "Read-only · no wallet, no funds, no order book" in html
    # evidence links point at the published files, not a dead local path
    assert html.count("https://github.com/yu7dan/taotell/blob/main/docs/evidence/g1.md") == 2
    assert "https://github.com/yu7dan/taotell/blob/main/docs/evidence/g2.md" in html
    assert "https://github.com/yu7dan/taotell/blob/main/docs/evidence/attacks.md" in html


def test_scoreboard_empty_state_is_factual(tmp_path: Path) -> None:
    dataset = wave_store(tmp_path / "data")
    view = views.track_record(dataset)
    assert view["hero_title"] == "The public scoreboard for TaoTell forecasts."
    assert view["first_settlement"] == "24 Dec"
    html = render.render_track(view, generated=NOW)
    assert "<h1>The public scoreboard for TaoTell forecasts.</h1>" in html
    assert "No settled questions yet — wave 1 settles 24 Dec." in html
    assert "Calibration, Brier and hit rate will appear here from signed records." in html
    assert "reason to read the board" not in html


def test_390_chrome_rules_are_in_the_stylesheet() -> None:
    css = (REPO_ROOT / "src" / "taotell" / "api" / "assets" / "style.css").read_text(
        encoding="utf-8"
    )
    mobile = css.split("@media (max-width: 720px)")[1]
    assert "grid-template-columns: minmax(0, 1fr) auto" in mobile  # brand + badge row
    assert "nav.tabs { grid-column: 1 / -1; grid-row: 2" in mobile  # tabs on their own row
    assert "grid-template-columns: repeat(3, minmax(0, 1fr))" in mobile  # stats 3 x 2


def test_evidence_strip_is_honest_without_published_attacks(tmp_path: Path) -> None:
    dataset = wave_store(tmp_path / "data")
    html = render.render_board(views.board(dataset), generated=NOW)
    # no data/attacks/results.json in this store: the strip must not claim passes
    assert "Attacks 0 pass · checks not run" in html
    assert "not implemented" not in html.split("Attacks", 1)[1].split("<", 1)[0]
