"""The Next.js site is a faithful render of the exported JSON.

These tests do not re-implement the renderer. They check the two things a
reviewer cares about:

* every page the nav or a CTA links to exists as a source route (no dead links,
  design/site-v2.md P0-5);
* when a build is present, the built HTML agrees with ``build/*.json`` and the
  first screen states the boundaries (testnet, no funds, one ``<h1>``).

The heavy comparison lives in ``site/scripts/check-build.mjs`` so it also runs as
``npm test`` outside pytest.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from .conftest import REPO_ROOT

SITE = REPO_ROOT / "site"
NODE = shutil.which("node")


def route_source(route: str) -> Path:
    """The page source for a route, wherever its route group puts it.

    Routes live under ``app/(site)/`` and ``app/(docs)/`` since the shell merge,
    so a fixed ``app/<route>/page.tsx`` lookup would fail while a page exists.
    Search the app tree for the route's own segment instead; the index is the
    one page whose path has no route segment.
    """
    relative = route.strip("/")
    if relative:
        matches = sorted((SITE / "app").rglob(f"{relative}/page.tsx"))
    else:
        # The index is the shallowest page: app/page.tsx or app/(group)/page.tsx.
        matches = sorted(
            (SITE / "app").rglob("page.tsx"),
            key=lambda path: (len(path.relative_to(SITE / "app").parts), str(path)),
        )
    assert matches, f"no page source for route {route!r}"
    return matches[0]


def built_page(route: str) -> Path:
    """The exported HTML for a route, with or without Next's trailing slash."""
    relative = route.strip("/")
    if relative:
        candidates = [
            SITE / "out" / relative / "index.html",
            SITE / "out" / f"{relative}.html",
        ]
    else:
        candidates = [SITE / "out" / "index.html"]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise AssertionError(f"no built page for route {route!r}: {candidates}")


def test_every_declared_route_has_a_page() -> None:
    routes_ts = (SITE / "lib" / "routes.ts").read_text(encoding="utf-8")
    milestone = re.search(r"export const MILESTONE = (\d+);", routes_ts)
    assert milestone is not None, "site/lib/routes.ts must declare MILESTONE"
    assert milestone.group(1) == "2"
    hrefs = set(re.findall(r'href: "([^"]+)"', routes_ts))
    required = {
        "/board",
        "/track-record",
        "/how-it-works",
        "/mine",
        "/docs",
        "/evidence",
        "/security",
        "/faq",
        "/glossary",
        "/legal",
        "/about",
    }
    assert required <= hrefs
    for href in sorted(hrefs):
        assert route_source(href).is_file(), f"{href} is linked but has no page source"


def test_docs_set_is_ten_distinct_routes() -> None:
    """The docs set is defined once in routes.ts and has exactly ten routes."""
    routes_ts = (SITE / "lib" / "routes.ts").read_text(encoding="utf-8")
    block = re.search(
        r"export const DOCS_ROUTES[^=]*= \[(.*?)\n\];", routes_ts, re.DOTALL
    )
    assert block is not None, "site/lib/routes.ts must declare DOCS_ROUTES"
    docs = re.findall(r'href: "([^"]+)"', block.group(1))
    assert len(docs) == 10, docs
    assert len(set(docs)) == 10, docs
    assert set(docs) <= set(re.findall(r'href: "([^"]+)"', routes_ts))
    for href in docs:
        assert route_source(href).is_file(), f"docs route {href} has no page source"


def test_package_build_exports_data_first() -> None:
    package = json.loads((SITE / "package.json").read_text(encoding="utf-8"))
    assert package["scripts"]["build"].startswith("npm run export:data")
    assert "next build" in package["scripts"]["build"]
    assert package["scripts"]["test"].startswith("node scripts/check-build.mjs")
    assert "next" in package["dependencies"]


def test_forecast_transport_copy_has_no_extrinsic_claim() -> None:
    """P0-1: Commit/Reveal are signed records; nothing may promise an extrinsic."""
    sources = list((SITE / "app").rglob("*.tsx")) + list((SITE / "components").rglob("*.tsx"))
    offenders = [
        path.relative_to(SITE).as_posix()
        for path in sources
        if re.search(r"signed extrinsic|submit the extrinsic|submit .* to the RPC", path.read_text(encoding="utf-8"))
    ]
    assert offenders == [], offenders
    mine = route_source("/mine").read_text(encoding="utf-8")
    assert "taotell miner submit --file" in mine
    assert "hotkey" in mine.lower()


