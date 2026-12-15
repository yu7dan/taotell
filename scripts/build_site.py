#!/usr/bin/env python3
"""Build-time data for the site: JSON export (primary) or the old HTML (legacy).

    python scripts/build_site.py --data data --out build --format json
    python scripts/build_site.py --data data --out web            # legacy HTML

``--format json`` is the primary publish path: it writes ``build/questions.json``,
``build/questions/<id>.json``, ``build/scores.json`` and ``build/status.json``,
which ``site/`` (Next.js) renders at build time. ``--format html`` still writes
the old plain-HTML pages so an existing deploy cannot break; it is no longer the
primary artifact and gets no new features.

Reads the same JSON the API serves (``src/taotell/api``). Nothing is fetched at
page load: no CDN, no client-side data call, no fake numbers. With an empty
``data/`` the site says so.
"""

from __future__ import annotations

import argparse
import json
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
from taotell.api import export as export_module
from taotell.api.paths import resolve_default_data_dir
from taotell.api.static_api import API_DIRECTORY, API_README, static_api_files

# The published G1 store is the worked settlement example on /how-it-works. It is
# evidence, not production data: reads only, and the page labels its source.
SAMPLE_DATA = REPO_ROOT / "docs" / "evidence" / "g1" / "data"


def _write_static_api(dataset: Dataset, out_dir: Path) -> int:
    """Write the frozen JSON API and drop snapshots that no longer exist."""
    files = static_api_files(dataset)
    api_dir = out_dir / API_DIRECTORY
    api_dir.mkdir(parents=True, exist_ok=True)
    for relative, payload in files.items():
        target = api_dir / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    written = set(files)
    for path in sorted(api_dir.rglob("*.json")):
        relative = path.relative_to(api_dir).as_posix()
        if relative not in written:
            path.unlink()
    # leave no empty directories behind after deleting stale question/miner files
    for directory in sorted(api_dir.rglob("*"), reverse=True):
        if directory.is_dir() and not any(directory.iterdir()):
            directory.rmdir()
    (api_dir / "README.md").write_text(API_README, encoding="utf-8")
    return len(files)


def build(
    data_dir: Path,
    out_dir: Path,
    *,
    now: str | None = None,
    label: str | None = None,
    static_api: bool = False,
) -> dict[str, object]:
    dataset = Dataset.load(data_dir, now=now)
    pages = site_pages(dataset, now=now, label=label, static_api=static_api)
    out_dir.mkdir(parents=True, exist_ok=True)

    assets_source = Path(__file__).resolve().parents[1] / "src" / "taotell" / "api" / "assets"
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    for asset in sorted(assets_source.iterdir()):
        if asset.is_file():
            shutil.copyfile(asset, assets_dir / asset.name)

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

    api_files = _write_static_api(dataset, out_dir) if static_api else 0

    return {
        "pages": sorted(pages),
        "label": label,
        "static_api_files": api_files,
        "questions": len(dataset.questions),
        "settled": len(dataset.settled()),
        "records": sum(len(rows) for rows in dataset.records.values()),
        "skipped_files": len(dataset.problems),
        "removed_pages": removed,
        "generated_at": views.generated_at(now),
    }


def export_json(
    data_dir: Path,
    out_dir: Path,
    *,
    now: str | None = None,
    label: str | None = None,
    sample_data: Path | None = SAMPLE_DATA,
) -> dict[str, object]:
    """Write ``build/*.json`` for the Next.js site and return a summary."""
    return export_module.write_export(
        data_dir, out_dir, now=now, label=label, sample_data=sample_data
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the site data or the legacy static site")
    parser.add_argument(
        "--data",
        default=resolve_default_data_dir(REPO_ROOT / "data"),
        help=(
            "record store root (default: $TAOTELL_DATA_DIR, the migrated live-root "
            "pointer, or repo data/)"
        ),
    )
    parser.add_argument(
        "--out",
        default=None,
        help="output directory (default: build/ for --format json, web/ for --format html)",
    )
    parser.add_argument(
        "--format",
        choices=("html", "json"),
        default="html",
        help="json exports build/*.json for site/ (primary); html is the legacy static site",
    )
    parser.add_argument("--now", default=None, help="UTC timestamp to stamp the build with (RFC3339)")
    parser.add_argument(
        "--label",
        default=None,
        help="visible banner on every page, for builds from synthetic fixtures",
    )
    parser.add_argument(
        "--static-api",
        action="store_true",
        help="also write the JSON API snapshot under <out>/api/",
    )
    args = parser.parse_args(argv)

    if args.format == "json":
        out_dir = Path(args.out) if args.out else REPO_ROOT / "build"
        summary = export_json(Path(args.data), out_dir, now=args.now, label=args.label)
        print(f"exported {summary['out']}")
        for relative in summary["files"]:
            print(f"  {relative}")
        print(
            f"questions={summary['questions']} settled={summary['settled']} "
            f"records={summary['records']} skipped_files={summary['skipped_files']} "
            f"removed_files={summary['removed_files']} sample_settlement={summary['sample_settlement']} "
            f"generated_at={summary['generated_at']} label={summary['label'] or '-'}"
        )
        for warning in summary["warnings"]:
            print(f"warning: {warning}", file=sys.stderr)
        return 0

    out_dir = Path(args.out) if args.out else REPO_ROOT / "web"
    summary = build(
        Path(args.data), out_dir, now=args.now, label=args.label, static_api=args.static_api
    )
    print(f"built {args.out}")
    for page in summary["pages"]:
        print(f"  {page}")
    print(
        f"questions={summary['questions']} settled={summary['settled']} "
        f"records={summary['records']} skipped_files={summary['skipped_files']} "
        f"removed_pages={summary['removed_pages']} generated_at={summary['generated_at']} "
        f"label={summary['label'] or '-'} static_api_files={summary['static_api_files']}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
