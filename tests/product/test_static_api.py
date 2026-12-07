"""Static API: same envelopes as the live router, frozen to files under web/api/."""

from __future__ import annotations

import json
from pathlib import Path

from taotell.api import Dataset, handle
from taotell.api.static_api import static_api_files

from .conftest import (
    CHAIN_QUESTION,
    HOTKEY_A,
    PRICE_QUESTION,
    REPO_ROOT,
    load_build_site,
)

NOW = "2026-12-19T13:00:00Z"

ENDPOINT_FILES = [
    ("/health", "health.json"),
    ("/questions", "questions.json"),
    (f"/questions/{CHAIN_QUESTION['id']}", f"questions/{CHAIN_QUESTION['id']}.json"),
    (
        f"/questions/{CHAIN_QUESTION['id']}/consensus",
        f"questions/{CHAIN_QUESTION['id']}/consensus.json",
    ),
    (
        f"/questions/{CHAIN_QUESTION['id']}/records",
        f"questions/{CHAIN_QUESTION['id']}/records.json",
    ),
    (f"/miners/{HOTKEY_A}", f"miners/{HOTKEY_A}.json"),
    (f"/miners/{HOTKEY_A}/calibration", f"miners/{HOTKEY_A}/calibration.json"),
]


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_static_files_match_the_live_router(settled_data: Path, tmp_path: Path) -> None:
    out = tmp_path / "web"
    load_build_site().build(settled_data, out, now=NOW, static_api=True)
    dataset = Dataset.load(settled_data, now=NOW)

    for path, relative in ENDPOINT_FILES:
        static = read_json(out / "api" / relative)
        live = handle(dataset, "GET", path)[1]
        assert static["data"] == live["data"], relative
        assert static["ok"] is True, relative
        assert static["updated_at"] == live["updated_at"], relative
        assert sorted(static) == ["data", "next_cursor", "ok", "updated_at"], relative


def test_static_api_covers_every_question_and_miner(settled_data: Path, tmp_path: Path) -> None:
    out = tmp_path / "web"
    load_build_site().build(settled_data, out, now=NOW, static_api=True)
    files = static_api_files(Dataset.load(settled_data, now=NOW))
    assert len(files) == 16  # health + questions + 2 questions * 3 + 4 miners * 2
    on_disk = sorted(
        path.relative_to(out / "api").as_posix() for path in (out / "api").rglob("*.json")
    )
    assert on_disk == sorted(files)

    expectations = {
        "health.json",
        "questions.json",
        f"questions/{PRICE_QUESTION['id']}.json",
        f"questions/{PRICE_QUESTION['id']}/consensus.json",
        f"questions/{PRICE_QUESTION['id']}/records.json",
    }
    assert expectations <= set(on_disk)


def test_collections_are_complete(settled_data: Path, tmp_path: Path) -> None:
    out = tmp_path / "web"
    load_build_site().build(settled_data, out, now=NOW, static_api=True)
    questions = read_json(out / "api" / "questions.json")
    assert questions["data"]["total"] == 2
    assert [row["id"] for row in questions["data"]["questions"]] == [
        CHAIN_QUESTION["id"],
        PRICE_QUESTION["id"],
    ]
    assert questions["next_cursor"] is None

    records = read_json(out / "api" / "questions" / CHAIN_QUESTION["id"] / "records.json")
    kinds = [record["type"] for record in records["data"]["records"]]
    assert kinds.count("commit") == 4
    assert kinds.count("reveal") == 3
    assert kinds.count("resolution") == 1
    assert kinds.count("score") == 3
    assert records["next_cursor"] is None


def test_empty_store_writes_an_honest_static_api(empty_data: Path, tmp_path: Path) -> None:
    out = tmp_path / "web"
    summary = load_build_site().build(empty_data, out, now="2026-12-06T00:00:00Z", static_api=True)
    assert summary["static_api_files"] == 2
    assert sorted(
        path.relative_to(out / "api").as_posix() for path in (out / "api").rglob("*.json")
    ) == ["health.json", "questions.json"]

    health = read_json(out / "api" / "health.json")
    assert health["data"]["questions"] == 0
    assert health["data"]["settled"] == 0
    assert health["updated_at"] is None

    questions = read_json(out / "api" / "questions.json")
    assert questions["data"] == {"questions": [], "total": 0}
    assert questions["next_cursor"] is None
    assert not (out / "api" / "questions").exists()
    assert not (out / "api" / "miners").exists()


