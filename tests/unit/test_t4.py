# SPDX-License-Identifier: GPL-3.0-only
"""T4 soak helpers: the window verdict of demo/tank/tests/soak.py and the status hold of
scripts/runtime-check.py --watch."""
import argparse
import importlib.util
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


soak = load("tank_soak", REPO / "demo" / "tank" / "tests" / "soak.py")
runtime_check = load("runtime_check_t4", REPO / "scripts" / "runtime-check.py")


def window(**kw):
    w = soak.new_window()
    w.update({"on": 3, "off": 5, "levels": [310, 790]}, **kw)
    return w


class Verdict(unittest.TestCase):
    def test_pump_both_ways_level_inside_passes(self):
        ok, text = soak.verdict(window(), 200, 900)
        self.assertTrue(ok, text)
        self.assertNotIn("--", text)

    def test_each_problem_fails_and_is_named(self):
        cases = {
            "pump not seen both on and off": window(on=0),
            "level left 200..900": window(levels=[150, 500]),
            "alarm on in 2 samples": window(alarm=2),
            "1 samples without an answer": window(missed=1),
        }
        for problem, w in cases.items():
            ok, text = soak.verdict(w, 200, 900)
            self.assertFalse(ok, problem)
            self.assertIn(problem, text)

    def test_no_levels_fails(self):
        ok, text = soak.verdict(window(levels=[], missed=4), 200, 900)
        self.assertFalse(ok)
        self.assertIn("level ?", text)


class FakeRuntime:
    def __init__(self, states):
        self.states = list(states)

    def call(self, method, path):
        return 200, {"status": self.states.pop(0)}


class ExpiringRuntime:
    """Answers 401 like the runtime once its JWT has expired, until admin() logs in again."""

    def __init__(self):
        self.expired, self.logins = True, 0

    def call(self, method, path):
        if self.expired:
            return 401, {"msg": "Token has expired"}
        return 200, {"status": "STATUS:RUNNING"}

    def admin(self, state_file):
        self.expired, self.logins = False, self.logins + 1
        return "log in as the stored admin: HTTP 200"


class WatchHold(unittest.TestCase):
    def args(self, hold, watch=True, admin_file=None):
        return argparse.Namespace(hold=hold, every=0.001, watch=watch, admin_file=admin_file)

    def test_expired_token_logs_in_again(self):
        rt = ExpiringRuntime()
        self.assertEqual(runtime_check.hold(rt, self.args(0.01, admin_file="admin.json")), 0)
        self.assertEqual(rt.logins, 1)

    def test_expired_token_without_admin_file_fails(self):
        self.assertEqual(runtime_check.hold(ExpiringRuntime(), self.args(0.01)), 1)

    def test_all_running_passes(self):
        rt = FakeRuntime(["RUNNING"] * 10000)
        self.assertEqual(runtime_check.hold(rt, self.args(0.01)), 0)

    def test_one_other_state_fails(self):
        rt = FakeRuntime(["STOPPED"] + ["RUNNING"] * 10000)
        self.assertEqual(runtime_check.hold(rt, self.args(0.01)), 1)

    def test_watch_without_reads_fails_but_upload_hold_zero_does_not(self):
        self.assertEqual(runtime_check.hold(FakeRuntime([]), self.args(0)), 1)
        self.assertEqual(runtime_check.hold(FakeRuntime([]), self.args(0, watch=False)), 0)


if __name__ == "__main__":
    unittest.main()
