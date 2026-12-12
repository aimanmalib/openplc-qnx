"""demo/tank/tests/scan_stats.py: late-scan counts from the runtime's own counter, counts only (L3, ADR 0050)."""
import contextlib
import io
import json
import os
import re
import subprocess
import sys
import unittest

HERE = os.path.dirname(__file__)
TESTS = os.path.join(HERE, "..", "..", "demo", "tank", "tests")
sys.path.insert(0, TESTS)
import scan_stats  # noqa: E402

SCRIPT = os.path.join(TESTS, "scan_stats.py")
HOG = os.path.join(TESTS, "cpu-hog.sh")
LOAD = os.path.join(HERE, "..", "..", "scripts", "qnx-load-trace.sh")

# The shape of GET /api/status?include_stats=true in v4.3.2 (scan_cycle_manager.c), invented values.
TIMES = {k: 7 for k in ("scan_time_min", "scan_time_max", "scan_time_avg", "cycle_time_min", "cycle_time_max",
                        "cycle_time_avg", "cycle_latency_min", "cycle_latency_max", "cycle_latency_avg")}


def reply(*tasks):
    return {"status": "STATUS:RUNNING", "timing_stats": {"tasks": [dict(TIMES, name=n, scan_count=s, overruns=o)
                                                                   for n, s, o in tasks]}}


class Counts(unittest.TestCase):
    def test_one_task(self):
        self.assertEqual(scan_stats.counts(reply(("TASK0", 120, 3))), (120, 3))

    def test_tasks_are_summed(self):
        self.assertEqual(scan_stats.counts(reply(("TASK0", 100, 1), ("TASK1", 20, 0))), (120, 1))

    def test_bytes_reply(self):
        self.assertEqual(scan_stats.counts(json.dumps(reply(("TASK0", 5, 0))).encode()), (5, 0))

    def test_no_stats_fails(self):
        for body in ({"status": "STATUS:RUNNING"}, {"timing_stats": {"tasks": []}}, b"<html>", [], None):
            with self.subTest(body=body), self.assertRaises(scan_stats.StatsError):
                scan_stats.counts(body)

    def test_counter_must_be_a_whole_number(self):
        for bad in (None, -1, 1.5, "3", True):
            body = reply(("TASK0", 10, 0))
            body["timing_stats"]["tasks"][0]["overruns"] = bad
            with self.subTest(bad=bad), self.assertRaises(scan_stats.StatsError):
                scan_stats.counts(body)


class Delta(unittest.TestCase):
    def test_late_of_scans_between_readings(self):
        self.assertEqual(scan_stats.delta((100, 2), (4100, 2)), (0, 4000))
        self.assertEqual(scan_stats.delta((100, 2), (4100, 9)), (7, 4000))

    def test_counter_going_down_fails(self):
        with self.assertRaises(scan_stats.StatsError):
            scan_stats.delta((4100, 2), (100, 2))

    def test_parse_pair(self):
        self.assertEqual(scan_stats.parse_pair("4100 9\n"), (4100, 9))
        for bad in ("", "4100", "a b", "1 2 3"):
            with self.subTest(bad=bad), self.assertRaises(scan_stats.StatsError):
                scan_stats.parse_pair(bad)

    def test_cli_diff(self):
        out = subprocess.run([sys.executable, SCRIPT, "diff", "100 2", "4100 9"], capture_output=True, text=True)
        self.assertEqual((out.returncode, out.stdout), (0, "7 of 4000\n"))
        out = subprocess.run([sys.executable, SCRIPT, "diff", "", "4100 9"], capture_output=True, text=True)
        self.assertEqual(out.returncode, 1)

    def test_read_needs_a_token(self):
        env = {k: v for k, v in os.environ.items() if k != "STATS_TOKEN"}
        out = subprocess.run([sys.executable, SCRIPT, "read", "--port", "1"], capture_output=True, text=True, env=env)
        self.assertEqual(out.returncode, 1)
        self.assertIn("STATS_TOKEN", out.stderr)

    def test_never_prints_a_time(self):
        """Only the two counters leave the helper: no time field of the reply is printed (QDL 4.6(i))."""
        src = open(SCRIPT).read()
        self.assertNotRegex(src, r"print\([^)]*(scan_time|cycle_time|latency)")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            scan_stats.main(["diff", "1 0", "2 0"])
        self.assertRegex(buf.getvalue(), r"^\d+ of \d+\n$")


class Wiring(unittest.TestCase):
    def test_hog_script_counts_both_stretches(self):
        src = open(HOG).read()
        self.assertIn('late "before the hog" "$s0" "$s1"', src)
        self.assertIn('late "under the hog" "$s1" "$s2"', src)
        # the second reading is taken after the REST server answers again (it gets no CPU under the hog)
        self.assertLess(src.index('ok "the REST server answers again"'), src.index("s2=$(stats)"))

    def test_load_test_fails_closed_and_keeps_the_token_out_of_logs(self):
        src = open(LOAD).read()
        self.assertRegex(src, r"late scans: \[0-9\]\[0-9\]\* of")
        self.assertIn("FAIL no late-scan count for both stretches", src)
        echoes = [ln for ln in src.splitlines() if re.search(r"\becho\b", ln)]
        self.assertFalse([ln for ln in echoes if "token" in ln and "$token" in ln], "the token must not be echoed")


if __name__ == "__main__":
    unittest.main()
