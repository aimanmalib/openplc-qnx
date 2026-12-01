# SPDX-License-Identifier: GPL-3.0-only
"""docs/hantar/HANTAR.md (the form text), NOTA-PEMILIK.md and scripts/hantar-html.py (the owner's copy sheet)."""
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
NOTA = REPO / "docs" / "hantar" / "NOTA-PEMILIK.md"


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
        for h in ("Inspiration", "What it does", "How I built it", "Evidence of QNX use", "Challenges I ran into",
                  "What I learned", "What's next", "Limitations", "Use of AI tools"):
            self.assertIn(h, headings)
        for c in ("Technological Implementation", "Design", "Potential Impact", "Innovation & AI Creativity"):
            self.assertIn(f"**{c}.**", self.desc)

    def test_description_carries_the_prototype_line_and_the_upstream_url(self):
        self.assertIn("Educational prototype, not for controlling real machinery.", self.desc)
        self.assertIn("https://github.com/Autonomy-Logic/openplc-runtime", self.fields["Links"])
        self.assertTrue(self.fields["Built with"].startswith("qnx"))

    def test_test_counts_match_the_readme(self):
        readme = (REPO / "README.md").read_text()
        for count in re.findall(r"\b(\d+ of \d+)\b", self.desc):
            self.assertIn(count, readme, count)

    def test_every_repo_path_it_names_exists(self):
        named = set(re.findall(r"`((?:plugins|patches|port|aports|results|scripts|docs)/[^`\s]*)`", self.text))
        self.assertTrue(named)
        for path in named:
            self.assertTrue(glob.glob(str(REPO / path)), path)


class OwnerNote(unittest.TestCase):
    def test_ten_questions(self):
        self.assertEqual(len(re.findall(r"^## \d+\. ", NOTA.read_text(), re.M)), 10)

    def test_files_it_names_exist(self):
        for path in re.findall(r"`((?:docs|results|patches)/[^`\s…]*)`", NOTA.read_text()):
            self.assertTrue(glob.glob(str(REPO / path)), path)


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
        self.assertIn("5 words", page)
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
