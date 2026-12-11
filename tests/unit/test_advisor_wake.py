# SPDX-License-Identifier: GPL-3.0-only
"""demo/advisor/wake.py: the advisor waits on io_notify (ADR 0043) and falls back to a sleep."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "demo" / "advisor"))
from wake import ChangeWait  # noqa: E402


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


class Fakes:
    """select() answers from a queue; sleep() advances the clock and is recorded."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.selects = []
        self.sleeps = []
        self.clock = Clock()

    def select(self, r, w, x, timeout):
        self.selects.append(timeout)
        return (r if self.answers.pop(0) else []), [], []

    def sleep(self, s):
        self.sleeps.append(s)
        self.clock.t += s


class ChangeWaitTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.files = []
        for name, v in (("pump", "1\n"), ("alarm", "0\n")):
            p = Path(self.tmp.name) / name
            p.write_text(v)
            self.files.append(p)

    def tearDown(self):
        self.tmp.cleanup()

    def make(self, answers, min_gap_s=0):
        f = Fakes(answers)
        w = ChangeWait(self.files, min_gap_s, select_fn=f.select, sleep=f.sleep, clock=f.clock)
        return w, f

    def test_plain_files_fall_back_to_sleep(self):
        # Real select() on regular files: always readable, so the probe turns notify off.
        w = ChangeWait(self.files, sleep=lambda s: None)
        try:
            self.assertFalse(w.notify)
            self.assertFalse(w.wait(2))
        finally:
            w.close()
        self.assertEqual(w.fds, [])

    def test_device_not_ready_after_read_uses_select(self):
        w, f = self.make([False, False])
        self.assertTrue(w.notify)
        w.mark()
        self.assertFalse(w.wait(2))  # timed out: no change
        self.assertEqual(f.selects, [0, 2])
        self.assertEqual(f.sleeps, [])
        w.close()

    def test_change_wakes_at_once_when_the_gap_has_passed(self):
        w, f = self.make([False, True], min_gap_s=1)
        w.mark()
        f.clock.t += 1.5
        self.assertTrue(w.wait(2))
        self.assertEqual(f.sleeps, [])
        w.close()

    def test_change_soon_after_a_look_waits_out_the_gap(self):
        w, f = self.make([False, True], min_gap_s=1)
        w.mark()
        f.clock.t += 0.25
        self.assertTrue(w.wait(2))
        self.assertEqual(f.sleeps, [0.75])
        w.close()

    def test_no_watched_files_sleeps_the_interval(self):
        f = Fakes([])
        w = ChangeWait([], select_fn=f.select, sleep=f.sleep, clock=f.clock)
        self.assertFalse(w.notify)
        self.assertFalse(w.wait(2))
        self.assertEqual((f.selects, f.sleeps), ([], [2]))

    def test_missing_file_sleeps_and_leaks_no_fd(self):
        before = len(os.listdir("/proc/self/fd")) if os.path.isdir("/proc/self/fd") else None
        w = ChangeWait([self.files[0], Path(self.tmp.name) / "none"], sleep=lambda s: None)
        self.assertFalse(w.notify)
        self.assertEqual(w.fds, [])
        if before is not None:
            self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_select_error_turns_notify_off(self):
        w, f = self.make([False])

        def broken(*_):
            raise OSError("gone")

        w._select = broken
        self.assertFalse(w.wait(2))
        self.assertFalse(w.notify)
        self.assertEqual(f.sleeps, [2])

    def test_shipped_settings_wake_on_known_signals(self):
        import tomllib
        cfg = tomllib.loads((REPO / "demo" / "advisor" / "advisor.toml").read_text())["advisor"]
        sys.path.insert(0, str(REPO / "demo" / "advisor"))
        import advisor
        self.assertTrue(set(cfg["wake_on"]) <= set(advisor.SIGNALS))
        self.assertGreaterEqual(cfg["wake_min_s"], 0)


if __name__ == "__main__":
    unittest.main()
