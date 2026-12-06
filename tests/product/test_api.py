"""API contract: envelopes, fields, pagination and 404s (docs/interfaces.md §9)."""

from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from taotell.api import Dataset, handle, serve
from taotell.api.dataset import record_sort_time

from .conftest import CHAIN_QUESTION, HOTKEY_A, PRICE_QUESTION, load_build_site


def get(dataset: Dataset, path: str, query: str = "") -> tuple[int, dict]:
    return handle(dataset, "GET", path, query)


def test_health_envelope(settled_dataset: Dataset) -> None:
    status, payload = get(settled_dataset, "/health")
    assert status == 200
    assert payload["ok"] is True
    assert set(payload) == {"ok", "data", "updated_at", "next_cursor"}
    assert payload["data"]["status"] == "ok"
    assert payload["data"]["questions"] == 2
    assert payload["data"]["settled"] == 1
    assert payload["data"]["miners"] == 4
    assert payload["updated_at"] == "2026-12-24T12:20:00Z"
    assert payload["next_cursor"] is None


def test_questions_list_and_fields(settled_dataset: Dataset) -> None:
    status, payload = get(settled_dataset, "/questions")
    assert status == 200
    rows = payload["data"]["questions"]
    assert [row["id"] for row in rows] == [CHAIN_QUESTION["id"], PRICE_QUESTION["id"]]
    chain = rows[0]
    for field in ("title", "category", "closes_at", "consensus", "participants", "status"):
        assert field in chain, field
    assert chain["consensus"] == 0.72
    assert chain["participants"] == 3
    assert payload["data"]["total"] == 2


def test_questions_status_filter_and_pagination(settled_dataset: Dataset) -> None:
    status, payload = get(settled_dataset, "/questions", "status=open")
    assert status == 200
    assert [row["id"] for row in payload["data"]["questions"]] == [PRICE_QUESTION["id"]]

    status, payload = get(settled_dataset, "/questions", "limit=1")
    assert status == 200
    assert len(payload["data"]["questions"]) == 1
    assert payload["next_cursor"] == "1"

    status, payload = get(settled_dataset, "/questions", "limit=1&cursor=1")
    assert payload["next_cursor"] is None
    assert payload["data"]["questions"][0]["id"] == PRICE_QUESTION["id"]

    status, payload = get(settled_dataset, "/questions", "limit=0")
    assert status == 400
    assert payload["ok"] is False
    assert payload["error"]["code"] == "invalid_question"


def test_question_detail_fields(settled_dataset: Dataset) -> None:
    status, payload = get(settled_dataset, f"/questions/{CHAIN_QUESTION['id']}")
    assert status == 200
    data = payload["data"]
    assert data["question"]["id"] == CHAIN_QUESTION["id"]
    assert data["question"]["closes_at"] == "2026-12-19T12:00:00Z"
    assert data["consensus"]["median"] == 0.72
    assert data["consensus"]["n"] == 3
    assert data["settlement"]["outcome"] == 1
    assert data["settlement"]["observed"]["raw"] == "312"
    assert len(data["rules"]) == 4
    assert len(data["histogram"]) == 10
    assert len(data["scores"]) == 3


def test_consensus_endpoint(settled_dataset: Dataset) -> None:
    status, payload = get(settled_dataset, f"/questions/{CHAIN_QUESTION['id']}/consensus")
    assert status == 200
    consensus = payload["data"]
    assert consensus["question_id"] == CHAIN_QUESTION["id"]
    assert consensus["median"] == 0.72
    assert consensus["mean"] == 0.7233
    assert consensus["p25"] == 0.55
    assert consensus["p75"] == 0.9
    assert consensus["iqr"] == pytest.approx(0.35)
    # three staked miners is below the mechanism's five-stake threshold
    assert consensus["stake_mode"] == "unweighted"
    assert consensus["cap_tao"] is None
    assert consensus["total_stake_tao"] == 0.0


def test_records_endpoint_is_paginated(settled_dataset: Dataset) -> None:
    status, payload = get(settled_dataset, f"/questions/{CHAIN_QUESTION['id']}/records", "limit=2")
    assert status == 200
    assert len(payload["data"]["records"]) == 2
    assert payload["next_cursor"] == "2"
    assert payload["data"]["records"][0]["type"] == "commit"


def test_miner_endpoints(settled_dataset: Dataset) -> None:
    status, payload = get(settled_dataset, f"/miners/{HOTKEY_A}")
    assert status == 200
    assert payload["data"]["miner_hotkey"] == HOTKEY_A
    assert payload["data"]["summary"]["n_questions"] == 1

    status, payload = get(settled_dataset, f"/miners/{HOTKEY_A}/calibration")
    assert status == 200
    assert payload["data"]["calibration"]
    assert payload["data"]["summary"]["n_questions"] == 1


