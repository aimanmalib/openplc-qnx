# SPDX-License-Identifier: GPL-3.0-only
"""README and EVIDENCE.md point at files that exist, and at lines those files have (slice P20)."""
import importlib.util
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
REF = re.compile(r"`((?:results|port|docs|scripts|patches|plugins|aports|codelab|demo)/[^`:\s]+)(?::(\d+))?`")
SHORT = re.compile(r"`:(\d+)`")
LOCAL_LINK = re.compile(r'(?:\]\(|src=")((?!https?:|#)[^)"#\s]+)')


def references(text):
    """(path, line or None) for every `path` / `path:line` / later `:line` in a table row."""
    refs = []
    for row in text.splitlines():
        last = None
        for m in REF.finditer(row):
            last = m.group(1)
            refs.append((last, int(m.group(2)) if m.group(2) else None))
        if last:
            refs += [(last, int(n)) for n in SHORT.findall(row)]
    return refs


def load_gif():
    spec = importlib.util.spec_from_file_location("tank_gif", REPO / "scripts" / "tank-gif.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class EvidenceTest(unittest.TestCase):
    def test_every_reference_exists_and_line_is_in_range(self):
        refs = references((REPO / "EVIDENCE.md").read_text())
        self.assertGreater(len(refs), 20)
        for path, line in refs:
            target = REPO / path
            if "*" in path:
                self.assertTrue(list(REPO.glob(path)), path)
                continue
            self.assertTrue(target.exists(), path)
            if line is not None:
                self.assertLessEqual(line, len(target.read_text().splitlines()), f"{path}:{line}")

    def test_reference_parser_reads_short_lines(self):
        refs = references("| x | `results/qnx/a.log:3`, `:9` |")
        self.assertEqual(refs, [("results/qnx/a.log", 3), ("results/qnx/a.log", 9)])

    def test_readme_local_links_exist(self):
        text = (REPO / "README.md").read_text()
        links = LOCAL_LINK.findall(text)
        self.assertIn("docs/img/tank-on-qnx.gif", links)
        for link in links:
            self.assertTrue((REPO / link).exists(), link)

    def test_readme_gif_is_under_five_megabytes(self):
        self.assertLess((REPO / "docs/img/tank-on-qnx.gif").stat().st_size, 5_000_000)


class TankGifTest(unittest.TestCase):
    def test_two_pass_palette_commands(self):
        gif = load_gif()
        first, second = gif.ffmpeg_cmds("/w", 4.0, 960, "/w/p.png", "/o/t.gif")
        self.assertIn("palettegen=stats_mode=diff", " ".join(first))
        self.assertEqual(first[-1], "/w/p.png")
        self.assertIn("-framerate", second)
        self.assertEqual(second[second.index("-framerate") + 1], "4")
        self.assertEqual(second[-1], "/o/t.gif")
        self.assertIn("scale=960:-1", " ".join(second))

    def test_defaults_cover_one_pump_cycle(self):
        args = load_gif().parse(["http://x", "o.gif"])
        self.assertGreaterEqual(args.seconds, 20)
        self.assertLessEqual(args.max_mb, 5)


if __name__ == "__main__":
    unittest.main()
