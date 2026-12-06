"""Minimal Substrate JSON-RPC client over WebSocket (stdlib only).

Only what the settlement path needs: one request/response at a time over a
single WebSocket connection. No subscriptions, no signing, no metadata.
The framing code is deliberately small but implements masking, fragmentation,
ping/pong and close, because those are the parts a real node exercises.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import socket
import ssl
import struct
from typing import Any
from urllib.parse import urlsplit

_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"


class RpcError(RuntimeError):
    def __init__(self, method: str, error: Any):
        self.method = method
        self.error = error
        super().__init__(f"{method} failed: {error}")


class WebSocketClosed(RuntimeError):
    pass


def _mask_bytes(data: bytes, key: bytes) -> bytes:
    return bytes(b ^ key[i % 4] for i, b in enumerate(data))


def encode_frame(payload: bytes, opcode: int = 0x1, mask_key: bytes | None = None) -> bytes:
    """Client-to-server frame: always masked, always single-frame."""
    if mask_key is None:
        mask_key = os.urandom(4)
    if len(mask_key) != 4:
        raise ValueError("mask key must be 4 bytes")
    header = bytearray([0x80 | opcode])
    length = len(payload)
    if length < 126:
        header.append(0x80 | length)
    elif length < (1 << 16):
        header.append(0x80 | 126)
        header += struct.pack(">H", length)
    else:
        header.append(0x80 | 127)
        header += struct.pack(">Q", length)
    return bytes(header) + mask_key + _mask_bytes(payload, mask_key)


class _FrameReader:
    def __init__(self, sock: socket.socket):
        self.sock = sock
        self.buf = b""

    def _need(self, n: int) -> bytes:
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise WebSocketClosed("connection closed by peer")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def read_frame(self) -> tuple[bool, int, bytes]:
        b0, b1 = self._need(2)
        fin = bool(b0 & 0x80)
        opcode = b0 & 0x0F
        masked = bool(b1 & 0x80)
        length = b1 & 0x7F
        if length == 126:
            length = struct.unpack(">H", self._need(2))[0]
        elif length == 127:
            length = struct.unpack(">Q", self._need(8))[0]
        key = self._need(4) if masked else b""
        payload = self._need(length)
        if masked:
            payload = _mask_bytes(payload, key)
        return fin, opcode, payload


class SubstrateRpc:
    """A single-connection JSON-RPC client for a Substrate node."""

    def __init__(self, url: str, timeout: float = 30.0):
        self.url = url
        self.timeout = timeout
        self._sock: socket.socket | None = None
        self._reader: _FrameReader | None = None
        self._next_id = 0
        self._connect()

    # -- websocket plumbing -------------------------------------------------
    def _connect(self) -> None:
        parts = urlsplit(self.url)
        if parts.scheme not in ("ws", "wss"):
            raise ValueError(f"unsupported scheme: {self.url}")
        host = parts.hostname or ""
        port = parts.port or (443 if parts.scheme == "wss" else 80)
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query

        raw = socket.create_connection((host, port), timeout=self.timeout)
        if parts.scheme == "wss":
            ctx = ssl.create_default_context()
            raw = ctx.wrap_socket(raw, server_hostname=host)
        raw.settimeout(self.timeout)

        key = base64.b64encode(os.urandom(16)).decode()
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n"
            "\r\n"
        )
        raw.sendall(request.encode())

        response = b""
        while b"\r\n\r\n" not in response:
            chunk = raw.recv(4096)
            if not chunk:
                raw.close()
                raise WebSocketClosed("handshake closed")
            response += chunk
            if len(response) > 65536:
                raw.close()
                raise WebSocketClosed("handshake response too large")
        head = response.split(b"\r\n\r\n", 1)[0].decode("latin-1")
        if " 101 " not in head.split("\r\n")[0]:
            raw.close()
            raise WebSocketClosed(f"handshake rejected: {head.splitlines()[0]}")
        expected = base64.b64encode(hashlib.sha1((key + _WS_GUID).encode()).digest()).decode()
        if expected.lower() not in head.lower():
            raw.close()
            raise WebSocketClosed("bad Sec-WebSocket-Accept")
        leftover = response.split(b"\r\n\r\n", 1)[1]
        self._sock = raw
        self._reader = _FrameReader(raw)
        self._reader.buf = leftover

    def _send(self, opcode: int, payload: bytes) -> None:
        if self._sock is None:
            raise WebSocketClosed("not connected")
        self._sock.sendall(encode_frame(payload, opcode=opcode))

    def _recv_message(self) -> bytes:
        assert self._reader is not None
        parts: list[bytes] = []
        while True:
            fin, opcode, payload = self._reader.read_frame()
            if opcode == 0x8:
                raise WebSocketClosed("peer sent close frame")
            if opcode == 0x9:
                self._send(0xA, payload)
                continue
            if opcode == 0xA:
                continue
            parts.append(payload)
            if fin:
                return b"".join(parts)

    def close(self) -> None:
        if self._sock is not None:
            try:
                self._send(0x8, b"")
            except Exception:
                pass
            try:
                self._sock.close()
            except Exception:
                pass
            self._sock = None
            self._reader = None

    def __enter__(self) -> "SubstrateRpc":
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    # -- JSON-RPC -----------------------------------------------------------
    def request(self, method: str, params: list[Any] | None = None) -> Any:
        self._next_id += 1
        request_id = self._next_id
        body = json.dumps({"jsonrpc": "2.0", "id": request_id, "method": method, "params": params or []})
        self._send(0x1, body.encode())
        while True:
            message = json.loads(self._recv_message().decode())
            if message.get("id") != request_id:
                continue  # ignore unsolicited traffic
            if "error" in message:
                raise RpcError(method, message["error"])
            return message.get("result")

    # -- convenience --------------------------------------------------------
    def header(self, block_hash: str | None = None) -> dict[str, Any]:
        return self.request("chain_getHeader", [block_hash] if block_hash else [])

    def block_hash(self, number: int) -> str | None:
        return self.request("chain_getBlockHash", [number])

    def finalized_head(self) -> str:
        return self.request("chain_getFinalizedHead")

    def storage(self, key: bytes, block_hash: str | None = None) -> bytes | None:
        value = self.request("state_getStorage", ["0x" + key.hex(), *([block_hash] if block_hash else [])])
        if value is None:
            return None
        return bytes.fromhex(value[2:] if value.startswith("0x") else value)