def test_unknown_resources_are_404(settled_dataset: Dataset) -> None:
    for path in (
        "/questions/nope",
        "/questions/nope/consensus",
        "/miners/5Nobody",
        "/nope",
        f"/questions/{CHAIN_QUESTION['id']}/nope",
    ):
        status, payload = get(settled_dataset, path)
        assert status == 404, path
        assert payload["ok"] is False
        assert payload["error"]["code"] == "not_found"
        assert payload["error"]["message"]


def test_empty_dataset_api_is_honest(empty_dataset: Dataset) -> None:
    status, payload = get(empty_dataset, "/questions")
    assert status == 200
    assert payload["data"] == {"questions": [], "total": 0}
    assert payload["updated_at"] is None

    status, payload = get(empty_dataset, "/health")
    assert payload["data"]["questions"] == 0
    assert payload["data"]["status"] == "ok"


def test_write_methods_are_refused(settled_dataset: Dataset) -> None:
    status, payload = handle(settled_dataset, "POST", "/questions")
    assert status == 405
    assert payload["ok"] is False


@pytest.fixture
def live_server(settled_data: Path):
    server = serve(settled_data, host="127.0.0.1", port=0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_http_responses_over_the_wire(live_server: str) -> None:
    with urllib.request.urlopen(f"{live_server}/health", timeout=5) as response:
        assert response.status == 200
        assert response.headers["Content-Type"].startswith("application/json")
        payload = json.loads(response.read())
    assert payload["ok"] is True

    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(f"{live_server}/questions/missing", timeout=5)
    assert caught.value.code == 404
    error = json.loads(caught.value.read())
    assert error["error"]["code"] == "not_found"


def test_bad_cursor_is_rejected(settled_dataset: Dataset) -> None:
    status, payload = get(settled_dataset, "/questions", "cursor=abc")
    assert status == 400
    assert payload["error"]["code"] == "invalid_question"


def test_records_include_resolution_and_scores_in_order(settled_dataset: Dataset) -> None:
    status, payload = get(settled_dataset, f"/questions/{CHAIN_QUESTION['id']}/records", "limit=100")
    assert status == 200
    records = payload["data"]["records"]
    types = [record["type"] for record in records]
    assert types.count("commit") == 4
    assert types.count("reveal") == 3
    assert types.count("resolution") == 1
    assert types.count("score") == 3
    # a settled question has its resolution and at least one score in the stream
    assert "resolution" in types
    assert types.count("score") >= 1
    # each record type sorts on the timestamp it carries
    stamps = [record_sort_time(record) for record in records]
    assert stamps == sorted(stamps)
    assert types.index("resolution") > max(index for index, kind in enumerate(types) if kind == "reveal")
    assert types.index("resolution") < min(index for index, kind in enumerate(types) if kind == "score")
    assert payload["next_cursor"] is None


@pytest.fixture
def live_site(settled_data: Path, tmp_path: Path):
    out = tmp_path / "web"
    load_build_site().build(settled_data, out, now="2026-12-06T00:00:00Z")
    server = serve(settled_data, host="127.0.0.1", port=0, web_dir=out)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    try:
        yield f"http://{host}:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def test_generated_question_pages_are_served_beside_the_api(live_site: str) -> None:
    # the documented one-port deployment: pages are files, /questions/<id> is JSON
    with urllib.request.urlopen(f"{live_site}/questions/{CHAIN_QUESTION['id']}.html", timeout=5) as response:
        assert response.status == 200
        assert response.headers["Content-Type"].startswith("text/html")
        page = response.read().decode("utf-8")
    assert "Settlement rules" in page
    assert "Settlement record" in page
    assert "<main" in page

    with urllib.request.urlopen(f"{live_site}/questions/{CHAIN_QUESTION['id']}", timeout=5) as response:
        assert response.headers["Content-Type"].startswith("application/json")
        payload = json.loads(response.read())
    assert payload["ok"] is True
    assert payload["data"]["question"]["id"] == CHAIN_QUESTION["id"]

    with urllib.request.urlopen(f"{live_site}/", timeout=5) as response:
        assert response.headers["Content-Type"].startswith("text/html")
        assert CHAIN_QUESTION["title"] in response.read().decode("utf-8")


def test_missing_page_still_returns_json_404(live_site: str) -> None:
    with pytest.raises(urllib.error.HTTPError) as caught:
        urllib.request.urlopen(f"{live_site}/questions/no-such-question.html", timeout=5)
    assert caught.value.code == 404
    assert json.loads(caught.value.read())["error"]["code"] == "not_found"


def test_head_is_supported_for_pages_and_api(live_site: str) -> None:
    for path in ("/", f"/questions/{CHAIN_QUESTION['id']}.html", "/health"):
        request = urllib.request.Request(f"{live_site}{path}", method="HEAD")
        with urllib.request.urlopen(request, timeout=5) as response:
            assert response.status == 200, path
            assert int(response.headers["Content-Length"]) > 0, path
            assert response.read() == b"", path
