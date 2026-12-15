# SPDX-License-Identifier: GPL-3.0-only
"""docs/hantar/HANTAR.md (the form text) and scripts/hantar-html.py (the owner's copy sheet)."""
import contextlib
import glob
import importlib.util
import io
import re
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
HANTAR = REPO / "docs" / "hantar" / "HANTAR.md"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


hh = load("hantar_html", "hantar-html.py")

SAMPLE = """# Title <x>

## How to use this file

A note.

## Tagline

Short & sweet.

## About the project

<!-- huraian mula -->
## Inspiration

One two three.
<!-- huraian akhir -->

## Built with

qnx
"""


class FormText(unittest.TestCase):
    """Shape of the form text (PRD §8): limits, headings, and that every file it names exists."""

    @classmethod
    def setUpClass(cls):
        cls.text = HANTAR.read_text()
        cls.title, items = hh.fields(cls.text)
        cls.fields = dict(items)
        cls.desc = cls.fields[hh.DESCRIPTION]

    def test_description_length_is_within_the_plan(self):
        self.assertGreaterEqual(hh.words(self.desc), 500)
        self.assertLessEqual(hh.words(self.desc), 900)

    def test_tagline_fits_the_form(self):
        self.assertTrue(self.fields["Tagline"])
        self.assertLessEqual(len(self.fields["Tagline"]), 140)

    def test_description_has_the_devpost_and_required_sections(self):
        headings = re.findall(r"^## (.+)$", self.desc, re.M)
        # ADR 0055: "What I learned" made room for the CPU hog run (the 900-word limit).
        # Juri round 8: "What's next" replaces "Challenges I ran into".
        for h in ("Who it is for", "What it does", "How I built it", "Evidence of QNX use", "What's next",
                  "Tested on the target", "Upstream", "Limitations"):
            self.assertIn(h, headings)
        # ADR 0026: the text follows the event rules, which ask for no section on tools.
        self.assertNotIn("Use of AI tools", headings)
        innovation = self.desc.split("**Innovation & AI Creativity.**", 1)[1]
        # Juri round 7: the form text names four mechanisms; ThreadCtl stays in the README table.
        for mechanism in ("/dev/openplc", "_NTO_CHF_FIXED_PRIORITY", "slm", "on -u"):
            self.assertIn(mechanism, innovation)
        for c in ("Technological Implementation", "Design", "Potential Impact", "Innovation & AI Creativity"):
            self.assertIn(f"**{c}.**", self.desc)
        # ADR 0055 (revises ADR 0028): the fourth criterion uses its full official name, and "AI" appears only
        # under it, about the advisor, a product feature outside the control loop. No tool is named.
        before = self.desc.split("**Innovation & AI Creativity.**", 1)[0]
        self.assertIsNone(re.search(r"\bAI\b", before))
        self.assertIn("advisor", innovation)
        # Juri round 8: the advisor stays out of the control loop, said as "outside" or as "the PLC never waits for it".
        self.assertRegex(innovation, r"outside the control loop|the PLC never waits for it")
        self.assertIn("its own user", innovation)
        self.assertIn("cannot write an output", innovation)

    def test_hog_run_numbers_come_from_the_load_log(self):
        # ADR 0055: each number in the hog bullet is a line in results/qnx/beban-trace.log,
        # in the form text and in the README's "Who it is for" list alike.
        readme = (REPO / "README.md").read_text()
        for text in (self.desc, readme):
            with self.subTest(text=text[:40]):
                self._hog_bullet_matches_the_log(text)

    def test_old_licence_sentence_is_gone(self):
        # Forum topic 45882: measuring your own software is allowed; only QNX's own numbers are not.
        readme = (REPO / "README.md").read_text()
        for text in (self.desc, readme):
            self.assertIsNone(re.search(r"licen[cs]e (doesn't|does not) allow", text, re.I))
            self.assertIn("These counts are for my own code on an emulated CPU.", text)
            self.assertRegex(text, r"(?i)no numbers about QNX itself\.")

    def _hog_bullet_matches_the_log(self, text):
        log = (REPO / "results" / "qnx" / "beban-trace.log").read_text()
        bullet = " ".join(next(l for l in text.split("\n- ") if l.startswith("I ran") and "CPU hogs" in l).split())
        hogs, prio = re.search(r"I ran (\d+) CPU hogs at priority (\d+)", bullet).groups()
        self.assertIn(f"PASS {hogs} hog(s) running at priority {prio}", log)
        rest, dev = re.search(r"REST server \((\d+)\) and below the PLC's `/dev/openplc` thread \((\d+)\)", bullet).groups()
        self.assertIn(f"above the REST server ({rest}), below the /dev/openplc service ({dev})", log)
        # Juri round 8: the form text gives the late-scan count; the README keeps the run count too.
        runs = re.search(r"put on a CPU (\d+) times", bullet)
        if runs:
            self.assertIn(f"scan task TASK0 was put on a CPU {runs.group(1)} times under load", log)
        late, scans = re.search(r"(\d+) of (\d+) scans finished late", bullet).groups()
        self.assertIn(f"under the hog: late scans: {late} of {scans} (the runtime's own scan counter", log)
        lo, hi, a, b = re.search(r"between (\d+) and (\d+), inside its (\d+) to (\d+) limits", bullet).groups()
        self.assertIn(f"PASS under the hog: level stayed in {a}..{b} ({lo}..{hi})", log)

    def test_other_qnx_ports_are_credited_in_the_readme_and_the_description(self):
        readme = (REPO / "README.md").read_text()
        for text in (readme, self.desc):
            self.assertIn("## Other OpenPLC work on QNX", text)
            for who in ("Zen-cronic", "tsang326", "What this entry adds"):
                self.assertIn(who, text)
            # Credit, not a race: no claim to be the first or the only port.
            self.assertIsNone(re.search(r"\b(first|only) (port|OpenPLC)", text, re.I))
        for link in ("openplc-runtime/pull/288", "openplc-runtime/pull/293", "openplc-runtime/issues/287",
                     "build-files/pull/357", "github.com/tsang326/openplc-qnx"):
            self.assertIn(link, readme)

    def test_description_carries_the_prototype_line_and_the_upstream_url(self):
        self.assertIn("Educational prototype, not for controlling real machinery.", self.desc)
        self.assertIn("https://github.com/Autonomy-Logic/openplc-runtime", self.fields["Links"])
        self.assertTrue(self.fields["Built with"].startswith("qnx"))

    def test_test_counts_match_the_readme(self):
        readme = (REPO / "README.md").read_text()
        for count in re.findall(r"\b(\d+ of \d+)\b", self.desc):
            self.assertIn(count, readme, count)

    def test_linux_baseline_sits_on_one_line(self):
        # Line-based checks (and a reader skimming the raw file) need the Linux count
        # and its denominator together; a soft wrap between them hid it once.
        # Juri round 7: the form text gives the baseline as failures shared with Linux; both
        # numbers are derived from the two T2 summary rows, so a rerun that changes them fails here.
        line = re.compile(r"(\d+) of the (\d+) pytest failures also fail on Linux at the same upstream commit")
        hits = [m for row in self.desc.splitlines() if (m := line.search(row))]
        self.assertEqual(len(hits), 1)
        shared, failed = map(int, hits[0].groups())
        rows = {}
        for os_ in ("qnx", "linux"):
            t2 = (REPO / "results" / os_ / "T2.md").read_text()
            rows[os_] = tuple(map(int, re.search(r"\| (\d+)/(\d+) \|\s*$", next(
                l for l in t2.splitlines() if l.startswith("| **all**"))).groups()))
        (q_pass, total), (l_pass, l_total) = rows["qnx"], rows["linux"]
        self.assertEqual(total, l_total)
        self.assertEqual(failed, total - q_pass)
        self.assertEqual(shared, total - l_pass)

    def test_every_repo_path_it_names_exists(self):
        named = set(re.findall(r"`((?:plugins|patches|port|aports|results|scripts|docs)/[^`\s]*)`", self.text))
        self.assertTrue(named)
        for path in named:
            self.assertTrue(glob.glob(str(REPO / path)), path)



