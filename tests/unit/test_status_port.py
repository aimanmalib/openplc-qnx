# SPDX-License-Identifier: GPL-3.0-only
"""Tests for scripts/status-port.py (results/status-port.md generator)."""
import importlib.util
import json
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("status_port", REPO / "scripts" / "status-port.py")
status_port = importlib.util.module_from_spec(spec)
spec.loader.exec_module(status_port)

STEPS = [{"id": 1, "step": "upload program.zip", "ok": True, "detail": ""},
         {"id": 2, "step": "compile on the runtime", "ok": True, "detail": ""},
         {"id": 3, "step": "debug WebSocket reads the variables", "ok": False, "detail": ""}]


class StatusPortTest(unittest.TestCase):
    def test_count_by_prefix(self):
        self.assertEqual(status_port.count(STEPS, ["upload", "compile"]), (2, 2))
        self.assertEqual(status_port.count(STEPS, ["debug WebSocket"]), (0, 1))
        self.assertEqual(status_port.count(STEPS, ["nothing"]), (0, 0))

    def test_render_counts_and_no_other_platform(self):
        features = [{"feature": "Upload", "state": "enabled", "t3": ["upload", "compile"], "evidence": ["x.md"]},
                    {"feature": "OPC UA", "state": "disabled", "why": "out of scope"}]
        text = status_port.render(features, {"steps": STEPS}, "T3.json")
        self.assertIn("2 of 3 steps passed", text)
        self.assertIn("| Upload | enabled | - | 2 of 2 | `x.md` |", text)
        self.assertIn("| OPC UA | disabled | out of scope | - | - |", text)
        self.assertIn("not for controlling real machinery", text)
        self.assertNotRegex(text, re.compile("linux", re.I))

    def test_committed_statements_are_complete(self):
        data = json.loads((REPO / "port/qnx/status-port.json").read_text())
        for f in data["features"]:
            self.assertTrue(f["feature"] and f["state"], f)
            for e in f.get("evidence", []):
                self.assertTrue((REPO / e).exists() or e.startswith("results/"), e)
        text = status_port.render(data["features"], None, "")
        self.assertIn("no results yet", text)
        self.assertNotRegex(text, re.compile(r"linux vs|faster|slower|latency|jitter|[0-9] ?(us|ms)\b", re.I))


if __name__ == "__main__":
    unittest.main()
