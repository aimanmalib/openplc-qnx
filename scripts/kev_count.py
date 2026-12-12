#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Count events in a QNX kernel trace (.kev from tracelogger) taken under load (ADR 0050).

The QSTI ships tracelogger but not traceprinter, so this reads the file on the host, Python standard
library only. It prints PASS/FAIL/INFO lines with COUNTS only: no timestamps, no durations, no rates
(QDL 4.6(i)). The event timestamps in the file are read past, never used.

File layout, as written by tracelogger on QNX 8.0 (checked on the QSTI, results/qnx/beban-trace.log):
a text header of TRACE_<KEY>::<value> attributes up to TRACE_HEADER_END::, then TRACE_SYSPAGE_LEN
bytes of system page, then 16-byte little-endian events: a header word and three data words.
Header word: bits 30-31 = single/begin/continue/end (one event split over several), bits 24-29 = CPU,
bits 10-14 = class, bits 0-9 = event. Thread events carry (pid, tid) in data words 1 and 2 and use
the thread state numbers (1 = RUNNING); pulse events carry the receiving process id in data word 2.

  kev_count.py FILE [--rest-pid PID] [--flood-pid PID] [--hog-pids PID,...]   exit 0 when every PASS check passed, 1 otherwise, 2 on a bad file
Educational prototype, not for controlling real machinery.
"""
from __future__ import annotations

import argparse
import re
import struct
import sys
from collections import Counter
from dataclasses import dataclass, field

# Classes and events seen in QNX 8.0 traces (bits 10-14 and 0-9 of the header word).
CLASS_THREAD = 4      # process and thread class
CLASS_COMM = 7        # messages and pulses
EV_PROCESS_NAME = 0xC0   # (parent pid, pid, path) — a split event
EV_THREAD_NAME = 0x140   # (pid, tid, name) — a split event
ST_RUNNING = 1           # thread state RUNNING: the thread was put on a CPU
COMM_SEND_PULSE = 1
COMM_RECEIVE_PULSE = 3
SINGLE, BEGIN, CONT, END = 0, 1, 2, 3

# Names in the trace: the PLC process, its scan task, the /dev/openplc dispatch thread, the watchdog.
# The REST server and the flood are Python processes like others, so they are given by pid.
PLC_PROCESS = "plc_main"
SCAN_THREAD = "TASK0"
DISPATCH_THREAD = "plc_dispatch"
WATCHDOG_PROCESS = "openplc-wd"


class KevError(Exception):
    pass


@dataclass
class Trace:
    header: dict
    events: list  # (struct, cpu, class, event, d0, d1, d2)
    processes: dict = field(default_factory=dict)  # pid -> path
    threads: dict = field(default_factory=dict)    # (pid, tid) -> name


def parse(data: bytes) -> Trace:
    end = data.find(b"TRACE_HEADER_END::")
    if not data.startswith(b"TRACE_HEADER_BEGIN::") or end < 0:
        raise KevError("not a tracelogger file (no TRACE_HEADER_BEGIN/END)")
    head = data[:end].decode("ascii", "replace")
    header = dict(re.findall(r"TRACE_([A-Z_]+)::(.*?)(?=TRACE_[A-Z_]+::|$)", head))
    if header.get("LITTLE_ENDIAN") != "TRUE" or not header.get("ENCODING", "").startswith("16 byte"):
        raise KevError("only little-endian 16-byte events are read (header says %r, %r)"
                       % (header.get("LITTLE_ENDIAN"), header.get("ENCODING")))
    start = end + len(b"TRACE_HEADER_END::") + int(header.get("SYSPAGE_LEN", "0") or 0)
    events, parts = [], {}
    trace = Trace(header, events)
    for off in range(start, len(data) - 15, 16):
        h, d0, d1, d2 = struct.unpack_from("<4I", data, off)
        ev = (h >> 30, (h >> 24) & 0x3F, (h >> 10) & 0x1F, h & 0x3FF, d0, d1, d2)
        events.append(ev)
        if ev[0] == SINGLE:
            continue
        key = h & 0x3FFFFFFF  # same CPU, class and event
        if ev[0] == BEGIN:
            parts[key] = [d1, d2]
        elif key in parts:
            parts[key] += [d1, d2]
            if ev[0] == END:
                _named(trace, ev[2], ev[3], parts.pop(key))
    return trace


def _named(trace: Trace, cls: int, event: int, words: list) -> None:
    if cls != CLASS_THREAD or event not in (EV_PROCESS_NAME, EV_THREAD_NAME) or len(words) < 3:
        return
    text = struct.pack("<%dI" % (len(words) - 2), *words[2:]).split(b"\0")[0].decode("utf-8", "replace")
    if event == EV_PROCESS_NAME:
        trace.processes[words[1]] = text
    else:
        trace.threads[(words[0], words[1])] = text


def counts(trace: Trace, flood_pid: int | None = None, rest_pid: int | None = None, hog_pids=()) -> dict:
    """Event counts per process and thread; the keys are what report() prints. With hog pids, the
    "loaded" counts start at the event where the last hog was first put on a CPU (event order, no times)."""
    plc = {p for p, n in trace.processes.items() if n.endswith(PLC_PROCESS)}
    wd = {p for p, n in trace.processes.items() if n.endswith(WATCHDOG_PROCESS)}
    on_cpu = {}  # cpu -> (pid, tid) last put on it
    run = Counter()
    c = Counter()
    hogs, seen, loaded = set(hog_pids), set(), not hog_pids
    for st, cpu, cls, event, _d0, d1, d2 in trace.events:
        if st != SINGLE:
            continue
        if cls == CLASS_THREAD and event == ST_RUNNING:
            on_cpu[cpu] = (d1, d2)
            run[(d1, d2)] += 1
            if not loaded and d1 in hogs:
                seen.add(d1)
                loaded = seen == hogs
            if loaded and hogs:
                c["scan_loaded"] += trace.threads.get((d1, d2)) == SCAN_THREAD and d1 in plc
                c["rest_loaded"] += rest_pid is not None and d1 == rest_pid
        elif cls == CLASS_COMM and d2 in wd:
            if event == COMM_RECEIVE_PULSE:
                c["wd_pulses_received"] += 1
            elif event == COMM_SEND_PULSE and on_cpu.get(cpu, (None,))[0] in plc:
                c["beats_from_plc"] += 1
    for (pid, tid), n in run.items():
        name = trace.threads.get((pid, tid), "")
        if pid in plc and name == SCAN_THREAD:
            c["scan_runs"] += n
        if pid in plc and name == DISPATCH_THREAD:
            c["dispatch_runs"] += n
        if pid in wd:
            c["wd_runs"] += n
        if rest_pid is not None and pid == rest_pid:
            c["rest_runs"] += n
        if flood_pid is not None and pid == flood_pid:
            c["flood_runs"] += n
    c["events"] = len(trace.events)
    c["cpus"] = len({e[1] for e in trace.events})
    c["plc_found"] = len(plc)
    c["wd_found"] = len(wd)
    c["hogs"] = len(hogs)
    c["hogs_seen"] = len(seen)
    return c


def report(c: dict, flood: bool, rest: bool) -> list:
    lines = ["INFO kernel trace: %d events on %d CPU(s), counts only" % (c["events"], c["cpus"])]

    def check(good, text):
        lines.append(("PASS " if good else "FAIL ") + text)

    check(c["plc_found"] == 1 and c["wd_found"] == 1,
          "the trace names one %s process and one %s process" % (PLC_PROCESS, WATCHDOG_PROCESS))
    check(c["scan_runs"] > 0, "%s scan task %s was put on a CPU %d times under load"
          % (PLC_PROCESS, SCAN_THREAD, c["scan_runs"]))
    check(c["dispatch_runs"] > 0, "%s thread %s was put on a CPU %d times under load"
          % (PLC_PROCESS, DISPATCH_THREAD, c["dispatch_runs"]))
    check(c["beats_from_plc"] > 0, "%s sent %d heartbeat pulses to %s under load"
          % (PLC_PROCESS, c["beats_from_plc"], WATCHDOG_PROCESS))
    check(c["wd_runs"] > 0 and c["wd_pulses_received"] > 0, "%s was put on a CPU %d times and received %d pulses"
          % (WATCHDOG_PROCESS, c["wd_runs"], c["wd_pulses_received"]))
    if rest:
        lines.append("INFO REST server threads put on a CPU %d times under load" % c["rest_runs"])
    if c["hogs"]:
        check(c["hogs_seen"] == c["hogs"], "%d of %d hog processes were put on a CPU in the trace"
              % (c["hogs_seen"], c["hogs"]))
        check(c["scan_loaded"] > 0, "after every hog was on a CPU, %s was put on a CPU %d more times"
              % (SCAN_THREAD, c["scan_loaded"]))
        if rest:
            lines.append("INFO after every hog was on a CPU, the REST server's threads were put on a CPU %d times"
                         % c["rest_loaded"])
    if flood:
        lines.append("INFO flood process threads put on a CPU %d times under load" % c["flood_runs"])
    return lines


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("kev")
    ap.add_argument("--rest-pid", type=int)
    ap.add_argument("--flood-pid", type=int)
    ap.add_argument("--hog-pids", default="", help="comma or space separated")
    a = ap.parse_args(argv)
    try:
        with open(a.kev, "rb") as f:
            trace = parse(f.read())
    except (OSError, KevError, ValueError) as e:
        print("FAIL kernel trace unreadable: %s" % e)
        return 2
    lines = report(counts(trace, a.flood_pid, a.rest_pid, [int(x) for x in a.hog_pids.replace(",", " ").split()]), a.flood_pid is not None, a.rest_pid is not None)
    print("\n".join(lines))
    return 1 if any(x.startswith("FAIL ") for x in lines) else 0


if __name__ == "__main__":
    sys.exit(main())
