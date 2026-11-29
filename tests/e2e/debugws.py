# SPDX-License-Identifier: GPL-3.0-only
"""Client for the runtime's debug WebSocket (Socket.IO namespace /api/debug), stdlib only.

Upstream documents the protocol in docs/DEBUG_PROTOCOL.md and webserver/DEBUG_WEBSOCKET.md; the
frame layouts used here are read from core/src/plc_app/debug_handler.c at the pinned tag:

  0x42 SET       42 <array u8> <elem u16> <force u8> <length u16> <value, target byte order>
                 -> 42 7E (applied by the runtime about one scan later; force 0 releases a force)
  0x45 GET_MD5   -> 45 7E <32 ASCII hex> <0xDEAD in target byte order>
  0x44 GET_LIST  44 <count u16> (<array u8> <elem u16>)*
                 -> 44 7E <last index u16> <scan counter u32> <size u16> <values, target byte order>
"""
import base64
import json
import os
import socket
import struct
import urllib.parse

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from rtclient import insecure_context  # noqa: E402

NAMESPACE = "/api/debug"


class DebugError(Exception):
    pass


# --------------------------------------------------------------------------- WebSocket (RFC 6455)


def encode_frame(text, mask=None):
    """One masked text frame (clients must mask)."""
    data = text.encode()
    mask = mask if mask is not None else os.urandom(4)
    n = len(data)
    if n < 126:
        head = struct.pack(">BB", 0x81, 0x80 | n)
    elif n < 1 << 16:
        head = struct.pack(">BBH", 0x81, 0x80 | 126, n)
    else:
        head = struct.pack(">BBQ", 0x81, 0x80 | 127, n)
    return head + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data))


def decode_frame(read):
    """(opcode, payload bytes) from a frame; `read(n)` returns exactly n bytes."""
    b0, b1 = read(2)
    n = b1 & 0x7F
    if n == 126:
        n = struct.unpack(">H", read(2))[0]
    elif n == 127:
        n = struct.unpack(">Q", read(8))[0]
    mask = read(4) if b1 & 0x80 else None
    data = read(n) if n else b""
    if mask:
        data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
    return b0 & 0x0F, data


# --------------------------------------------------------------------------- debug frames


def hexbytes(text):
    return bytes.fromhex("".join(str(text).split()))


def md5_command():
    return "45 DE AD 00 00"


def parse_md5(data):
    if len(data) < 34 or data[0] != 0x45 or data[1] != 0x7E:
        raise DebugError(f"bad GET_MD5 reply {data[:4].hex()}")
    md5 = data[2:34].decode("ascii")
    order = "little" if data[34:36] == b"\xad\xde" else "big"
    return md5, order


def set_command(array, elem, force, value=b""):
    body = struct.pack(">BBHBH", 0x42, array, elem, 1 if force else 0, len(value)) + value
    return " ".join(f"{b:02X}" for b in body)


def check_set(data):
    if len(data) < 2 or data[0] != 0x42 or data[1] != 0x7E:
        raise DebugError(f"SET refused: {data[:2].hex()}")


def get_list_command(refs):
    """refs: [(array, elem)]."""
    body = struct.pack(">BH", 0x44, len(refs)) + b"".join(struct.pack(">BH", a, e) for a, e in refs)
    return " ".join(f"{b:02X}" for b in body)


def parse_get_list(data, sizes, order="little"):
    """(scan_counter, [raw ints]) for values of the given byte sizes."""
    if len(data) < 10 or data[0] != 0x44:
        raise DebugError(f"bad GET_LIST reply {data[:4].hex()}")
    if data[1] != 0x7E:
        raise DebugError(f"GET_LIST error 0x{data[1]:02X}")
    scan = struct.unpack(">I", data[4:8])[0]
    size = struct.unpack(">H", data[8:10])[0]
    body, values, pos = data[10:10 + size], [], 0
    for n in sizes:
        values.append(int.from_bytes(body[pos:pos + n], order, signed=True))
        pos += n
    if pos != size:
        raise DebugError(f"GET_LIST returned {size} bytes, expected {pos}")
    return scan, values


# --------------------------------------------------------------------------- Socket.IO session


class DebugSession:
    def __init__(self, url, token, timeout=10):
        parts = urllib.parse.urlsplit(url)
        self.host, self.port = parts.hostname, parts.port or 443
        raw = socket.create_connection((self.host, self.port), timeout=timeout)
        self.sock = insecure_context().wrap_socket(raw, server_hostname=self.host)
        self._buf = b""
        self._handshake()
        self._expect_text(lambda t: t.startswith("0"), "engine.io open")
        self._send(f"40{NAMESPACE},{json.dumps({'token': token})}")
        # Flask-SocketIO emits the "connected" event from its connect handler, which can reach the
        # wire before the namespace CONNECT ack; accept either order.
        acked = connected = False
        while not (acked and connected):
            text = self._next_text()
            if text.startswith(f"40{NAMESPACE}"):
                acked = True
            elif text.startswith(f"42{NAMESPACE},") and json.loads(text.split(",", 1)[1])[0] == "connected":
                connected = True
            elif text.startswith(f"44{NAMESPACE}"):
                raise DebugError(f"namespace refused: {text[:120]}")

    def _handshake(self):
        key = base64.b64encode(os.urandom(16)).decode()
        req = (f"GET /socket.io/?EIO=4&transport=websocket HTTP/1.1\r\nHost: {self.host}:{self.port}\r\n"
               f"Upgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
               "Sec-WebSocket-Version: 13\r\n\r\n")
        self.sock.sendall(req.encode())
        while b"\r\n\r\n" not in self._buf:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise DebugError("closed during WebSocket handshake")
            self._buf += chunk
        head, self._buf = self._buf.split(b"\r\n\r\n", 1)
        status = head.split(b"\r\n", 1)[0].decode(errors="replace")
        if " 101 " not in status + " ":
            raise DebugError(f"WebSocket upgrade refused: {status}")

    def _read(self, n):
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise DebugError("WebSocket closed")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def _send(self, text):
        self.sock.sendall(encode_frame(text))

    def _next_text(self):
        while True:
            opcode, data = decode_frame(self._read)
            if opcode == 0x8:
                raise DebugError("server closed the WebSocket")
            if opcode != 0x1:
                continue
            text = data.decode()
            if text == "2":  # engine.io ping
                self._send("3")
                continue
            return text

    def _expect_text(self, test, what):
        text = self._next_text()
        if not test(text):
            raise DebugError(f"expected {what}, got {text[:120]!r}")
        return text

    def _next_event(self):
        prefix = f"42{NAMESPACE},"
        while True:
            text = self._next_text()
            if text.startswith(prefix):
                return json.loads(text[len(prefix):])
            if text.startswith(f"44{NAMESPACE}"):
                raise DebugError(f"namespace refused: {text[:120]}")

    def command(self, hex_command):
        """Send one debug command; return the reply bytes."""
        self._send(f"42{NAMESPACE},{json.dumps(['debug_command', {'command': hex_command}])}")
        while True:
            name, *args = self._next_event()
            if name == "debug_response":
                reply = args[0] if args else {}
                if not reply.get("success"):
                    raise DebugError(f"debug command refused: {reply.get('error')}")
                return hexbytes(reply.get("data", ""))

    def close(self):
        try:
            self._send(f"41{NAMESPACE},")
        finally:
            self.sock.close()
