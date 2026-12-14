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

class Version4(unittest.TestCase):
    """ADR 0057: the hook chart, the patch list and the figures on screen stay true to the repository."""

    def test_hook_chart_is_the_hog_record(self):
        spec = importlib.util.spec_from_file_location("video_hog", ROOT / "scripts" / "video-hog.py")
        vh = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(vh)
        keys = vh.chart(*vh.load(ROOT / "results" / "qnx" / "hog-record.jsonl"))
        for k, v in keys.items():
            self.assertEqual(FILM["teks"][k], v, k)
        self.assertEqual(FILM["teks"]["hog_rest"], "no answer")
        self.assertEqual(FILM["teks"]["hog_alarm"], "0")

    def test_late_scan_line_is_the_traced_run(self):
        m = re.search(r"late scans (\d+ of \d+) under the hogs", FILM["teks"]["kait_late"])
        log = (ROOT / "results" / "qnx" / "beban-trace.log").read_text(encoding="utf-8")
        self.assertIn("INFO under the hog: late scans: %s " % m.group(1), log)

    def test_patch_titles_and_reports_are_the_patches_in_order(self):
        import email
        # The film shows the nine patches that make the runtime build and run. 0011 came after the
        # video (ADR 0062) and is not in it.
        files = [p for p in sorted((ROOT / "patches").glob("0*.patch")) if p.name[:4] <= "0009"]
        self.assertEqual(len(files), 9)
        self.assertNotIn("p10", FILM["teks"])
        for i, path in enumerate(files, 1):
            msg = email.message_from_string(path.read_text(encoding="utf-8"))
            subject = " ".join(msg["Subject"].split()).split("] ", 1)[-1]
            self.assertEqual(FILM["teks"]["p%d" % i], path.name[:4] + " " + subject)
            up = re.search(r"^Upstream: \S+/(issues|pull)/(\d+)", path.read_text(encoding="utf-8"), re.M)
            want = "#%s%s" % (up.group(2), " (PR)" if up.group(1) == "pull" else "")
            self.assertEqual(FILM["teks"]["p%d_u" % i], want, path.name)
            self.assertIn("{{p%d}}" % i, TMPL)

    def test_figures_match_their_logs(self):
        t = FILM["teks"]
        wd = (ROOT / "results" / "qnx" / "watchdog.log").read_text(encoding="utf-8")
        self.assertIn("result: %s checks passed" % t["wd_n"], wd)
        for i in range(1, 6):
            self.assertIn("\nPASS " + t["wd%d" % i], wd)
        atk = (ROOT / "results" / "qnx" / "serangan.md").read_text(encoding="utf-8")
        self.assertIn("**%s attacks refused.**" % t["atk_n"], atk)
        for i in range(1, 4):
            self.assertIn("| %s | refused | refused | `%s` |" % (t["atk%d_how" % i], t["atk%d_err" % i]), atk)
        self.assertIn("%s steps passed" % t["u1_n"], (ROOT / "results" / "qnx" / "T3.md").read_text(encoding="utf-8"))
        self.assertIn(t["u3_n"], (ROOT / "results" / "qnx" / "compat.md").read_text(encoding="utf-8"))

    def test_code_face_is_embedded(self):
        # without an embedded monospace face the renderer substitutes a proportional one that draws "->" as an arrow
        m = re.search(r'@font-face \{ font-family: "([^"]+)";[^}]*src: url\("(fonts/[^"]+)"\)', TMPL)
        self.assertIsNotNone(m)
        self.assertTrue((VIDEO / m.group(2)).is_file())
        self.assertTrue((VIDEO / "fonts" / "OFL.txt").is_file())
        self.assertIn('--fon-mono: "%s"' % m.group(1), TMPL)

    def test_spoken_lines_start_inside_their_scene_order(self):
        starts = {v["id"]: v["mula"] for v in FILM["suara"]}
        self.assertEqual(list(starts)[:4], ["kait", "buka", "rajah", "devfs"])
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
