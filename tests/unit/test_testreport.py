# SPDX-License-Identifier: GPL-3.0-only
"""Tests for scripts/testreport.py (T1/T2 report generator) and the guards in scripts/linux-reference.sh."""
import importlib.util
import json
import os
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location("testreport", REPO / "scripts" / "testreport.py")
tr = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tr)

HEADER = {"title": "T", "platform": "p", "note": "", "env": {"uname": "Sys 1"},
          "upstream": "v0 abc", "repo": "def", "generated": "2026-01-01 00:00:00Z"}

T1_PASS = textwrap.dedent("""\

    === test_a ===
    a: case one
    all cases passed

    === test_b ===
    all cases passed

    host tests: all passed
    exit=0
    """)

T1_MIXED = textwrap.dedent("""\

    === test_a ===
      FAIL  first thing
      FAIL  second thing

    === test_b ===
      FAIL  test_b did not compile

    === test_c ===
    all cases passed

    === test_d ===

    host tests: 3 failed
    exit=1
    """)

JUNIT = textwrap.dedent("""\
    <?xml version="1.0" encoding="utf-8"?>
    <testsuites><testsuite name="pytest" tests="5">
      <testcase classname="tests.pytest.restapi.test_api.TestPing" name="test_ok" time="0.1"/>
      <testcase classname="tests.pytest.restapi.test_api" name="test_bad" time="0.1">
        <failure message="assert 1 == 2 | pipe">trace</failure></testcase>
      <testcase classname="tests.pytest.plugins.test_x" name="test_skip" time="0">
        <skipped type="pytest.skip" message="needs sibling checkout"/></testcase>
      <testcase classname="" name="tests.pytest.broken.test_mod" time="0">
        <error message="collection failure">ImportError</error></testcase>
      <testcase classname="tests.pytest.restapi.test_api" name="test_err" time="0">
        <error message="failed on setup with &quot;TypeError&quot;">x</error></testcase>
    </testsuite></testsuites>
    """)


class T1Test(unittest.TestCase):
    def test_all_pass(self):
        parsed = tr.parse_t1(T1_PASS)
        self.assertEqual([t["name"] for t in parsed["tests"]], ["test_a", "test_b"])
        self.assertTrue(all(t["ok"] for t in parsed["tests"]))
        self.assertEqual(parsed["exit"], 0)
        self.assertEqual(tr.t1_consistency(parsed), [])
        md = tr.render_t1(parsed, HEADER)
        self.assertIn("- Passed: 2", md)
        self.assertIn("- Failed: 0", md)

    def test_fail_lines_and_compile_failure(self):
        parsed = tr.parse_t1(T1_MIXED)
        by = {t["name"]: t for t in parsed["tests"]}
        self.assertEqual(by["test_a"]["notes"], ["first thing", "second thing"])
        self.assertFalse(by["test_b"]["ok"])
        self.assertTrue(by["test_c"]["ok"])

    def test_crash_without_fail_line_is_flagged(self):
        # test_d exited non-zero without printing FAIL: run.sh says 3, sections show 2.
        notes = tr.t1_consistency(tr.parse_t1(T1_MIXED))
        self.assertTrue(any("reported 3 failed but 2" in n for n in notes), notes)

    def test_missing_summary_is_flagged(self):
        notes = tr.t1_consistency(tr.parse_t1("=== test_a ===\nall cases passed\n"))
        self.assertTrue(any("no final summary" in n for n in notes), notes)


class T2Test(unittest.TestCase):
    def test_outcomes(self):
        cases = tr.parse_junit(JUNIT)
        self.assertEqual([c["outcome"] for c in cases],
                         ["passed", "failed", "skipped", "error", "error"])
        self.assertEqual(tr.count(cases)["error"], 2)

    def test_classname_to_file(self):
        self.assertEqual(tr.classname_to_file("tests.pytest.restapi.test_api.TestPing"),
                         "tests/pytest/restapi/test_api.py")
        self.assertEqual(tr.classname_to_file(""), "")

    def test_render_counts_and_escapes_pipes(self):
        md = tr.render_t2({"core": tr.parse_junit(JUNIT)}, HEADER)
        self.assertIn("| core | 5 | 1 | 1 | 2 | 1 | 1/4 |", md)
        self.assertIn("## Failures and errors (3)", md)
        self.assertIn("assert 1 == 2 \\| pipe", md)
        self.assertIn("| needs sibling checkout | 1 |", md)
        self.assertIn("`uname -a`: `Sys 1`", md)

    def test_long_message_truncated(self):
        self.assertEqual(len(tr.short("x" * 500)), tr.MSG_MAX)


