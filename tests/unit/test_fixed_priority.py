# SPDX-License-Identifier: GPL-3.0-only
"""The fixed-priority claim is checked on the target and the docs say what the log shows (ADR 0056)."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PLUGIN = ROOT / "plugins" / "qnx_resmgr"
LOG = ROOT / "results" / "qnx" / "fixed-priority.log"
SKILL = ROOT / "docs" / "upstream" / "qnx-resmgr-file-per-point" / "SKILL.md"
HOG = ROOT / "demo" / "tank" / "tests" / "cpu-hog.sh"


def env_default(name):
    m = re.search(r"\b%s=\$\{%s:-(\d+)\}" % (name, name), HOG.read_text())
    return int(m.group(1))


class FixedPriority(unittest.TestCase):
    def setUp(self):
        self.log = LOG.read_text()

    def test_plugin_channel_is_fixed_priority(self):
        src = (PLUGIN / "qnx_resmgr_dev.c").read_text()
        self.assertRegex(src, r"ChannelCreate\([^)]*_NTO_CHF_FIXED_PRIORITY")

    def test_log_is_from_qnx_and_all_checks_pass(self):
        self.assertTrue(self.log.startswith("# uname -a: QNX "))
        self.assertNotIn("\nFAIL ", self.log)
        m = re.search(r"^result: (\d+) of (\d+) checks passed$", self.log, re.M)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), m.group(2))
        self.assertEqual(int(m.group(1)), 8)

    def test_log_covers_the_shipped_priorities(self):
        svc = json.loads((PLUGIN / "qnx_resmgr.json").read_text())["service_priority"]
        obs, hog = env_default("OBS_PRIO"), env_default("HOG_PRIO")
        self.assertIn(f"## the /dev/openplc layout: service {svc}, observer and plant {obs}, CPU hog {hog}", self.log)
        for client in (obs, hog):
            self.assertIn(f"PASS _NTO_CHF_FIXED_PRIORITY channel: a priority-{client} client leaves the server at {svc}",
                          self.log)
            self.assertIn(f"PASS plain channel (control): a priority-{client} client moves the server to {client}",
                          self.log)

    def test_log_has_no_times(self):
        self.assertNotRegex(self.log, r"\d\s*(ms|us|µs|ns)\b")

    def test_skill_states_the_result(self):
        text = SKILL.read_text()
        self.assertNotIn("not measured", text)
        self.assertIn("checked on QNX 8.0", text)


if __name__ == "__main__":
    unittest.main()
