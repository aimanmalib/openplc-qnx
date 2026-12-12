# SPDX-License-Identifier: GPL-3.0-only
"""scripts/codelabs-branch.sh against a tiny stand-in for a qnx/codelabs checkout (fake claat, real git + node)."""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "codelabs-branch.sh"

GENERATE = """const fs = require('fs');
const ids = fs.readdirSync('docs', { withFileTypes: true }).filter((d) => d.isDirectory()).map((d) => d.name);
fs.writeFileSync('docs/codelabs-list.js', 'window.CODELABS = ' + JSON.stringify(ids.map((id) => ({ id })), null, 2) + ';\\n');
console.log(`codelabs-list.js generated in docs/ (${ids.length} codelabs, 0 skipped, 0 warnings)`);
"""
NODE_TEST = "const test = require('node:test');\ntest('ok', () => {});\n"
FAKE_CLAAT = """#!/bin/sh
[ "$1" = version ] && { echo fake-claat; exit 0; }
md=$6; id=$(basename "$md" .md); mkdir -p "docs/$id"
printf '<google-codelab-step></google-codelab-step><pre>x</pre>\\n' > "docs/$id/index.html"
echo "ok	$id"
"""


def git(cwd, *args):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout


@unittest.skipUnless(shutil.which("node") and shutil.which("git"), "needs node and git")
class Branch(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        seed = self.tmp / "seed"
        (seed / "markdown").mkdir(parents=True)
        (seed / "markdown" / "markdown-template.md").write_text("id: x\n")
        (seed / "docs" / "old").mkdir(parents=True)
        (seed / "docs" / "old" / "index.html").write_text("old\n")
        (seed / "test").mkdir()
        (seed / "test" / "a.test.js").write_text(NODE_TEST)
        (seed / "generate-codelabs.js").write_text(GENERATE)
        git(seed, "init", "-q", "-b", "main")
        git(seed, "add", "-A")
        git(seed, "commit", "-q", "-m", "seed")
        git(self.tmp, "clone", "-q", "--bare", str(seed), "origin.git")
        self.clone = self.tmp / "clone"
        git(self.tmp, "clone", "-q", "origin.git", str(self.clone))
        self.claat = self.tmp / "claat"
        self.claat.write_text(FAKE_CLAAT)
        self.claat.chmod(0o755)

    def run_script(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        return subprocess.run(["bash", str(SCRIPT), "--clone", str(self.clone), "--claat", str(self.claat),
                               "--published", "2026-12-16"], env=env, capture_output=True, text=True)

    def test_branch_carries_one_codelab_per_commit_markdown_only(self):
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("RESULT: PASS", r.stdout)
        files = git(self.clone, "diff", "--name-only", "origin/main", "openplc-qnx-codelabs").split()
        self.assertTrue(files)
        self.assertTrue(all(f.startswith("markdown/") for f in files), files)
        log = git(self.clone, "log", "--format=%ae %s", "origin/main..openplc-qnx-codelabs").splitlines()
        self.assertEqual(len(log), 2)
        self.assertTrue(all(line.startswith("84276911+aimanmalib@users.noreply.github.com Add codelab: ")
                            for line in log), log)
        for c in git(self.clone, "rev-list", "origin/main..openplc-qnx-codelabs").split():
            dirs = {"/".join(f.split("/")[:2]) for f in git(self.clone, "show", "--name-only", "--format=", c).split()}
            self.assertEqual(len(dirs), 1, dirs)

    def test_checkout_left_as_found(self):
        self.assertEqual(self.run_script().returncode, 0)
        self.assertEqual(git(self.clone, "rev-parse", "--abbrev-ref", "HEAD").strip(), "main")
        self.assertEqual(git(self.clone, "status", "--porcelain"), "")

    def test_rerun_rebuilds_the_branch(self):
        self.assertEqual(self.run_script().returncode, 0)
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(git(self.clone, "rev-list", "--count", "origin/main..openplc-qnx-codelabs").strip(), "2")

    def test_dirty_checkout_refused(self):
        (self.clone / "stray.txt").write_text("x")
        r = self.run_script()
        self.assertEqual(r.returncode, 1)
        self.assertIn("not clean", r.stderr)


if __name__ == "__main__":
    unittest.main()
