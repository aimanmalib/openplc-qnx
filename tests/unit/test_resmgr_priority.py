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


if __name__ == "__main__":
    unittest.main()
