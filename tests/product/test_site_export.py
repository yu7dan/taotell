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
    relative = route.strip("/")
    return SITE / "app" / relative / "page.tsx" if relative else SITE / "app" / "page.tsx"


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
    mine = (SITE / "app" / "mine" / "page.tsx").read_text(encoding="utf-8")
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
    """Reader-facing dates are human; the exact ISO value lives in <time datetime>."""
    for relative in ("index.html", "board/index.html"):
        html = (SITE / "out" / relative).read_text(encoding="utf-8")
        times = re.findall(r"<time ([^>]*)>([^<]*)</time>", html, re.IGNORECASE)
        assert times, relative
        for attrs, text in times:
            assert re.search(r'datetime="', attrs, re.IGNORECASE), (relative, attrs)
            assert "T00:00" not in text, (relative, text)
        # the pre-open callout names the opening in words, not as a bare ISO string
        assert re.search(r"\d{1,2} [A-Z][a-z]{2} \d{4}, \d{2}:\d{2} UTC", html), relative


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
    for page in pages:
        html = page.read_text(encoding="utf-8")
        assert html.count("<h1") == 1, page
        assert 'class="lede"' in html or 'class="empty__title"' in html or page.name == "404.html", page
