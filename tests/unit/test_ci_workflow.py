# SPDX-License-Identifier: GPL-3.0-only
"""The public CI workflow stays host-only: no target software, no lab, no secrets."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CI = ROOT / ".github" / "workflows" / "ci.yml"


class CiWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.text = CI.read_text(encoding="utf-8")

    def test_runs_the_host_checks(self):
        for needle in ("unittest discover -s tests/unit", "shellcheck -S error",
                       "scripts/fetch-upstream.sh", "scripts/apply-patches.sh",
                       "tests/host/log-stall.sh", "UPSTREAM_FILE: patches/v4.4.0.upstream",
                       "UPSTREAM_FILE: patches/v4.4.1.upstream"):
            self.assertIn(needle, self.text)

    def test_triggers_and_read_only_token(self):
        self.assertRegex(self.text, r"(?m)^on:\n  push:\n  pull_request:")
        self.assertRegex(self.text, r"(?m)^permissions:\n  contents: read$")
        self.assertRegex(self.text, r"(?m)^\s+runs-on: ubuntu-24\.04$")

    def test_no_secrets_and_no_target_or_lab(self):
        self.assertNotRegex(self.text, r"secrets\.")
        self.assertNotRegex(self.text.lower(),
                            r"qnx\.com|myqnx|qsti|qnxsdp|\bqcc\b|\.ifs\b|vmdk|\bssh\b")

    def test_actions_pinned_by_full_sha(self):
        uses = re.findall(r"uses:\s*(\S+)", self.text)
        self.assertTrue(uses)
        for ref in uses:
            self.assertRegex(ref, r"@[0-9a-f]{40}$", ref)

    def test_readme_shows_the_status_badge(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        head = "\n".join(readme.splitlines()[:25])
        self.assertIn("actions/workflows/ci.yml/badge.svg", head)


if __name__ == "__main__":
    unittest.main()