class VideoLink(unittest.TestCase):
    """README, form text and deck slide 1 name one video, with the length of the uploaded file (video/TERBIT.json)."""

    def test_uploaded_video_record_matches_its_render(self):
        # TERBIT.json names the uploaded file; once its sha256 is the latest render's, the lengths must agree
        import json
        up = json.loads((REPO / "video" / "TERBIT.json").read_text())
        jana = json.loads((REPO / "video" / "JANA.json").read_text())
        self.assertRegex(up["youtube"], r"^[A-Za-z0-9_-]{11}$")
        if up["sha256_mp4"] == jana["sha256_mp4"]:
            self.assertEqual(round(up["tempoh_video"]), round(jana["ukur"]["tempoh_video"]))

    def test_one_video_link_and_its_length_everywhere(self):
        import json
        up = json.loads((REPO / "video" / "TERBIT.json").read_text())
        seconds = round(up["tempoh_video"])
        sources = {
            "README.md": (REPO / "README.md").read_text(),
            "HANTAR.md": (REPO / "docs" / "hantar" / "HANTAR.md").read_text(),
            "deck": (REPO / "deck" / "kandungan.json").read_text(),
        }
        ids = set()
        for name, text in sources.items():
            found = set(re.findall(r"youtu\.be/([A-Za-z0-9_-]{11})", text))
            self.assertEqual(len(found), 1, name)
            ids |= found
            self.assertIn(f"Video ({seconds} s", text, name)
        self.assertEqual(ids, {up["youtube"]})
        head = "\n".join(sources["README.md"].splitlines()[:25])
        self.assertIn(f"youtu.be/{ids.pop()}", head)


