# SPDX-License-Identifier: GPL-3.0-only
"""Community Choice draft kit (slice P-Q, ADR 0064): scripts/cc-kit.py and docs/hantar/cc-kit.json."""
import importlib.util
import re
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("cc_kit", REPO / "scripts" / "cc-kit.py")
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)

SRT = """1
00:00:00,550 --> 00:00:03,630
Four hogs

2
00:00:10,000 --> 00:00:12,000
outside the cut

3
00:00:34,350 --> 00:00:37,660
A resource manager
"""


class CcKit(unittest.TestCase):
    def setUp(self):
        self.conf = cc.load()

    def test_every_placeholder_has_a_value(self):
        values = cc.facts(self.conf)
        text = cc.draft_text(self.conf, values)
        self.assertNotRegex(text, r"\{\w+\}")
        for post in self.conf["posts"]:
            cc.fill(post["headline"] + post["stat"], values)

    def test_numbers_come_from_the_results_files(self):
        values = cc.facts(self.conf)
        for name in ("late", "scans", "t3_pass", "prog_pass", "att_refused"):
            self.assertRegex(values[name], r"^\d+$")

    def test_a_pattern_that_stops_matching_stops_the_build(self):
        conf = dict(self.conf, facts=[{"file": "README.md", "pattern": "no such line (\\d+)", "names": ["x"]}])
        with self.assertRaises(cc.BuildError):
            cc.facts(conf)

    def test_unknown_placeholder_is_an_error(self):
        with self.assertRaises(cc.BuildError):
            cc.fill("{nope}", {})

    def test_the_draft_does_not_ask_for_votes(self):
        text = cc.draft_text(self.conf, cc.facts(self.conf)).lower()
        body = text.split("## instagram post 1", 1)[1]
        self.assertNotRegex(body, r"\bvot(e|es|ing)\b")

    def test_cues_move_onto_the_cut_timeline(self):
        cues = cc.reel_cues(cc.srt_cues(SRT), [[0.0, 9.6], [34.2, 49.6]])
        self.assertEqual([c[2] for c in cues], ["Four hogs", "A resource manager"])
        self.assertAlmostEqual(cues[1][0], 34.35 - 34.2 + 9.6, places=3)

    def test_reel_is_short_and_shows_each_subtitle_in_its_window(self):
        r = self.conf["reel"]
        self.assertLessEqual(sum(b - a for a, b in r["segments"]), 30)
        cues = [(0.5, 3.0, "a"), (9.75, 13.0, "b")]
        sh = cc.reel_script(r["segments"], cues, "source.mp4", self.conf["reel_size"])
        self.assertIn("between(t,0.5,3.0)", sh)
        self.assertIn("between(t,9.75,13.0)", sh)
        self.assertIn("concat=n=2", sh)
        self.assertNotRegex(sh, r"music|\.mp3")

    def test_text_only_build_writes_the_draft(self):
        with tempfile.TemporaryDirectory() as d:
            out = cc.build(d, text_only=True, conf=self.conf)
            self.assertEqual([p.name for p in out], ["openplc-qnx-CC.md"])
            self.assertIn("QNX is a trademark of BlackBerry Limited", out[0].read_text())

    @unittest.skipIf(importlib.util.find_spec("PIL") is None, "Pillow not installed")
    def test_post_images_have_the_instagram_size(self):
        values = cc.facts(self.conf)
        img = cc.post_image(self.conf, self.conf["posts"][0], values)
        self.assertEqual(list(img.size), self.conf["size"])


if __name__ == "__main__":
    unittest.main()
