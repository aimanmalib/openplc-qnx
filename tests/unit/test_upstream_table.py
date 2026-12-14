"""Every port patch names its upstream report, and the README and submission text carry the same links.

The patch's own `Upstream:` trailer is the source; the README patch table and the HANTAR upstream
text must agree with it, so a renumbered or missing report fails here instead of in front of a judge.
"""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
REPO = "https://github.com/Autonomy-Logic/openplc-runtime/"
TRAILER = re.compile(r"^Upstream: (" + re.escape(REPO) + r"(issues|pull)/(\d+))$", re.M)
# A patch whose issue waits for the owner's go-ahead points at the upstream code line instead
# (ADR 0062). Its README row must then say so.
PENDING = re.compile(r"^Upstream: " + re.escape(REPO) + r"blob/v[\d.]+/\S+#L\d+ \(issue not opened yet\)$", re.M)


def reported(paths):
    return [p for p in paths if TRAILER.search(message(p))]


def patches():
    return sorted((ROOT / "patches").rglob("[0-9][0-9][0-9][0-9]-*.patch"))


def message(path):
    """The commit message part of a format-patch file (before the diffstat separator)."""
    text = path.read_text()
    return text.split("\n---\n", 1)[0]


class UpstreamTrailers(unittest.TestCase):
    def test_every_patch_has_one_upstream_line(self):
        self.assertTrue(patches())
        for p in patches():
            found = TRAILER.findall(message(p)) + PENDING.findall(message(p))
            self.assertEqual(len(found), 1, p.name)

    def test_reports_are_distinct(self):
        urls = [TRAILER.search(message(p)).group(1) for p in reported(patches())]
        self.assertEqual(len(urls), len(set(urls)), urls)


class UpstreamLinksInDocs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.readme = (ROOT / "README.md").read_text()
        cls.hantar = (ROOT / "docs/hantar/HANTAR.md").read_text()

    def test_readme_patch_row_links_its_report(self):
        rows = {m.group(1): m.group(0) for m in re.finditer(r"^\| (\d{4}) .*\|$", self.readme, re.M)}
        for p in patches():
            num = p.name[:4]
            if PENDING.search(message(p)):
                self.assertIn(num, rows, num)
                self.assertTrue(rows[num].endswith("| not opened yet |"), num)
                continue
            url = TRAILER.search(message(p)).group(1)
            if num in rows:
                self.assertIn(url, rows[num], num)
            else:  # patches outside the main table (v4.4.0 only) are linked in the prose
                self.assertIn(url, self.readme, num)

    def test_hantar_names_every_report_number(self):
        issues = sorted(int(TRAILER.search(message(p)).group(3)) for p in reported(patches())
                        if TRAILER.search(message(p)).group(2) == "issues")
        pulls = [TRAILER.search(message(p)).group(3) for p in reported(patches())
                 if TRAILER.search(message(p)).group(2) == "pull"]
        self.assertEqual(issues, list(range(issues[0], issues[-1] + 1)), "issues are one block")
        self.assertIn(f"#{issues[0]} to #{issues[-1]}", self.hantar)
        for n in pulls:
            self.assertIn(f"#{n}", self.hantar)


if __name__ == "__main__":
    unittest.main()
