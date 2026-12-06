"""Read-only JSON API over the same dataset the site is built from.

Routes and envelopes follow ``docs/interfaces.md`` §9. Standard library only:
:class:`http.server.ThreadingHTTPServer` and a small router. There are no write
endpoints in v1, by design.
"""

from __future__ import annotations

import json
import mimetypes
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from . import views
from .dataset import Dataset

MAX_LIMIT = 100
DEFAULT_LIMIT = 50

ERROR_STATUS = {
    "invalid_question": HTTPStatus.BAD_REQUEST,
    "question_closed": HTTPStatus.CONFLICT,
    "already_committed": HTTPStatus.CONFLICT,
    "not_revealed": HTTPStatus.CONFLICT,
    "not_found": HTTPStatus.NOT_FOUND,
    "rate_limited": HTTPStatus.TOO_MANY_REQUESTS,
    "internal": HTTPStatus.INTERNAL_SERVER_ERROR,
}


class ApiError(Exception):
    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details or {}

    @property
    def status(self) -> int:
        return int(ERROR_STATUS.get(self.code, HTTPStatus.INTERNAL_SERVER_ERROR))


def ok_envelope(data: Any, updated_at: str | None, next_cursor: str | None = None) -> dict[str, Any]:
    return {"ok": True, "data": data, "updated_at": updated_at, "next_cursor": next_cursor}


def error_envelope(error: ApiError) -> dict[str, Any]:
    return {"ok": False, "error": {"code": error.code, "message": error.message, "details": error.details}}


def _limit(query: dict[str, list[str]]) -> int:
    raw = (query.get("limit") or [str(DEFAULT_LIMIT)])[0]
    try:
        value = int(raw)
    except ValueError as exc:
        raise ApiError("invalid_question", "limit must be an integer", {"limit": raw}) from exc
    if value < 1 or value > MAX_LIMIT:
        raise ApiError("invalid_question", f"limit must be between 1 and {MAX_LIMIT}", {"limit": raw})
    return value


def _cursor(query: dict[str, list[str]]) -> int:
    raw = (query.get("cursor") or [""])[0]
    if raw == "":
        return 0
    try:
        value = int(raw)
    except ValueError as exc:
        raise ApiError("invalid_question", "cursor is not valid for this collection", {"cursor": raw}) from exc
    if value < 0:
        raise ApiError("invalid_question", "cursor is not valid for this collection", {"cursor": raw})
    return value


def _paginate(rows: list[Any], query: dict[str, list[str]]) -> tuple[list[Any], str | None]:
    limit = _limit(query)
    start = _cursor(query)
    window = rows[start : start + limit]
    next_cursor = str(start + limit) if start + limit < len(rows) else None
    return window, next_cursor


def _segments(path: str) -> list[str]:
    return [unquote(part) for part in path.strip("/").split("/") if part != ""]


def route(dataset: Dataset, path: str, query: dict[str, list[str]]) -> tuple[dict[str, Any], str | None]:
    """Return ``(envelope, next_cursor)`` for a GET path, or raise :class:`ApiError`."""
    updated_at = dataset.updated_at()
    parts = _segments(path)

    if parts == ["health"]:
        return ok_envelope(views.health(dataset), updated_at), None

    if parts and parts[0] == "questions":
        if len(parts) == 1:
            status = (query.get("status") or [""])[0]
            rows = views.board(dataset)["rows"]
            if status:
                rows = [row for row in rows if row["status"] == status]
            window, next_cursor = _paginate(rows, query)
            return (
                ok_envelope({"questions": window, "total": len(rows)}, updated_at, next_cursor),
                next_cursor,
            )
        question_id = parts[1]
        if question_id not in dataset.questions:
            raise ApiError("not_found", "question not found", {"question_id": question_id})
        if len(parts) == 2:
            return ok_envelope(views.question_view(dataset, question_id), updated_at), None
        if len(parts) == 3 and parts[2] == "consensus":
            view = views.question_view(dataset, question_id)
            return ok_envelope(view["consensus"], updated_at), None
        if len(parts) == 3 and parts[2] == "records":
            records = sorted(
                dataset.records.get(question_id, []),
                key=lambda record: (record.get("created_at") or record.get("computed_at") or "", record.get("id", "")),
            )
            window, next_cursor = _paginate(records, query)
            return (
                ok_envelope({"question_id": question_id, "records": window}, updated_at, next_cursor),
                next_cursor,
            )
        raise ApiError("not_found", "unknown question resource", {"path": path})

    if parts and parts[0] == "miners":
        if len(parts) < 2:
            raise ApiError("not_found", "miner not found", {"path": path})
        hotkey = parts[1]
        view = views.miner_view(dataset, hotkey)
        if view is None:
            raise ApiError("not_found", "miner not found", {"miner_hotkey": hotkey})
        if len(parts) == 2:
            return ok_envelope(view, updated_at), None
        if len(parts) == 3 and parts[2] == "calibration":
            return (
                ok_envelope(
                    {
                        "miner_hotkey": hotkey,
                        "calibration": view["calibration"],
                        "summary": view["summary"],
                    },
                    updated_at,
                ),
                None,
            )
        raise ApiError("not_found", "unknown miner resource", {"path": path})

    raise ApiError("not_found", "no such endpoint", {"path": path})


