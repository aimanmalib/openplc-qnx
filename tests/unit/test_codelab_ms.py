# SPDX-License-Identifier: GPL-3.0-only
"""The Malay codelab runs exactly the commands of the English one, which T5 tests (ADR 0021)."""
import html
import importlib.util
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
EN = REPO / "codelab" / "en" / "run-openplc-on-qnx.md"
MS = REPO / "codelab" / "ms" / "run-openplc-on-qnx.md"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ch = load("codelab_html_for_ms", "codelab-html.py")


def code_blocks(path):
    _meta, _title, steps = ch.parse(path.read_text())
    return [value for step in steps for kind, value in step["blocks"] if kind == "code"]


class MalayCodelab(unittest.TestCase):

    def test_code_blocks_match_english(self):
        self.assertEqual(code_blocks(MS), code_blocks(EN))

    def test_steps_and_durations_match_english(self):
        en, ms = ch.parse(EN.read_text())[2], ch.parse(MS.read_text())[2]
        self.assertEqual([s["seconds"] for s in ms], [s["seconds"] for s in en])

    def test_every_see_section_is_translated(self):
        site = __import__("json").loads((REPO / "codelab" / "site" / "site.json").read_text())
        def count(path, lang):
            heading = site["labels"][lang]["see_heading"]
            return sum(1 for s in ch.parse(path.read_text())[2]
                       for kind, value in s["blocks"] if kind == "h3" and value == heading)
        self.assertGreater(count(EN, "en"), 0)
        self.assertEqual(count(MS, "ms"), count(EN, "en"))

    def test_title_and_disclaimer(self):
        _meta, title, _steps = ch.parse(MS.read_text())
        self.assertEqual(title, "Jalankan PLC sumber terbuka atas QNX 8.0 (tanpa perkakasan)")
        self.assertIn("bukan untuk mengawal jentera sebenar", MS.read_text())

    def test_term_table_exists(self):
        table = (REPO / "codelab" / "ms" / "ISTILAH.md").read_text()
        self.assertGreaterEqual(len(re.findall(r"^\| [a-z]", table, re.M)), 10)

    def test_pages_link_each_other(self):
        en = (REPO / "docs" / "codelab" / "en" / "index.html").read_text()
        ms = (REPO / "docs" / "codelab" / "ms" / "index.html").read_text()
        index = (REPO / "docs" / "index.html").read_text()
        self.assertIn('href="../ms/index.html" hreflang="ms"', en)
        self.assertIn('href="../en/index.html" hreflang="en"', ms)
        self.assertIn('<html lang="ms">', ms)
        self.assertIn('href="codelab/ms/index.html"', index)
        self.assertIn("Dibina untuk QNX Global Hackathon 2026.", ms)
        self.assertIn('src="../en/img/tank-on-qnx.png"', ms)
        self.assertNotIn("t5:", ms)


class Italic(unittest.TestCase):

    def test_single_star_is_italic_double_is_bold(self):
        self.assertEqual(ch.inline("a *thread* b"), "a <em>thread</em> b")
        self.assertEqual(ch.inline("**bold**"), "<strong>bold</strong>")
        self.assertEqual(ch.inline("*watchdog*nya"), "<em>watchdog</em>nya")

    def test_star_inside_code_untouched(self):
        self.assertEqual(ch.inline("`a *b* c`"), "<code>" + html.escape("a *b* c", quote=False) + "</code>")

    def test_lone_star_stays_text(self):
        self.assertEqual(ch.inline("2 * 3"), "2 * 3")


if __name__ == "__main__":
    unittest.main()