@pytest.mark.skipif(NODE is None, reason="node is not installed")
@pytest.mark.skipif(not (SITE / "out" / "index.html").is_file(), reason="site has not been built")
def test_built_site_matches_the_export() -> None:
    result = subprocess.run(
        [NODE, "scripts/check-build.mjs"],
        cwd=SITE,
        check=False,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "all static checks passed" in result.stdout


@pytest.mark.skipif(not (SITE / "out" / "index.html").is_file(), reason="site has not been built")
def test_first_screen_states_the_boundaries() -> None:
    home = (SITE / "out" / "index.html").read_text(encoding="utf-8")
    text = re.sub(r"<[^>]+>", " ", home).lower()
    assert "testnet" in text
    assert "no funds" in text
    assert "netuid 674" in text
    assert home.count("<h1") == 1
    # the pre-open state is preserved instead of replaced by a generic hero
    assert "pre-open" in text


@pytest.mark.skipif(not (SITE / "out" / "index.html").is_file(), reason="site has not been built")
def test_human_times_with_machine_value() -> None:
    """Reader-facing dates are human; the exact ISO value lives in <time datetime>.

    The home page is a scroll film, not a timestamped board, so it carries no
    `<time>` elements. The track record renders `<time>` rows only once a
    question settles; in the current store it is an honest empty state. The
    guard therefore runs on the pages that do render timestamps: the board and
    a question page, plus the track record when the store has settled rows. An
    empty track record supplies no dates, so it must state the empty state.
    """
    board = built_page("/board")
    question_ids = re.findall(
        r'href="/questions/([^"/]+)"', board.read_text(encoding="utf-8")
    )
    assert question_ids, "the board must link at least one question"
    pages = ["/board", "/track-record", f"/questions/{question_ids[0]}"]
    saw_dates = False
    for route in pages:
        page = built_page(route)
        relative = page.relative_to(SITE / "out").as_posix()
        html = page.read_text(encoding="utf-8")
        times = re.findall(r"<time ([^>]*)>([^<]*)</time>", html, re.IGNORECASE)
        if not times:
            # An empty track record has no dates to format; it must say why.
            assert route == "/track-record", relative
            assert "empty__title" in html, relative
            continue
        saw_dates = True
        for attrs, text in times:
            assert re.search(r'datetime="', attrs, re.IGNORECASE), (relative, attrs)
            assert "T00:00" not in text, (relative, text)
        # the pre-open callout names the opening in words, not as a bare ISO string
        assert re.search(r"\d{1,2} [A-Z][a-z]{2} \d{4}, \d{2}:\d{2} UTC", html), relative
    assert saw_dates, "no built page carried a <time> element"


@pytest.mark.skipif(not (SITE / "out" / "index.html").is_file(), reason="site has not been built")
def test_no_internal_milestone_jargon_on_pages() -> None:
    """M1/M3 are planning labels; a reader must never see them on a page."""
    for path in sorted((SITE / "out").rglob("*.html")):
        html = path.read_text(encoding="utf-8")
        text = re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", " ", html, flags=re.DOTALL))
        assert not re.search(r"\bM[0-9]\b", text), path


@pytest.mark.skipif(not (SITE / "out" / "index.html").is_file(), reason="site has not been built")
def test_every_page_has_one_h1_and_a_sentence() -> None:
    pages = sorted((SITE / "out").rglob("*.html"))
    assert len(pages) >= 28
    # The home page is the ledger scroll film; its one-sentence lede is the
    # CSS-module class Next emits as `<hash>_heroSub`, not the plain `lede`.
    ledger_lede = re.compile(r'class="[A-Za-z0-9_-]+_heroSub"')
    for page in pages:
        html = page.read_text(encoding="utf-8")
        assert html.count("<h1") == 1, page
        if page.parent == SITE / "out" and page.name == "index.html":
            assert ledger_lede.search(html), page
            continue
        assert 'class="lede"' in html or 'class="empty__title"' in html or page.name == "404.html", page
