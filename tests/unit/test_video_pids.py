# SPDX-License-Identifier: GPL-3.0-only
"""The kill -9 panel of the demo video shows the process IDs of the terminal it sits next to.

video/pidin-take.txt holds the two pidin runs read from the same take; the panel values in video/filem.json and
the cut that shows the second run (t-f in video/index.tmpl) must agree with it."""
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VIDEO = ROOT / "video"
TEKS = json.loads((VIDEO / "filem.json").read_text(encoding="utf-8"))["teks"]
TMPL = (VIDEO / "index.tmpl").read_text(encoding="utf-8")


def runs():
    """{label: (media seconds, {name: pid})} from video/pidin-take.txt."""
    out, cur = {}, None
    for ln in (VIDEO / "pidin-take.txt").read_text(encoding="utf-8").splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        m = re.match(r"media ([\d.]+) (\w+)$", ln)
        if m:
            cur = m.group(2)
            out[cur] = (float(m.group(1)), {})
            continue
        m = re.match(r"running \(pid (\d+),", ln)
        if m:
            out[cur][1]["runtime"] = m.group(1)
            continue
        pid, path = ln.split(maxsplit=1)
        out[cur][1]["plc_main" if path.endswith("plc_main") else "runtime"] = pid
    return out


def clip(cid):
    tag = re.search(r'<video id="%s"[^>]*>' % cid, TMPL).group(0)
    get = lambda a: re.search(r'%s="([^"]+)"' % a, tag).group(1)
    media = get("data-media-start")
    media = TEKS[media.strip("{}")] if media.startswith("{{") else media
    return float(get("data-start")), float(get("data-duration")), float(media)


class KillPanel(unittest.TestCase):
    def test_panel_is_the_take(self):
        r = runs()
        before, after = r["before"][1], r["after"][1]
        self.assertEqual(TEKS["pid_teras_a"], before["plc_main"])
        self.assertEqual(TEKS["pid_teras_b"], after["plc_main"])
        self.assertEqual(TEKS["pid_rest_a"], before["runtime"])
        self.assertEqual(TEKS["pid_rest_b"], after["runtime"])
        self.assertEqual(r["status"][1]["runtime"], after["runtime"])

    def test_core_keeps_its_pid_and_the_server_gets_a_new_one(self):
        self.assertEqual(TEKS["pid_teras_a"], TEKS["pid_teras_b"])
        self.assertNotEqual(TEKS["pid_rest_a"], TEKS["pid_rest_b"])

    def test_first_pid_is_the_runtime_the_take_started(self):
        log = (ROOT / "results" / "qnx" / "video-takes.log").read_text(encoding="utf-8")
        self.assertIn("running (pid %s, supervised by slm" % TEKS["pid_rest_a"], log)

    def test_cuts_show_both_runs_and_the_after_column_waits_for_the_second(self):
        r = runs()
        for cid, label in (("t-e", "before"), ("t-f", "after")):
            st, du, media = clip(cid)
            self.assertTrue(media <= r[label][0] <= media + du, cid)
        st, du, media = clip("t-f")
        wipe = float(re.search(r'wipe\("\.pids \.after", ([\d.]+)', TMPL).group(1))
        printed = st + r["after"][0] - media
        self.assertTrue(st <= wipe <= st + du, wipe)
        self.assertLessEqual(abs(wipe - printed), 0.3)
        est, edu, _ = clip("t-e")
        self.assertAlmostEqual(est + edu, st)


if __name__ == "__main__":
    unittest.main()
