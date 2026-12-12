# SPDX-License-Identifier: GPL-3.0-only
"""The /dev/openplc service priority sits above ordinary processes and the CPU hog (ADR 0045).

On the QSTI the web server and most system processes run at priority 10, the disk driver's
workers at 15 and io-sock at 21. The service thread runs at a fixed priority from qnx_resmgr.json;
at 10 a busy process at 12 cut the tank's I/O while the PLC kept scanning.
"""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "qnx_resmgr"
HOG = ROOT / "demo" / "tank" / "tests" / "cpu-hog.sh"

WEB_SERVER_PRIORITY = 10  # QNX default priority, the REST server's on the QSTI
IO_SOCK_PRIORITY = 21     # the network stack's threads on the QSTI


def shipped_priority():
    return json.loads((PLUGIN / "qnx_resmgr.json").read_text())["service_priority"]


class ServicePriority(unittest.TestCase):
    def test_above_ordinary_processes_below_io_sock(self):
        svc = shipped_priority()
        self.assertGreater(svc, WEB_SERVER_PRIORITY)
        self.assertLess(svc, IO_SOCK_PRIORITY)

    def test_code_default_matches_shipped_config(self):
        src = (PLUGIN / "qnx_resmgr_conf.c").read_text()
        m = re.search(r"service_priority\s*=\s*(\d+);", src)
        self.assertIsNotNone(m)
        self.assertEqual(int(m.group(1)), shipped_priority())

    def test_hog_sits_between_web_server_and_service(self):
        m = re.search(r"^HOG_PRIO=\$\{HOG_PRIO:-(\d+)\}", HOG.read_text(), re.M)
        self.assertIsNotNone(m)
        hog = int(m.group(1))
        self.assertGreater(hog, WEB_SERVER_PRIORITY)
        self.assertLess(hog, shipped_priority())


class HogWatch(unittest.TestCase):
    """demo/tank/tests/hog_watch.py, the loaded stretch: its judgement of a sample and the hog files."""

    def setUp(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("hog_watch", HOG.parent / "hog_watch.py")
        self.hw = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.hw)
        self.args = self.hw.argparse.Namespace(low=300, high=800, margin=100)

    def judge(self, **over):
        s = {"on": 3, "off": 3, "alarm": 0, "notrun": 0, "levels": [310, 790]}
        s.update(over)
        r = self.hw.Report()
        self.hw.regulates(r, "x", s, self.args)
        return r

    def test_a_tank_in_its_band_passes(self):
        self.assertEqual(self.judge().fails, 0)

    def test_each_fault_fails_once(self):
        for over in ({"on": 0}, {"levels": [22, 790]}, {"alarm": 1}, {"notrun": 2}, {"levels": []}):
            self.assertEqual(self.judge(**over).fails, 1, over)

    def test_hog_files(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            good, half, gone = (Path(d) / n for n in ("a", "b", "c"))
            good.write_text("123 12")
            half.write_text("456")
            self.assertEqual(self.hw.hogs([str(good), str(half), str(gone)]), [(123, 12)])

    def test_record_has_values_and_no_clock(self):
        import json
        import tempfile
        a = self.hw.argparse.Namespace(n=4, prio=12, low=300, high=800)
        rows = [self.hw.row(0, "512", "1", "0", "RUNNING"), self.hw.row(1, "?", "0", "0", None)]
        self.assertEqual(rows[1], {"n": 1, "level": None, "pump": 0, "alarm": 0, "plc": "?"})
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "r.jsonl"
            self.hw.record(str(path), a, False, rows)
            lines = [json.loads(x) for x in path.read_text().splitlines()]
        self.assertEqual(lines[0]["rest"], "no answer")
        self.assertEqual(lines[1]["level"], 512)
        for line in lines:  # QDL 4.6(i): readings and states only
            self.assertFalse({"t", "time", "ms", "us", "utc"} & set(line), line)


if __name__ == "__main__":
    unittest.main()
