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


def png_size(path):
    head = path.read_bytes()[:24]
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


class CaseRows(unittest.TestCase):
    LOG = "x\nCASE\tkill it\trefused\tEPERM\tSIGKILL to a\nCASE\tread it\trefused\tEACCES\topen b\n\nCASE\tlater\trefused\tEPERM\tc\n"

    def test_first_block_up_to_the_blank_line(self):
        self.assertEqual(gallery.case_rows(self.LOG, "^CASE\t"),
                         [("kill it", "EPERM", "SIGKILL to a"), ("read it", "EACCES", "open b")])

    def test_an_attack_that_was_not_refused_fails_the_build(self):
        with self.assertRaises(gallery.GalleryError):
            gallery.case_rows("CASE\tkill it\tallowed\t-\tSIGKILL to a\n", "^CASE\t")


class DevpostSet(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = gallery.load()
        cls.dp = cls.cfg["devpost"]
        cls.cards = gallery.devpost_cards(cls.cfg)
        cls.out = ROOT / cls.dp["out"]

    def test_eight_images_at_three_by_two_are_committed(self):
        w, h = self.dp["size"]
        self.assertEqual(w * 2, h * 3)
        self.assertEqual(len(self.cards), 8)
        for card in self.cards:
            self.assertEqual(png_size(self.out / ("%s.png" % card["id"])), (w, h), card["id"])

    def test_captions_fit_the_form(self):
        for card in self.cards:
            self.assertLessEqual(len(card["caption"]), self.dp["caption_max"], card["id"])

    def test_a_caption_over_the_limit_fails(self):
        cfg = json.loads(json.dumps(self.cfg))
        cfg["devpost"]["cards"][0]["caption"] = "x" * (self.dp["caption_max"] + 1)
        with self.assertRaises(gallery.GalleryError):
            gallery.devpost_cards(cfg)

    def test_use_takes_the_named_card_and_keeps_its_own_id(self):
        entry = next(e for e in self.dp["cards"] if "use" in e)
        card = next(c for c in self.cards if c["id"] == entry["id"])
        base = next(c for c in self.cfg["cards"] if c["id"] == entry["use"])
        self.assertEqual(card["kind"], base["kind"])

    def test_readme_is_current(self):
        self.assertEqual((self.out / "README.md").read_text(encoding="utf-8"), gallery.devpost_readme(self.cfg),
                         "run scripts/gallery.py after editing deck/gallery.json")

    def test_cards_build_without_timing_figures(self):
        for card in self.cards:
            page = gallery.card_html(card, self.cfg, self.dp["size"])
            self.assertNotRegex(page, r"https?://", card["id"])
            if card["kind"] == "terminal":
                self.assertNotRegex(gallery.body_terminal(card), r"\b\d+(\.\d+)?\s?(ms|us|µs|s)\b", card["id"])

    def test_attack_card_count_is_the_log_count(self):
        for card in (c for c in self.cards if c["kind"] == "cases"):
            rows = gallery.case_rows((ROOT / card["log"]).read_text(encoding="utf-8"), card["after"])
            self.assertIn("The %d attacks" % len(rows), card["caption"])


class SocialCard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = gallery.load()
        cls.sc = cls.cfg["social"]

    def test_one_image_at_two_by_one_is_committed(self):
        w, h = self.sc["size"]
        self.assertEqual(w, h * 2)
        self.assertEqual(png_size(ROOT / self.sc["out"] / ("%s.png" % self.sc["id"])), (w, h))

    def test_readme_is_current(self):
        self.assertEqual((ROOT / self.sc["out"] / "README.md").read_text(encoding="utf-8"), gallery.social_readme(self.cfg),
                         "run scripts/gallery.py after editing deck/gallery.json")

    def test_every_number_on_the_card_is_a_checked_fact(self):
        for fact in self.sc["facts"]:
            if re.search(r"\d", fact["text"].replace("/dev/openplc", "")):
                self.assertIn("log", fact, fact["text"])

    def test_a_fact_that_is_not_in_its_log_fails(self):
        cfg = json.loads(json.dumps(self.cfg))
        fact = next(f for f in cfg["social"]["facts"] if "log" in f)
        fact["match"] = "^result: 99 of 99"
        with self.assertRaises(gallery.GalleryError):
            gallery.social_html(cfg)

    def test_crop_is_inside_the_image(self):
        x, y, w, h = self.sc["crop"]
        iw, ih = png_size(ROOT / self.sc["image"])
        self.assertLessEqual(x + w, iw)
        self.assertLessEqual(y + h, ih)

    def test_page_has_no_links_or_timing_figures(self):
        page = gallery.social_html(self.cfg)
        text = re.sub(r"<style>.*?</style>|data:[^\"]+", "", page, flags=re.S)
        self.assertNotRegex(text, r"https?://")
        self.assertNotRegex(text, r"\b\d+(\.\d+)?\s?(ms|us|µs)\b")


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

    def test_last_slide_is_whats_next_and_its_steps_come_from_the_readme(self):
        k = json.loads((ROOT / "deck" / "kandungan.json").read_text(encoding="utf-8"))
        last = k["slaid"][-1]
        self.assertEqual((last.get("jenis"), last["tajuk"]), ("seterusnya", "What's next"))
        self.assertGreaterEqual(len(last["langkah"]), 3)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        for step in last["langkah"]:
            self.assertTrue(step["nama"] and step["buka"])
            for ref in re.findall(r"[\w-]+/[\w-]+#\d+", step["buka"]):
                self.assertIn(ref, readme)

    def test_slide_images_exist(self):
        k = json.loads((ROOT / "deck" / "kandungan.json").read_text(encoding="utf-8"))
        for s in k["slaid"]:
            if s.get("gambar"):
                self.assertTrue((ROOT / "deck" / s["gambar"]).resolve().is_file(), s["gambar"])


if __name__ == "__main__":
    unittest.main()
