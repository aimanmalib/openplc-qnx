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

    def test_cited_pass_lines_share_a_word_with_their_row(self):
        """A cited `PASS …` log line names what the row claims (PL-58: range checks pass on a wrong line)."""
        word = re.compile(r"[a-z][a-z0-9_]{4,}")
        checked = 0
        for row in (REPO / "EVIDENCE.md").read_text().splitlines():
            claims = set(word.findall(row.lower()))
            for path, line in references(row):
                if line is None or "*" in path or not path.startswith("results/"):
                    continue
                text = (REPO / path).read_text().splitlines()[line - 1]
                if text.startswith("PASS "):
                    checked += 1
                    self.assertTrue(set(word.findall(text.lower())) & claims, f"{path}:{line} {text}")
        self.assertGreater(checked, 0)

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


def section(text, title):
    """Body of the README section `## title`, up to the next `## ` heading."""
    m = re.search(rf"^## {re.escape(title)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else None


class ReadmeIndexTest(unittest.TestCase):
    """Slice G1: evidence index, Reproduce and Adopt sections; judges' rows link to the index."""

    @classmethod
    def setUpClass(cls):
        cls.readme = (REPO / "README.md").read_text()

    def test_three_sections_exist(self):
        for title in ("Evidence index", "Reproduce", "Adopt"):
            self.assertIsNotNone(section(self.readme, title), title)

    def test_every_target_log_in_the_index_starts_with_qnx_uname(self):
        body = section(self.readme, "Evidence index")
        logs = sorted({p for p in re.findall(r"\]\((results/qnx/[^)]+)\)", body)})
        self.assertGreaterEqual(len(logs), 8)
        for path in logs:
            head = "\n".join((REPO / path).read_text().splitlines()[:6])
            self.assertRegex(head, r"QNX \S+ 8\.0\.0 .* x86_64", path)

    def test_every_judging_row_links_to_an_index_row(self):
        anchors = set(re.findall(r'<a name="(e\d+)"></a>', section(self.readme, "Evidence index")))
        rows = [r for r in section(self.readme, "For judges").splitlines()
                if r.startswith("| ") and not r.startswith(("| Criterion", "|---"))]
        self.assertGreaterEqual(len(rows), 6)
        for row in rows:
            links = re.findall(r"\]\(#(e\d+)\)", row)
            self.assertTrue(links, row[:40])
            self.assertLessEqual(set(links), anchors, row[:40])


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
