# SPDX-License-Identifier: GPL-3.0-only
"""The psutil fixes offered to qnx-ports/psutil (docs/upstream/psutil/) and the before/after logs
that scripts/qnx-psutil-upstream.sh writes on the QNX target."""
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PATCH_DIR = REPO / "docs" / "upstream" / "psutil"
LOGS = REPO / "results" / "qnx"
NOREPLY = "84276911+aimanmalib@users.noreply.github.com"


class PatchTest(unittest.TestCase):
    def setUp(self):
        self.patches = sorted(PATCH_DIR.glob("*.patch"))

    def test_one_patch_for_the_upstream_tree(self):
        self.assertEqual(len(self.patches), 1, self.patches)

    def test_patch_changes_only_the_qnx_files(self):
        files = re.findall(r"^diff --git a/(\S+) ", self.patches[0].read_text(), re.M)
        self.assertEqual(sorted(files), ["psutil/_psqnx.py", "psutil/arch/qnx/proc.c"])

    def test_patch_author_is_the_noreply_address(self):
        self.assertIn(f"<{NOREPLY}>", self.patches[0].read_text().splitlines()[1])

    def test_patch_names_no_entry_repo(self):
        text = self.patches[0].read_text().lower()
        for word in ("openplc-qnx", "hackathon", "devpost"):
            self.assertNotIn(word, text)


class LogTest(unittest.TestCase):
    def setUp(self):
        self.before = (LOGS / "psutil-upstream-sebelum.log").read_text()
        self.after = (LOGS / "psutil-upstream-selepas.log").read_text()

    def test_logs_start_with_the_qnx_header(self):
        for log in (self.before, self.after):
            self.assertRegex(log.splitlines()[0], r"^# uname -a: QNX ")

    def test_both_logs_test_the_same_upstream_commit(self):
        sha = re.compile(r"^# psutil: qnx-ports/psutil ([0-9a-f]{40}) ", re.M)
        self.assertEqual(sha.search(self.before).group(1), sha.search(self.after).group(1))

    def test_after_log_names_the_patch_in_this_repo(self):
        for name in re.findall(r"^# patch: (\S+)$", self.after, re.M):
            self.assertTrue((REPO / name).is_file(), name)

    def test_upstream_fails_and_the_patch_fixes_every_check(self):
        row = re.compile(r"^(PASS|FAIL) (.+?)(?: -- .*)?$", re.M)
        before = {name: v for v, name in row.findall(self.before)}
        after = {name: v for v, name in row.findall(self.after)}
        self.assertEqual(set(before), set(after))
        self.assertIn("FAIL", before.values())
        self.assertEqual(set(after.values()), {"PASS"})
        self.assertRegex(self.after, r"(?m)^# \d+ PASS / 0 FAIL$")

    def test_logs_name_no_host_path(self):
        for log in (self.before, self.after):
            self.assertNotIn("/home/", log)


if __name__ == "__main__":
    unittest.main()
