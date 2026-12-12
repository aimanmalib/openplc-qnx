# SPDX-License-Identifier: GPL-3.0-only
"""scripts/kev_count.py reads a tracelogger file and prints counts only (ADR 0050, QDL 4.6(i)).

The fixture is built here, in the layout the QSTI's tracelogger writes: text header, system page,
16-byte events. No QNX file is committed.
"""
import importlib.util
import io
import re
import struct
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("kev_count", ROOT / "scripts" / "kev_count.py")
kc = importlib.util.module_from_spec(spec)
sys.modules["kev_count"] = kc
spec.loader.exec_module(kc)

PLC, WD, REST, FLOOD = 4001, 4002, 4003, 4004
HOGS = (5001, 5002)
SYSPAGE = 24


def word(st, cpu, cls, ev):
    return (st << 30) | (cpu << 24) | (cls << 10) | ev


def single(cpu, cls, ev, d1, d2, t=7):
    return struct.pack("<4I", word(0, cpu, cls, ev), t, d1, d2)


def split(cpu, ev, a, b, text):
    raw = text.encode() + b"\0"
    raw += b"\0" * (-len(raw) % 8)
    words = [a, b] + list(struct.unpack("<%dI" % (len(raw) // 4), raw))
    out = b""
    pairs = [words[i:i + 2] for i in range(0, len(words), 2)]
    for i, (x, y) in enumerate(pairs):
        st = 1 if i == 0 else (3 if i == len(pairs) - 1 else 2)
        out += struct.pack("<4I", word(st, cpu, kc.CLASS_THREAD, ev), 9, x, y)
    return out


def header(**over):
    attrs = {"DATE": "x", "LITTLE_ENDIAN": "TRUE", "ENCODING": "16 byte events",
             "CPU_NUM": "2", "SYSPAGE_LEN": str(SYSPAGE)}
    attrs.update(over)
    return (b"TRACE_HEADER_BEGIN::" + b"".join(b"TRACE_%s::%s" % (k.encode(), v.encode()) for k, v in attrs.items())
            + b"TRACE_HEADER_END::" + b"\xff" * SYSPAGE)


def kev(scan=3, beats=2, wd_rx=2, with_wd=True):
    b = header()
    b += split(0, kc.EV_PROCESS_NAME, 1, PLC, "opt/x/build/plc_main")
    b += split(0, kc.EV_THREAD_NAME, PLC, 11, "TASK0")
    b += split(0, kc.EV_THREAD_NAME, PLC, 6, "plc_dispatch")
    if with_wd:
        b += split(1, kc.EV_PROCESS_NAME, 1, WD, "opt/openplc-qnx/port/qnx/watchdog/openplc-wd")
    b += split(1, kc.EV_PROCESS_NAME, 1, REST, "opt/openplc-runtime/venvs/runtime/bin/python3")
    b += split(1, kc.EV_PROCESS_NAME, 1, FLOOD, "usr/bin/python3")
    b += single(1, kc.CLASS_THREAD, kc.ST_RUNNING, REST, 1)  # before the hogs: not counted as loaded
    for hog in HOGS:
        b += single(1, kc.CLASS_THREAD, kc.ST_RUNNING, hog, 1)
    for _ in range(scan):
        b += single(0, kc.CLASS_THREAD, kc.ST_RUNNING, PLC, 11)
    b += single(0, kc.CLASS_THREAD, kc.ST_RUNNING, PLC, 6)
    for _ in range(beats):  # sent while plc_dispatch is on CPU 0
        b += single(0, kc.CLASS_COMM, kc.COMM_SEND_PULSE, 65538, WD)
    b += single(1, kc.CLASS_THREAD, kc.ST_RUNNING, REST, 1)
    b += single(1, kc.CLASS_COMM, kc.COMM_SEND_PULSE, 65537, WD)  # sent from the REST server: not a beat
    b += single(1, kc.CLASS_THREAD, kc.ST_RUNNING, FLOOD, 1)
    b += single(1, kc.CLASS_THREAD, kc.ST_RUNNING, WD, 1)
    for _ in range(wd_rx):
        b += single(1, kc.CLASS_COMM, kc.COMM_RECEIVE_PULSE, 65538, WD)
    return b


def run(data, *args):
    import tempfile
    with tempfile.NamedTemporaryFile(suffix=".kev") as f:
        f.write(data)
        f.flush()
        out = io.StringIO()
        with redirect_stdout(out):
            rc = kc.main([f.name, *args])
    return rc, out.getvalue()


class KevCount(unittest.TestCase):
    def test_names_from_split_events(self):
        t = kc.parse(kev())
        self.assertEqual(t.processes[PLC], "opt/x/build/plc_main")
        self.assertEqual(t.threads[(PLC, 11)], "TASK0")
        self.assertEqual(t.header["CPU_NUM"], "2")

    def test_counts_attribute_beats_to_the_plc_thread_on_cpu(self):
        c = kc.counts(kc.parse(kev(scan=3, beats=2, wd_rx=4)), FLOOD, REST)
        self.assertEqual(c["scan_runs"], 3)
        self.assertEqual(c["dispatch_runs"], 1)
        self.assertEqual(c["beats_from_plc"], 2)  # the REST server's pulse is not counted
        self.assertEqual(c["wd_pulses_received"], 4)
        self.assertEqual(c["rest_runs"], 2)
        self.assertEqual(c["flood_runs"], 1)
        self.assertEqual(c["cpus"], 2)

    def test_loaded_counts_start_after_the_last_hog(self):
        c = kc.counts(kc.parse(kev(scan=3)), None, REST, HOGS)
        self.assertEqual(c["hogs_seen"], 2)
        self.assertEqual(c["scan_loaded"], 3)
        self.assertEqual(c["rest_loaded"], 1)

    def test_a_hog_never_on_cpu_is_a_fail(self):
        rc, out = run(kev(), "--hog-pids", "5001,5002,5003")
        self.assertEqual(rc, 1)
        self.assertIn("FAIL 2 of 3 hog processes", out)

    def test_all_pass(self):
        rc, out = run(kev(), "--flood-pid", str(FLOOD), "--rest-pid", str(REST), "--hog-pids", "5001 5002")
        self.assertEqual(rc, 0, out)
        self.assertIn("PASS 2 of 2 hog processes", out)
        self.assertIn("INFO REST server threads put on a CPU 2 times", out)
        self.assertNotIn("FAIL", out)
        self.assertIn("INFO flood process", out)

    def test_no_scan_is_a_fail(self):
        rc, out = run(kev(scan=0))
        self.assertEqual(rc, 1)
        self.assertIn("FAIL plc_main scan task TASK0", out)

    def test_no_beat_is_a_fail(self):
        rc, out = run(kev(beats=0))
        self.assertEqual(rc, 1)
        self.assertIn("FAIL plc_main sent 0 heartbeat pulses", out)

    def test_missing_watchdog_is_a_fail(self):
        rc, out = run(kev(with_wd=False))
        self.assertEqual(rc, 1)
        self.assertIn("FAIL the trace names one plc_main process and one openplc-wd", out)

    def test_not_a_trace(self):
        rc, out = run(b"hello")
        self.assertEqual(rc, 2)
        self.assertIn("FAIL kernel trace unreadable", out)

    def test_big_endian_refused(self):
        rc, out = run(header(LITTLE_ENDIAN="FALSE"))
        self.assertEqual(rc, 2)

    def test_output_has_no_times(self):
        """QDL 4.6(i): no time unit, rate or timestamp in what the script prints."""
        _, out = run(kev(), "--flood-pid", str(FLOOD), "--rest-pid", str(REST))
        self.assertIsNone(re.search(r"\b(ms|us|µs|ns|sec|seconds?|Hz|jitter|latency|per second)\b", out), out)


if __name__ == "__main__":
    unittest.main()
