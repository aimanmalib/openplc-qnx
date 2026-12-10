# SPDX-License-Identifier: GPL-3.0-only
"""The demo video sources (slice P23): video/filem.json, video/skrip.json, video/index.tmpl, video/assets.txt.

The rendered mp4 is not in git; these checks keep the committed sources consistent with each other and with
the project rules (no timing figures, the prototype notice, no tool label, captions = the script)."""
import importlib.util
import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VIDEO = ROOT / "video"


def load(name):
    return json.loads((VIDEO / name).read_text(encoding="utf-8"))


FILM, SCRIPT = load("filem.json"), load("skrip.json")
TMPL = (VIDEO / "index.tmpl").read_text(encoding="utf-8")
ASSETS = [ln.split() for ln in (VIDEO / "assets.txt").read_text().splitlines() if ln.strip() and not ln.startswith("#")]


def clips():
    """(id, start, duration) of every clip whose times are literal numbers in the template."""
    out = []
    for m in re.finditer(r'<(?:div|video)[^>]*\bid="([^"]+)"[^>]*\bclass="[^"]*\bclip\b[^"]*"[^>]*>', TMPL):
        tag = m.group(0)
        st = re.search(r'data-start="([\d.]+)"', tag)
        du = re.search(r'data-duration="([\d.]+)"', tag)
        if st and du:
            out.append((m.group(1), float(st.group(1)), float(du.group(1))))
    return out


class Sources(unittest.TestCase):
    def test_every_line_in_the_film_is_in_the_script_in_order(self):
        self.assertEqual([v["id"] for v in FILM["suara"]], [b["id"] for b in SCRIPT["baris"]])
        starts = [v["mula"] for v in FILM["suara"]]
        self.assertEqual(starts, sorted(starts))

    def test_every_template_key_has_a_value(self):
        keys = set(re.findall(r"\{\{(\w+)\}\}", TMPL)) - {"tempoh"}
        self.assertEqual(sorted(keys - set(FILM["teks"])), [])

    def test_every_asset_the_template_uses_is_listed(self):
        used = set(re.findall(r'src="assets/([^"]+)"', TMPL))
        self.assertEqual(sorted(used - {a[2] for a in ASSETS}), [])
        self.assertTrue(all(a[0] in ("take", "still") for a in ASSETS))

    def test_no_clip_runs_past_the_end(self):
        end = float(FILM["tempoh"])
        for cid, st, du in clips():
            self.assertLessEqual(st + du, end + 1e-6, cid)

    def test_length_within_the_plan(self):
        self.assertLessEqual(float(FILM["tempoh"]), 170)

    def test_end_card_carries_the_repo_codelab_notice_and_credits(self):
        words = " ".join(FILM["teks"].values())
        self.assertIn("Educational prototype, not for controlling real machinery.", words)
        self.assertEqual(FILM["teks"]["akhir_repo"], "github.com/aimanmalib/openplc-qnx")
        self.assertIn("Bahasa Melayu", FILM["teks"]["akhir_codelab"])
        self.assertIn("Autonomy Logic", FILM["teks"]["akhir_tm"])
        self.assertIn("BlackBerry", FILM["teks"]["akhir_tm"])
        for key in ("akhir_repo", "akhir_codelab", "akhir_prototaip", "akhir_tm"):
            self.assertIn("{{%s}}" % key, TMPL)

    def test_no_tool_label_on_screen_or_in_the_narration(self):
        # ADR 0026: the video names no authoring tool and carries no voice label
        self.assertNotIn("label_ai", FILM["teks"])
        self.assertNotIn("label_ai", TMPL)
        text = " ".join([*(str(v) for v in FILM["teks"].values()),
                         *(b["sari"] + " " + b.get("baca", "") for b in SCRIPT["baris"])])
        self.assertIsNone(re.search(r"\bAI\b|Claude|agent skills|voice clone|clone of", text, re.I))

