# SPDX-License-Identifier: GPL-3.0-only
"""Modbus TCP and REST flood from an ordinary user on the QNX target (scripts/qnx-load-trace.sh, ADR 0050).

Run as the login user, not root, at a priority above the CPU hog so it keeps sending while the hog
runs. Each worker thread loops: one Modbus "read holding registers" request on its own connection,
then one HTTPS GET to the REST server. It ends by itself after --seconds and writes one JSON object
of COUNTS (requests sent and answered, uid, priority, pid) to --out. No times are written (QDL 4.6(i)).
Python standard library only. Educational prototype, not for controlling real machinery.
"""
import argparse
import json
import os
import socket
import ssl
import struct
import threading
import time
import urllib.error
import urllib.request


def modbus_read(sock, tid):
    """One read-holding-registers request (function 3, address 0, one register); True when answered."""
    sock.sendall(struct.pack(">HHHBBHH", tid & 0xFFFF, 0, 6, 1, 3, 0, 1))
    head = sock.recv(7)
    if len(head) < 7:
        raise OSError("closed")
    length = struct.unpack(">H", head[4:6])[0]
    left = length - 1
    while left > 0:
        chunk = sock.recv(left)
        if not chunk:
            raise OSError("closed")
        left -= len(chunk)
    return True


def worker(a, end, totals, lock):
    ctx = ssl._create_unverified_context()
    mine = dict.fromkeys(("modbus_sent", "modbus_answered", "rest_sent", "rest_answered"), 0)
    sock, tid = None, 0
    while time.monotonic() < end:
        tid += 1
        mine["modbus_sent"] += 1
        try:
            if sock is None:
                sock = socket.create_connection(("127.0.0.1", a.modbus_port), timeout=a.wait)
            if modbus_read(sock, tid):
                mine["modbus_answered"] += 1
        except OSError:
            if sock is not None:
                sock.close()
            sock = None
        mine["rest_sent"] += 1
        try:
            urllib.request.urlopen("https://127.0.0.1:%d/" % a.https_port, timeout=a.wait, context=ctx).read()
            mine["rest_answered"] += 1
        except urllib.error.HTTPError:
            mine["rest_answered"] += 1  # any HTTP status is an answer
        except Exception:
            pass
    if sock is not None:
        sock.close()
    with lock:
        for k, v in mine.items():
            totals[k] += v


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seconds", type=float, required=True)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--modbus-port", type=int, default=502)
    ap.add_argument("--https-port", type=int, default=8443)
    ap.add_argument("--wait", type=float, default=2.0, help="socket timeout per request")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    totals = dict.fromkeys(("modbus_sent", "modbus_answered", "rest_sent", "rest_answered"), 0)
    lock = threading.Lock()
    end = time.monotonic() + a.seconds
    threads = [threading.Thread(target=worker, args=(a, end, totals, lock)) for _ in range(a.workers)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    totals.update(pid=os.getpid(), uid=os.getuid(), priority=os.sched_getparam(0).sched_priority,
                  workers=a.workers)
    with open(a.out, "w") as f:
        json.dump(totals, f)


if __name__ == "__main__":
    main()
