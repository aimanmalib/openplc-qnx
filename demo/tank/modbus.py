#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Minimal Modbus TCP client and plant stub (stdlib only).

Client: function codes 1 (coils), 2 (discrete inputs), 4 (input registers), 5 (write coil) and
6 (write register), unit id 1.

Server (`PlantImage` + `make_server`): the tank plant as the PLC's remote device expects it (ADR 0004).
It serves input register 0 (level) and discrete inputs 0..3 (3 = stop input) to the PLC, and lets a
client set them with function code 6 (register) and 5 (discrete input, by address). `plant.py` runs
it with the simulation behind it; `python3 modbus.py serve --port 5020` runs it bare, as the T3 stub.
"""
import argparse
import socket
import socketserver
import struct
import threading


class ModbusError(Exception):
    pass


def frame(tid, unit, pdu):
    return struct.pack(">HHHB", tid, 0, len(pdu) + 1, unit) + pdu


def read_frame(sock):
    """(tid, unit, pdu) from one Modbus TCP frame, or None when the peer closed."""
    head = _read_exact(sock, 7)
    if head is None:
        return None
    tid, _proto, length, unit = struct.unpack(">HHHB", head)
    pdu = _read_exact(sock, length - 1)
    if pdu is None:
        return None
    return tid, unit, pdu


def _read_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def unpack_bits(data, count):
    return [bool(data[i // 8] >> (i % 8) & 1) for i in range(count)]


class Client:
    def __init__(self, host, port, unit=1, timeout=5):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.unit = unit
        self.tid = 0

    def close(self):
        self.sock.close()

    def request(self, pdu):
        self.tid = (self.tid + 1) & 0xFFFF
        self.sock.sendall(frame(self.tid, self.unit, pdu))
        got = read_frame(self.sock)
        if got is None:
            raise ModbusError("connection closed")
        _tid, _unit, reply = got
        if reply[0] & 0x80:
            raise ModbusError(f"exception code {reply[1]} for function {pdu[0]}")
        return reply

    def read_bits(self, fc, address, count):
        reply = self.request(struct.pack(">BHH", fc, address, count))
        return unpack_bits(reply[2:], count)

    def read_coils(self, address, count):
        return self.read_bits(1, address, count)

    def read_discrete_inputs(self, address, count):
        return self.read_bits(2, address, count)

    def read_input_registers(self, address, count):
        reply = self.request(struct.pack(">BHH", 4, address, count))
        return list(struct.unpack(f">{count}H", reply[2:2 + 2 * count]))

    def write_coil(self, address, value):
        self.request(struct.pack(">BHH", 5, address, 0xFF00 if value else 0))

    def write_register(self, address, value):
        self.request(struct.pack(">BHH", 6, address, value & 0xFFFF))


# --------------------------------------------------------------------------- stub


class PlantImage:
    def __init__(self, registers=8, bits=8):
        self.lock = threading.Lock()
        self.registers = [0] * registers
        self.bits = [False] * bits

    def handle(self, pdu):
        fc = pdu[0]
        with self.lock:
            if fc in (2, 4) and len(pdu) == 5:
                address, count = struct.unpack(">HH", pdu[1:5])
                table = self.bits if fc == 2 else self.registers
                if count < 1 or address + count > len(table):
                    return bytes([fc | 0x80, 2])
                if fc == 4:
                    values = table[address:address + count]
                    return struct.pack(f">BB{count}H", fc, 2 * count, *values)
                packed = bytearray((count + 7) // 8)
                for i, bit in enumerate(table[address:address + count]):
                    packed[i // 8] |= int(bit) << (i % 8)
                return bytes([fc, len(packed)]) + bytes(packed)
            if fc in (5, 6) and len(pdu) == 5:
                address, value = struct.unpack(">HH", pdu[1:5])
                table = self.bits if fc == 5 else self.registers
                if address >= len(table):
                    return bytes([fc | 0x80, 2])
                table[address] = (value == 0xFF00) if fc == 5 else value
                return pdu
        return bytes([fc | 0x80, 1])


def make_server(host, port, image=None):
    image = image or PlantImage()

    class Handler(socketserver.BaseRequestHandler):
        def handle(self):
            while True:
                got = read_frame(self.request)
                if got is None:
                    return
                tid, unit, pdu = got
                self.request.sendall(frame(tid, unit, image.handle(pdu)))

    socketserver.ThreadingTCPServer.allow_reuse_address = True
    server = socketserver.ThreadingTCPServer((host, port), Handler)
    server.daemon_threads = True
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(description="tank plant stub: a Modbus TCP server for tests")
    parser.add_argument("mode", choices=["serve"])
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=5020)
    args = parser.parse_args(argv)
    with make_server(args.host, args.port) as server:
        print(f"plant stub on {args.host}:{args.port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