class YouTubeDescription(unittest.TestCase):
    """docs/hantar/youtube-description.txt: pasted as-is into the YouTube upload form."""

    @classmethod
    def setUpClass(cls):
        cls.text = (REPO / "docs" / "hantar" / "youtube-description.txt").read_text()

    def test_fits_youtube_limits(self):
        # YouTube allows 5,000 characters and refuses angle brackets in a description.
        self.assertLessEqual(len(self.text), 5000)
        self.assertNotRegex(self.text, r"[<>]")

    def test_names_the_repository_notice_and_trademarks(self):
        for needed in ("https://github.com/aimanmalib/openplc-qnx", "https://github.com/Autonomy-Logic/openplc-runtime",
                       "QNX Global Hackathon", "Educational prototype, not for controlling real machinery.",
                       "OpenPLC is a project of Autonomy Logic.", "QNX is a trademark of BlackBerry Limited."):
            self.assertIn(needed, self.text)

    def test_has_no_timing_figures(self):
        # PRD M1: no QNX timing or performance numbers in public material.
        self.assertNotRegex(self.text, r"\d\s*(?:ms|µs|us|ns|Hz|%)\b")

    def test_patch_count_matches_the_video_captions(self):
        # The description summarises the video, so it names the same number of patches the narration says.
        pattern = r"\b([a-z]+)\s+(?:(?:small|port)\s+)?patches\b"
        captions = (REPO / "docs" / "hantar" / "sari-kata.srt").read_text().lower()
        spoken = re.findall(pattern, captions)
        written = re.findall(pattern, self.text.lower())
        self.assertTrue(spoken, "the captions name no patch count")
        self.assertTrue(written, "the description names no patch count")
        self.assertEqual(set(written), set(spoken))

class Sheet(unittest.TestCase):
    def test_fields_split_and_description_is_between_markers(self):
        title, items = hh.fields(SAMPLE)
        self.assertEqual(title, "Title <x>")
        d = dict(items)
        self.assertEqual(d[hh.DESCRIPTION], "## Inspiration\n\nOne two three.")
        self.assertEqual(d["Built with"], "qnx")

    def test_render_escapes_and_has_copy_buttons_except_notes(self):
        page = hh.render(SAMPLE)
        self.assertIn("Title &lt;x&gt;", page)
        self.assertIn("Short &amp; sweet.", page)
        self.assertEqual(page.count("data-copy="), 3)
        self.assertIn("4 words", page)  # the gate drops markup: "##" is not a word
        self.assertIn("14 characters", page)

    def test_missing_or_reversed_markers_fail(self):
        swapped = SAMPLE.replace(hh.START, "@@").replace(hh.END, hh.START).replace("@@", hh.END)
        for bad in (SAMPLE.replace(hh.START, ""), swapped):
            with self.assertRaises(hh.SheetError):
                hh.fields(bad)

    def test_text_before_first_field_fails(self):
        with self.assertRaises(hh.SheetError):
            hh.fields("# T\nstray\n## About the project\n" + hh.START + "\n" + hh.END + "\n")

    def test_check_mode(self):
        with tempfile.TemporaryDirectory() as d:
            src, out = Path(d) / "H.md", Path(d) / "o.html"
            src.write_text(SAMPLE)
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(hh.main(["--check", "--source", str(src), str(out)]), 1)
                self.assertEqual(hh.main(["--source", str(src), str(out)]), 0)
                self.assertEqual(hh.main(["--check", "--source", str(src), str(out)]), 0)
                src.write_text(SAMPLE.replace("qnx\n", "qnx, c\n"))
                self.assertEqual(hh.main(["--check", "--source", str(src), str(out)]), 1)


if __name__ == "__main__":
    unittest.main()