class Version3(unittest.TestCase):
    """ADR 0030: the code, the patch titles and the install cut on screen stay true to the repository."""

    def test_code_excerpt_is_io_open_from_the_plugin(self):
        src = (ROOT / "plugins" / "qnx_resmgr" / "qnx_resmgr_dev.c").read_text(encoding="utf-8")
        code = FILM["teks"]["kod_petikan"]
        self.assertIn(code, src)
        self.assertTrue(code.startswith("static int io_open("))
        self.assertIn("return EACCES;", code)
        # the highlight covers lines 10-11 of the excerpt: the write-flag check and its EACCES
        lines = code.split("\n")
        self.assertIn("_IO_FLAG_WR", lines[10])
        self.assertIn("EACCES", lines[11])
        self.assertIn("top: calc(10 * 1.5em); height: 3em;", TMPL)

    def test_patch_titles_are_the_patches_in_order(self):
        # version 3 shows the eight patches that make the runtime build and run; patch 0009
        # (ADR 0032) came after the video and is named in the README, not in the film
        files = sorted(p.name for p in (ROOT / "patches").glob("0*.patch"))[:8]
        self.assertEqual(files[-1][:4], "0008")
        self.assertNotIn("p9", FILM["teks"])
        for i, name in enumerate(files, 1):
            title = FILM["teks"]["p%d" % i]
            self.assertTrue(title.startswith(name[:4] + " "), title)
            self.assertIn("{{p%d}}" % i, TMPL)

    def test_install_cut_skips_the_showmem_lines(self):
        # install.mp4: the showmem error is on screen from media 10.57 s (measured frame by frame;
        # 10.4 s is clean) and the cmake lines with durations scroll off at about 26 s (ADR 0030)
        a = re.search(r'id="install-a"[^>]*data-duration="([\d.]+)" data-media-start="([\d.]+)"', TMPL)
        b = re.search(r'id="install-b"[^>]*data-duration="([\d.]+)" data-media-start="([\d.]+)"', TMPL)
        self.assertLessEqual(float(a.group(2)) + float(a.group(1)), 10.45)
        self.assertGreaterEqual(float(b.group(2)), 26.4)

    def test_code_face_is_embedded(self):
        # without an embedded monospace face the renderer substitutes a proportional one that draws "->" as an arrow
        m = re.search(r'@font-face \{ font-family: "([^"]+)";[^}]*src: url\("(fonts/[^"]+)"\)', TMPL)
        self.assertIsNotNone(m)
        self.assertTrue((VIDEO / m.group(2)).is_file())
        self.assertTrue((VIDEO / "fonts" / "OFL.txt").is_file())
        self.assertIn('--fon-mono: "%s"' % m.group(1), TMPL)

    def test_spoken_lines_start_inside_their_scene_order(self):
        starts = {v["id"]: v["mula"] for v in FILM["suara"]}
        self.assertEqual(list(starts)[:4], ["kait", "buka", "sebab", "rajah"])
        self.assertGreaterEqual(float(FILM["tempoh"]), max(starts.values()))


class Words(unittest.TestCase):
    def all_text(self):
        return " ".join([*(str(v) for v in FILM["teks"].values()),
                         *(b["sari"] for b in SCRIPT["baris"]), *(b.get("baca", "") for b in SCRIPT["baris"])])

    def test_no_timing_figures_or_forbidden_words(self):
        # PRD K0 M1: no timing figures or OS comparison; P7/P12 wording
        text = self.all_text()
        self.assertIsNone(re.search(r"\d\s*(ms|µs|us|ns|milliseconds?|microseconds?)\b", text))
        self.assertIsNone(re.search(r"linux|e-stop|emergency|safety|production ready|unattended|overrun|jitter",
                                    text, re.I))

    def test_captions_are_the_spoken_lines_of_the_script_doc(self):
        doc = (ROOT / "docs" / "hantar" / "SKRIP-VIDEO.md").read_text(encoding="utf-8")
        for b in SCRIPT["baris"]:
            self.assertIn('"%s"' % b["sari"], doc, b["id"])


spec = importlib.util.spec_from_file_location("video_srt", ROOT / "scripts" / "video-srt.py")
video_srt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(video_srt)


class Srt(unittest.TestCase):
    PAGE = ('<div id="cap-b-1" class="clip cap" data-start="4.20" data-duration="1.50" data-track-index="30">'
            '<span>I write 1 &amp; the pump stops.</span></div>\n'
            '<div id="cap-a-0" class="clip cap" data-start="0.75" data-duration="2.92" data-track-index="30">'
            '<span>First line.</span></div>')

    def test_captions_in_time_order_and_unescaped(self):
        self.assertEqual(video_srt.captions(self.PAGE),
                         [(0.75, 3.67, "First line."), (4.2, 5.7, "I write 1 & the pump stops.")])

    def test_srt_stamps(self):
        self.assertEqual(video_srt.stamp(95.65), "00:01:35,650")
        self.assertEqual(video_srt.stamp(3725.004), "01:02:05,004")
        self.assertTrue(video_srt.srt(video_srt.captions(self.PAGE)).startswith("1\n00:00:00,750 --> 00:00:03,670\nFirst line.\n\n2\n"))

    def test_committed_srt_is_the_script(self):
        # sari-kata.srt is generated from the built captions: together its lines spell the spoken lines in order
        cues = [b.split("\n", 2)[2].strip() for b in
                (ROOT / "docs" / "hantar" / "sari-kata.srt").read_text(encoding="utf-8").strip().split("\n\n")]
        self.assertEqual(" ".join(cues), " ".join(b["sari"] for b in SCRIPT["baris"]))


if __name__ == "__main__":
    unittest.main()