def handle(
    dataset: Dataset, method: str, path: str, raw_query: str = ""
) -> tuple[int, dict[str, Any]]:
    """Pure request handler: ``(http_status, json_payload)``. No sockets involved."""
    query = parse_qs(raw_query, keep_blank_values=True)
    if method != "GET":
        error = ApiError("invalid_question", "only GET is supported; v1 has no write endpoints")
        return int(HTTPStatus.METHOD_NOT_ALLOWED), error_envelope(error)
    try:
        envelope, _ = route(dataset, path, query)
        return int(HTTPStatus.OK), envelope
    except ApiError as error:
        return error.status, error_envelope(error)
    except Exception as error:  # noqa: BLE001 - a bad record must not kill the process
        internal = ApiError("internal", f"internal error: {type(error).__name__}")
        return int(HTTPStatus.INTERNAL_SERVER_ERROR), error_envelope(internal)


def make_handler(data_dir: str | Path, web_dir: str | Path | None = None):
    root = Path(data_dir)
    web = Path(web_dir) if web_dir is not None else None

    class Handler(BaseHTTPRequestHandler):
        server_version = "TaoTellAPI/1"
        protocol_version = "HTTP/1.1"

        def do_GET(self) -> None:  # noqa: N802 - http.server naming
            parsed = urlparse(self.path)
            path = parsed.path
            first = (_segments(path) or [""])[0]
            if first in ("questions", "miners", "health"):
                dataset = Dataset.load(root)
                status, payload = handle(dataset, "GET", path, parsed.query)
                self._send_json(status, payload)
                return
            if web is not None and self._send_static(web, path):
                return
            dataset = Dataset.load(root)
            status, payload = handle(dataset, "GET", path, parsed.query)
            self._send_json(status, payload)

        def do_POST(self) -> None:  # noqa: N802 - http.server naming
            self._method_not_allowed()

        def do_PUT(self) -> None:  # noqa: N802
            self._method_not_allowed()

        def do_DELETE(self) -> None:  # noqa: N802
            self._method_not_allowed()

        def _method_not_allowed(self) -> None:
            error = ApiError("invalid_question", "only GET is supported; v1 has no write endpoints")
            self._send_json(int(HTTPStatus.METHOD_NOT_ALLOWED), error_envelope(error))

        def _send_json(self, status: int, payload: dict[str, Any]) -> None:
            body = (json.dumps(payload, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _send_static(self, directory: Path, path: str) -> bool:
            relative = path.lstrip("/") or "index.html"
            candidate = (directory / relative).resolve()
            try:
                candidate.relative_to(directory.resolve())
            except ValueError:
                return False
            if candidate.is_dir():
                candidate = candidate / "index.html"
            if not candidate.is_file():
                return False
            content_type = mimetypes.guess_type(candidate.name)[0] or "application/octet-stream"
            body = candidate.read_bytes()
            self.send_response(int(HTTPStatus.OK))
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return True

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

    return Handler


def serve(
    data_dir: str | Path = "data",
    *,
    host: str = "127.0.0.1",
    port: int = 8080,
    web_dir: str | Path | None = None,
) -> ThreadingHTTPServer:
    handler = make_handler(data_dir, web_dir)
    return ThreadingHTTPServer((host, port), handler)
