# SPDX-License-Identifier: GPL-3.0-only
"""The demo video takes (slice P22): the steps files that scripts/video-terminal.sh plays on the target,
and the scroll timing of scripts/video-page.py."""
import importlib.util
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STEPS = sorted((ROOT / "demo" / "tank" / "video").glob("*-steps.txt"))
TANK_TAKE = ROOT / "demo" / "tank" / "video" / "terminal-steps.txt"
ADVISOR_TAKE = ROOT / "demo" / "tank" / "video" / "advisor-steps.txt"
spec = importlib.util.spec_from_file_location("video_page", ROOT / "scripts" / "video-page.py")
video_page = importlib.util.module_from_spec(spec)
spec.loader.exec_module(video_page)


def lines(path):
    return [ln for ln in path.read_text().splitlines() if ln.strip() and not ln.startswith("#")]


class StepsFiles(unittest.TestCase):
    def test_both_takes_exist(self):
        self.assertEqual([p.name for p in STEPS], ["advisor-steps.txt", "install-steps.txt", "terminal-steps.txt"])

    def test_directives_are_known_and_pauses_are_numbers(self):
        for path in STEPS:
            for ln in lines(path):
                if ln.startswith("@"):
                    self.assertRegex(ln, r"^@(say .+|pause \d+(\.\d+)?)$", f"{path.name}: {ln}")

    def test_no_host_paths_or_words_the_rules_forbid(self):
        banned = re.compile(r"/home/|e-stop|emergency|safety|production ready|unattended", re.I)
        for path in STEPS:
            self.assertIsNone(banned.search(path.read_text()), path.name)

    def test_tank_take_shows_the_story_in_order(self):
        cmds = [ln for ln in lines(TANK_TAKE) if not ln.startswith("@")]
        order = ["uname -a", "ls /dev/openplc", "echo 1 > /dev/openplc/ix/0.3", "echo 0 > /dev/openplc/ix/0.3",
                 "echo 1 > /dev/openplc/qx/0.0", "kill -9"]
        at = [next(i for i, c in enumerate(cmds) if c.startswith(o)) for o in order]
        self.assertEqual(at, sorted(at))

    def test_no_scan_counter_on_screen(self):
        # /dev/openplc/status carries cycles=N; the take may only show its plc= line (PRD K0 M1)
        for path in STEPS:
            for ln in lines(path):
                if "/dev/openplc/status" in ln:
                    self.assertTrue(ln.startswith("grep plc= "), f"{path.name}: {ln}")

    def test_stop_input_is_released_in_the_take(self):
        text = TANK_TAKE.read_text()
        self.assertLess(text.index("echo 1 > /dev/openplc/ix/0.3"), text.index("echo 0 > /dev/openplc/ix/0.3"))


    def test_advisor_take_runs_as_the_advisor_user_and_ends_with_the_plc_running(self):
        conf = dict(ln.split("=", 1) for ln in (ROOT / "port" / "qnx" / "openplc-qnx.conf").read_text().splitlines()
                    if ln and not ln.startswith("#") and "=" in ln)
        uid = conf["OPENPLC_ADVISOR_ID"]
        cmds = [ln for ln in lines(ADVISOR_TAKE) if not ln.startswith("@")]
        advisor_runs = [c for c in cmds if "python3 advisor.py" in c]
        self.assertTrue(advisor_runs)
        for c in advisor_runs:  # never as root on camera, and never writing the page's state file
            self.assertIn(f"on -u {uid} ", c)
        self.assertIn("--probe-write", " ".join(advisor_runs))
        self.assertTrue(all("--state-file ''" in c for c in advisor_runs if "--count" in c))
        kill = next(i for i, c in enumerate(cmds) if c.startswith("kill "))
        self.assertTrue(any(c.startswith("grep plc= ") for c in cmds[kill:]))


class ScrollSteps(unittest.TestCase):
    def test_leaves_a_still_second_at_each_end(self):
        self.assertEqual(video_page.scroll_steps(20), 180)

    def test_short_recording_still_scrolls_once(self):
        self.assertEqual(video_page.scroll_steps(1), 1)


if __name__ == "__main__":
    unittest.main()
