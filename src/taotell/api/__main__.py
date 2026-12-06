"""``python -m taotell.api --data data --port 8080`` serves the read-only API."""

from __future__ import annotations

import argparse
import sys

from .server import serve


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="taotell.api", description="Read-only TaoTell API and static site")
    parser.add_argument("--data", default="data", help="record store root (default: data)")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--web", default=None, help="optional static site directory to serve on /")
    args = parser.parse_args(argv)

    server = serve(args.data, host=args.host, port=args.port, web_dir=args.web)
    host, port = server.server_address[:2]
    print(f"taotell api listening on http://{host}:{port} (data={args.data}, web={args.web or '-'})", flush=True)
    print("GET /questions /questions/:id /questions/:id/consensus /questions/:id/records "
          "/miners/:hotkey /miners/:hotkey/calibration /health", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