def test_static_api_readme_explains_the_query_limit(settled_data: Path, tmp_path: Path) -> None:
    out = tmp_path / "web"
    load_build_site().build(settled_data, out, now=NOW, static_api=True)
    readme = (out / "api" / "README.md").read_text(encoding="utf-8")
    assert "?status=" in readme
    assert "next_cursor" in readme
    assert "taotell serve" in readme


def test_stale_snapshots_are_removed(settled_data: Path, tmp_path: Path) -> None:
    out = tmp_path / "web"
    build_site = load_build_site()
    build_site.build(settled_data, out, now=NOW, static_api=True)
    stale = out / "api" / "questions" / f"{PRICE_QUESTION['id']}.json"
    assert stale.is_file()

    # the price question disappears from the store; the next build must drop its files
    for path in (settled_data / "questions").glob(f"{PRICE_QUESTION['id']}*.json"):
        path.unlink()
    for path in (settled_data / "records" / PRICE_QUESTION["id"]).glob("*.json"):
        path.unlink()

    build_site.build(settled_data, out, now=NOW, static_api=True)
    assert not stale.exists()
    assert not (out / "api" / "questions" / PRICE_QUESTION["id"]).exists()
    assert (out / "api" / "questions" / f"{CHAIN_QUESTION['id']}.json").is_file()
    kept = sorted(path.relative_to(out / "api").as_posix() for path in (out / "api").rglob("*.json"))
    assert kept == sorted(static_api_files(Dataset.load(settled_data, now=NOW)))


def test_flag_is_required_to_write_the_api(settled_data: Path, tmp_path: Path) -> None:
    out = tmp_path / "web"
    summary = load_build_site().build(settled_data, out, now=NOW)
    assert summary["static_api_files"] == 0
    assert not (out / "api").exists()


def test_static_api_is_not_a_second_projection() -> None:
    source = (REPO_ROOT / "src" / "taotell" / "api" / "static_api.py").read_text(encoding="utf-8")
    # every response comes from the live router; this module only picks file names
    assert "server.route(" in source
    assert "def route(" not in source
    assert "json.dumps" not in source  # serialisation belongs to build_site.py


def test_vercel_config_points_at_the_next_export() -> None:
    config = json.loads((REPO_ROOT / "vercel.json").read_text(encoding="utf-8"))
    assert config["outputDirectory"] == "out"
    assert config["cleanUrls"] is True
    assert set(config) <= {"$schema", "outputDirectory", "cleanUrls", "trailingSlash", "redirects"}

    redirects = {row["source"]: row["destination"] for row in config["redirects"]}
    assert redirects["/questions/:id.html"] == "/questions/:id"
    assert redirects["/track-record.html"] == "/track-record"
    assert redirects["/how-it-works.html"] == "/how-it-works"
    assert redirects["/index.html"] == "/"
    assert all(row["permanent"] is True for row in config["redirects"])


def test_deploy_doc_matches_the_next_export() -> None:
    doc = (REPO_ROOT / "deploy" / "vercel.md").read_text(encoding="utf-8")
    assert "site/out" in doc
    assert "api/health.json" in doc
    assert "vercel --prod" in doc
    assert "cleanUrls" in doc
    assert "no CDN" in doc


def test_mechanism_page_mentions_the_frozen_api_only_when_shipped(
    settled_data: Path, tmp_path: Path
) -> None:
    build_site = load_build_site()
    with_api = tmp_path / "with"
    build_site.build(settled_data, with_api, now=NOW, static_api=True)
    assert "frozen files under" in (with_api / "how-it-works.html").read_text(encoding="utf-8")

    without_api = tmp_path / "without"
    build_site.build(settled_data, without_api, now=NOW)
    assert "frozen files under" not in (without_api / "how-it-works.html").read_text(encoding="utf-8")
