# SPDX-License-Identifier: GPL-3.0-only
"""docs/hantar/BORANG.md: each form answer fits its limit and matches HANTAR.md and the gallery."""
import json
import re
import unittest
from pathlib import Path

from tests.unit.test_gallery import gallery
from tests.unit.test_hantar import HANTAR, hh

REPO = Path(__file__).resolve().parents[2]
BORANG = REPO / "docs" / "hantar" / "BORANG.md"
GALLERY = REPO / "deck" / "gallery.json"
CAPTION_MAX = 119


def table_rows(text):
    """Every Markdown table row as a list of cells, header and divider rows dropped."""
    rows = []
    for line in text.splitlines():
        if not line.startswith("|") or set(line) <= set("|-: "):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells[0] in ("#", "Image"):
            continue
        rows.append(cells)
    return rows


def numbered(text):
    """{'1.1': (field, limit, answer), ...} from the step tables."""
    return {r[0]: tuple(r[1:4]) for r in table_rows(text) if re.fullmatch(r"\d\.\d+", r[0])}


def captions(text):
    return {r[0]: r[1] for r in table_rows(text) if r[0].endswith(".png")}


def code_block(text, title):
    m = re.search(r"### " + re.escape(title) + r".*?```text\n(.*?)```", text, re.S)
    return m.group(1) if m else None


class FormSheet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = BORANG.read_text()
        cls.rows = numbered(cls.text)
        _, items = hh.fields(HANTAR.read_text())
        cls.hantar = dict(items)

    def test_every_step_has_its_fields(self):
        for step, count in (("1", 3), ("2", 5), ("3", 18), ("4", 1)):
            got = [k for k in self.rows if k.startswith(step + ".")]
            self.assertEqual(len(got), count, step)

    def test_name_and_pitch_fit_and_match_the_form_text(self):
        name, pitch = self.rows["1.1"][2], self.rows["1.2"][2]
        self.assertLessEqual(len(name), 60)
        self.assertLessEqual(len(pitch), 200)
        self.assertEqual(name, self.hantar["Project name"].strip())
        self.assertEqual(pitch, self.hantar["Tagline"].strip())

    def test_built_with_fits_and_matches(self):
        tags = [t.strip() for t in self.rows["2.2"][2].split(",")]
        self.assertLessEqual(len(tags), 25)
        self.assertEqual(tags, [t.strip() for t in self.hantar["Built with"].strip().split(",")])

    def test_category_and_urls_are_the_ones_in_the_form_text(self):
        self.assertIn(self.rows["3.5"][2], self.hantar["Category"])
        links = self.hantar["Links"]
        for key in ("3.6", "3.9", "3.11"):
            self.assertIn(self.rows[key][2], links, key)
        for url in self.rows["2.3"][2].split(" · "):
            self.assertIn(url, links)

    def test_gallery_captions_fit_and_cover_every_picture(self):
        caps = captions(self.text)
        out = REPO / json.loads(GALLERY.read_text())["devpost"]["out"]
        pictures = sorted(p.name for p in out.glob("*.png"))
        self.assertEqual(sorted(caps), pictures)
        source = {c["id"] + ".png": c["caption"] for c in gallery.devpost_cards(gallery.load())}
        self.assertEqual(list(caps), list(source), "the form takes the images in the gallery's order")
        for name, cap in caps.items():
            self.assertLessEqual(len(cap), CAPTION_MAX, name)
            self.assertEqual(cap, source[name], name)

    def test_thumbnail_exists(self):
        self.assertTrue((REPO / self.rows["1.3"][2].strip("`")).is_file())

    def test_long_answers_name_files_that_exist_and_carry_no_timing(self):
        for title in ("Text A", "Text B"):
            body = code_block(self.text, title)
            self.assertIsNotNone(body, title)
            self.assertNotRegex(body, r"\d\s*(ms|µs|us|ns)\b")
            for path in re.findall(r"\b((?:plugins|port|scripts|patches)/\S+?)[\s,)]", body):
                hits = list(REPO.glob(path))
                self.assertTrue(hits, path)

    def test_every_field_has_an_answer(self):
        self.assertNotIn("Owner answers", self.text)
        choices = {"3.12": "Very likely", "3.13": "Significantly"}
        for key, want in choices.items():
            self.assertIn(want, self.rows[key][1], key)
            self.assertEqual(self.rows[key][2], want, key)
        for key in ("3.15", "3.16", "3.17", "4.1"):
            self.assertTrue(self.rows[key][2].startswith("Checked"), key)
        for key in ("3.15", "3.16", "3.17"):
            self.assertRegex(self.rows[key][2], r"Rules section \d", key)
        self.assertEqual(self.rows["3.14"][2].count(". "), 0, "3.14 is one sentence")

    def test_names_no_tool_vendor(self):
        self.assertNotRegex(self.text, r"\bAI\b|Claude|Anthropic|\bLLM\b|ChatGPT|Copilot")


if __name__ == "__main__":
    unittest.main()
