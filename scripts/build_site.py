#!/usr/bin/env python3
"""Build the static read-only site from the record store.

    python scripts/build_site.py --data data --out web

Reads the same JSON the API serves (``src/taotell/api``), writes plain HTML with
one local stylesheet. Nothing is fetched at page load: no CDN, no client-side
data call, no fake numbers. With an empty ``data/`` the site says so.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from taotell.api import (
    Dataset,
    site_pages,
    views,
)


def build(
    data_dir: Path, out_dir: Path, *, now: str | None = None, label: str | None = None
) -> dict[str, object]:
    dataset = Dataset.load(data_dir, now=now)
    pages = site_pages(dataset, now=now, label=label)
    out_dir.mkdir(parents=True, exist_ok=True)

    stylesheet = Path(__file__).resolve().parents[1] / "src" / "taotell" / "api" / "assets" / "style.css"
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(stylesheet, assets_dir / "style.css")

    for relative, html in pages.items():
        target = out_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")

    # Drop question pages that no longer have a question, never touch other files.
    questions_dir = out_dir / "questions"
    removed = 0
    if questions_dir.is_dir():
        wanted = {Path(relative).name for relative in pages if relative.startswith("questions/")}
        for path in sorted(questions_dir.glob("*.html")):
            if path.name not in wanted:
                path.unlink()
                removed += 1

    return {
        "pages": sorted(pages),
        "label": label,
        "questions": len(dataset.questions),
        "settled": len(dataset.settled()),
        "records": sum(len(rows) for rows in dataset.records.values()),
        "skipped_files": len(dataset.problems),
        "removed_pages": removed,
        "generated_at": views.generated_at(now),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the static TaoTell site")
    parser.add_argument("--data", default=str(REPO_ROOT / "data"), help="record store root")
    parser.add_argument("--out", default=str(REPO_ROOT / "web"), help="output directory")
    parser.add_argument("--now", default=None, help="UTC timestamp to stamp the build with (RFC3339)")
    parser.add_argument(
        "--label",
        default=None,
        help="visible banner on every page, for builds from synthetic fixtures",
    )
    args = parser.parse_args(argv)

    summary = build(Path(args.data), Path(args.out), now=args.now, label=args.label)
    print(f"built {args.out}")
    for page in summary["pages"]:
        print(f"  {page}")
    print(
        f"questions={summary['questions']} settled={summary['settled']} "
        f"records={summary['records']} skipped_files={summary['skipped_files']} "
        f"removed_pages={summary['removed_pages']} generated_at={summary['generated_at']} "
        f"label={summary['label'] or '-'}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
