# SPDX-License-Identifier: GPL-3.0-only
"""scripts/gallery.py and the committed deck: every gallery line comes from a committed log, the gallery
README matches deck/gallery.json, and docs/deck.pdf is the PDF that deck/JANA.json describes."""
import hashlib
import importlib.util
import json
import re
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("gallery", ROOT / "scripts" / "gallery.py")
gallery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gallery)


class PickLines(unittest.TestCase):
    LOG = "head\n== step 6\na\nb\nc\nd\n"

    def test_marks_a_gap_between_lines_that_are_not_next_to_each_other(self):
        self.assertEqual(gallery.pick_lines(self.LOG, "^== step 6", ["^a$", "^b$", "^d$"]), ["a", "b", None, "d"])

    def test_missing_line_fails(self):
        with self.assertRaises(gallery.GalleryError):
            gallery.pick_lines(self.LOG, "^== step 6", ["^a$", "^zzz$"])

    def test_missing_marker_fails(self):
        with self.assertRaises(gallery.GalleryError):
            gallery.pick_lines(self.LOG, "^== step 9", ["^a$"])

    def test_lines_before_the_marker_are_not_picked(self):
        with self.assertRaises(gallery.GalleryError):
            gallery.pick_lines(self.LOG, "^== step 6", ["^head$"])


class StatusRows(unittest.TestCase):
    def test_reads_feature_and_state_and_skips_header(self):
        md = "| Feature | State | Why |\n|---|---|---|\n| A thing | enabled | x |\n| B | disabled | y |\n"
        self.assertEqual(gallery.status_rows(md), [("A thing", "enabled"), ("B", "disabled")])

    def test_committed_status_table_has_rows(self):
        rows = gallery.status_rows((ROOT / "results" / "status-port.md").read_text(encoding="utf-8"))
        self.assertTrue(all(state for _, state in rows))


class CommittedGallery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = gallery.load()
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.rc = gallery.main(["--html-only", cls.tmp.name])

    def test_every_card_builds_from_committed_files(self):
        self.assertEqual(self.rc, 0)
        for card in self.cfg["cards"]:
            page = (Path(self.tmp.name) / ("%s.html" % card["id"])).read_text(encoding="utf-8")
            self.assertIn(self.cfg["footer"], page)
            self.assertNotRegex(page, r"https?://", "a card must not load anything from the network")

    def test_at_least_five_images_are_committed(self):
        self.assertGreaterEqual(len(self.cfg["cards"]), 5)
        for card in self.cfg["cards"]:
            self.assertTrue((gallery.OUT / ("%s.png" % card["id"])).is_file(), card["id"])

    def test_gallery_readme_is_current(self):
        self.assertEqual((gallery.OUT / "README.md").read_text(encoding="utf-8"), gallery.readme(self.cfg),
                         "run scripts/gallery.py after editing deck/gallery.json")

    def test_no_timing_figures_on_terminal_cards(self):
        for card in self.cfg["cards"]:
            if card["kind"] == "terminal":
                page = gallery.body_terminal(card)
                self.assertNotRegex(page, r"\b\d+(\.\d+)?\s?(ms|us|µs|s)\b", card["id"])
                self.assertNotIn("cycles=", page)


class CommittedDeck(unittest.TestCase):
    def test_pdf_is_the_one_jana_describes(self):
        jana = json.loads((ROOT / "deck" / "JANA.json").read_text(encoding="utf-8"))
        pdf = (ROOT / jana["pdf"]).read_bytes()
        self.assertEqual(hashlib.sha256(pdf).hexdigest(), jana["sha256_pdf"])
        kand = (ROOT / jana["kandungan"]["fail"]).read_bytes()
        self.assertEqual(hashlib.sha256(kand).hexdigest(), jana["kandungan"]["sha256"],
                         "deck/kandungan.json changed: run the deck engine again")

    def test_slides_name_the_four_judging_criteria_and_the_prototype_line(self):
        k = json.loads((ROOT / "deck" / "kandungan.json").read_text(encoding="utf-8"))
        self.assertLessEqual(len(k["slaid"]), 12)
        criteria = {s.get("kriteria") for s in k["slaid"]}
        for name in ("Technological Implementation", "Design", "Potential Impact", "Innovation & AI Creativity"):
            self.assertIn(name, criteria)
        text = json.dumps(k)
        self.assertIn("not for controlling real machinery", text)
        self.assertIsNone(re.search(r"(?i)e-stop|emergency stop|production ready|unattended", text))

    def test_slide_images_exist(self):
        k = json.loads((ROOT / "deck" / "kandungan.json").read_text(encoding="utf-8"))
        for s in k["slaid"]:
            if s.get("gambar"):
                self.assertTrue((ROOT / "deck" / s["gambar"]).resolve().is_file(), s["gambar"])


if __name__ == "__main__":
    unittest.main()