class ExceptionsTest(unittest.TestCase):
    RULES = [
        {"match": "tests.pytest.restapi.test_api::test_bad", "class": "upstream baseline", "reason": "also on Linux"},
        {"match": "tests.pytest.restapi.test_api::test_e*", "class": "platform difference", "reason": "no /proc"},
        {"match": "tests.pytest.never::*", "class": "port gap", "reason": "slice P99"},
    ]

    def test_failures_explained_unexplained_and_stale(self):
        md = tr.render_t2({"core": tr.parse_junit(JUNIT)}, dict(HEADER, exceptions=self.RULES))
        self.assertIn("## Explained failures (2 of 3)", md)
        self.assertIn("| upstream baseline | also on Linux |", md)
        self.assertIn("| platform difference | no /proc |", md)
        self.assertIn("Unexplained failures: 1", md)
        self.assertIn("Rules that matched no failure in this run: 1", md)
        self.assertIn("- `tests.pytest.never::*`", md)
        self.assertIn("## Not failing in the Linux reference (1)", md)
        self.assertIn("- `tests.pytest.restapi.test_api::test_err` (platform difference)", md)

    def test_no_section_without_exceptions_file(self):
        self.assertNotIn("Explained failures", tr.render_t2({"core": tr.parse_junit(JUNIT)}, HEADER))

    def test_t1_program_names(self):
        rules = [{"match": "test_b", "class": "port gap", "reason": "r"}]
        md = tr.render_t1(tr.parse_t1(T1_MIXED), dict(HEADER, exceptions=rules))
        self.assertIn("| `test_b` | FAIL | port gap | r |", md)
        self.assertIn("Unexplained failures: 1\n- `test_a`", md)

    def test_bad_rules_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "x.json")
            for rule, word in (({"match": "a", "class": "bad", "reason": "r"}, "is not one of"),
                               ({"match": "a", "class": "port gap"}, "missing reason")):
                with open(path, "w", encoding="utf-8") as fh:
                    json.dump({"t2": [rule]}, fh)
                with self.assertRaises(ValueError) as cm:
                    tr.load_exceptions(path, "t2")
                self.assertIn(word, str(cm.exception))
                self.assertEqual(tr.load_exceptions(path, "t1"), [])


class CliTest(unittest.TestCase):
    def test_t2_missing_file_fails_cleanly(self):
        r = subprocess.run(
            ["python3", str(REPO / "scripts" / "testreport.py"), "t2", "--junit", "core=/nonexistent.xml",
             "--title", "t", "--platform", "p", "--upstream", "u", "--repo", "r"],
            capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 1)
        self.assertIn("cannot read", r.stderr)


class LinuxReferenceGuardTest(unittest.TestCase):
    """The driver must refuse before touching Docker when disk space is below the floor."""

    def test_refuses_when_disk_is_low(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            up = tmp / "up"
            up.mkdir()
            genv = dict(env, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@localhost", GIT_COMMITTER_NAME="t",
                        GIT_COMMITTER_EMAIL="t@localhost", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
            subprocess.run(["git", "init", "-q", str(up)], env=genv, check=True)
            subprocess.run(["git", "-C", str(up), "commit", "-q", "--allow-empty", "-m", "x"], env=genv, check=True)
            sha = subprocess.run(["git", "-C", str(up), "rev-parse", "HEAD"], env=genv, check=True,
                                 capture_output=True, text=True).stdout.strip()
            pin = tmp / "UPSTREAM"
            pin.write_text(f"tag=v0\ncommit={sha}\n")
            bindir = tmp / "bin"
            bindir.mkdir()
            marker = tmp / "docker-called"
            fake = bindir / "docker"
            fake.write_text(f"#!/bin/sh\ntouch {marker}\n")
            fake.chmod(0o755)
            r = subprocess.run(
                ["bash", str(REPO / "scripts" / "linux-reference.sh")],
                env=dict(env, PATH=f"{bindir}:{env['PATH']}", UPSTREAM_FILE=str(pin), UPSTREAM_DIR=str(up),
                         REF_MIN_FREE_GB="999999999", REF_OUT_DIR=str(tmp / "out")),
                capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 1, r.stderr)
            self.assertIn("GB free", r.stderr)
            self.assertFalse(marker.exists())
            self.assertFalse((tmp / "out").exists())


if __name__ == "__main__":
    unittest.main()
