# SPDX-License-Identifier: GPL-3.0-only
"""Tests for scripts/fetch-upstream.sh, scripts/apply-patches.sh and scripts/sasaran.sh.

Each test builds a throwaway "upstream" git repository, so nothing touches the network,
the real upstream checkout or the QNX target.
"""
import os
import shutil
import stat
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPTS = REPO / "scripts"


def clean_env(**extra):
    """Environment without GIT_* (hooks export them and they point at the real repo)."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(
        GIT_AUTHOR_NAME="test", GIT_AUTHOR_EMAIL="test@localhost",
        GIT_COMMITTER_NAME="test", GIT_COMMITTER_EMAIL="test@localhost",
        GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
    )
    env.update(extra)
    return env


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, env=clean_env(), check=True,
                          capture_output=True, text=True).stdout.strip()


def run(script, *args, env=None):
    return subprocess.run(["bash", str(SCRIPTS / script), *args], env=env,
                          capture_output=True, text=True, timeout=60)


class UpstreamFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="openplc-qnx-test-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.src = self.tmp / "src"
        self.src.mkdir()
        git(self.src, "init", "-q", "-b", "main")
        (self.src / "core.c").write_text("int main(void) { return 0; }\n")
        git(self.src, "add", "core.c")
        git(self.src, "commit", "-q", "-m", "initial")
        git(self.src, "tag", "-a", "v9.9.9", "-m", "release")
        self.commit = git(self.src, "rev-parse", "HEAD")
        self.pin = self.tmp / "UPSTREAM"
        self.write_pin(self.commit)
        self.checkout = self.tmp / "upstream"
        self.patches = self.tmp / "patches"
        self.patches.mkdir()

    def write_pin(self, commit):
        self.pin.write_text(textwrap.dedent(f"""\
            # comment line
            tag=v9.9.9
            url={self.src}
            commit={commit}
            """))

    def env(self, **extra):
        return clean_env(UPSTREAM_FILE=str(self.pin), UPSTREAM_DIR=str(self.checkout),
                         PATCH_DIR=str(self.patches), **extra)

    def make_patch(self, name, old, new):
        """Write a format-patch changing core.c from old to new on a scratch clone."""
        work = self.tmp / ("work-" + name)
        git(self.tmp, "clone", "-q", str(self.src), str(work))
        (work / "core.c").write_text((work / "core.c").read_text().replace(old, new))
        git(work, "commit", "-q", "-am", "fix: " + name)
        out = git(work, "format-patch", "-1", "-o", str(self.patches))
        Path(out).rename(self.patches / f"{name}.patch")


class FetchUpstreamTest(UpstreamFixture):
    def test_clones_pinned_commit(self):
        r = run("fetch-upstream.sh", env=self.env())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(git(self.checkout, "rev-parse", "HEAD"), self.commit)

    def test_rerun_is_idempotent(self):
        self.assertEqual(run("fetch-upstream.sh", env=self.env()).returncode, 0)
        r = run("fetch-upstream.sh", env=self.env())
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_moved_tag_is_refused(self):
        self.write_pin("0" * 40)
        r = run("fetch-upstream.sh", env=self.env())
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("tag moved", r.stderr)

    def test_mirror_is_used_as_source(self):
        mirror = self.tmp / "mirror.git"
        r = run("fetch-upstream.sh", "--update-mirror", env=self.env(UPSTREAM_MIRROR=str(mirror)))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((mirror / "HEAD").exists())
        self.write_pin(self.commit)
        self.pin.write_text(self.pin.read_text().replace(f"url={self.src}", "url=/nonexistent"))
        r = run("fetch-upstream.sh", env=self.env(UPSTREAM_MIRROR=str(mirror)))
        self.assertEqual(r.returncode, 0, r.stderr)


class ApplyPatchesTest(UpstreamFixture):
    def setUp(self):
        super().setUp()
        self.assertEqual(run("fetch-upstream.sh", env=self.env()).returncode, 0)

    def test_no_patches_is_clean(self):
        r = run("apply-patches.sh", env=self.env())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("0 patches", r.stdout)

    def test_series_applies_in_order(self):
        self.make_patch("0001-a", "return 0", "return 1")
        r = run("apply-patches.sh", env=self.env())
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("return 1", (self.checkout / "core.c").read_text())
        self.assertEqual(git(self.checkout, "log", "-1", "--format=%an"), "test")

    def test_bad_patch_fails_and_aborts(self):
        self.make_patch("0001-a", "return 0", "return 1")
        (self.patches / "0001-a.patch").write_text(
            (self.patches / "0001-a.patch").read_text().replace("-int main", "-int nope"))
        r = run("apply-patches.sh", env=self.env())
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse((self.checkout / ".git" / "rebase-apply").exists())

    def test_refuses_dirty_or_moved_checkout_until_reset(self):
        self.make_patch("0001-a", "return 0", "return 1")
        self.assertEqual(run("apply-patches.sh", env=self.env()).returncode, 0)
        r = run("apply-patches.sh", env=self.env())
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--reset", r.stderr)
        r = run("apply-patches.sh", "--reset", env=self.env())
        self.assertEqual(r.returncode, 0, r.stderr)


class SasaranTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="openplc-qnx-test-"))
        self.addCleanup(shutil.rmtree, self.tmp)
        self.cfg = self.tmp / "ssh_config"
        self.cfg.write_text("Host qnx-makmal\n  HostName 127.0.0.1\n")
        self.bin = self.tmp / "bin"
        self.bin.mkdir()

    def fake_ssh(self, body):
        ssh = self.bin / "ssh"
        ssh.write_text("#!/bin/sh\n" + body + "\n")
        ssh.chmod(ssh.stat().st_mode | stat.S_IXUSR)

    def hidup(self, cfg=None):
        env = clean_env(OPENPLC_QNX_SSH_CONFIG=str(cfg or self.cfg), SASARAN_TIMEOUT="5",
                        PATH=f"{self.bin}:{os.environ['PATH']}")
        return run("sasaran.sh", "hidup", env=env)

    def test_qnx_answer_is_online(self):
        self.fake_ssh("echo QNX")
        self.assertEqual(self.hidup().returncode, 0)

    def test_other_os_is_offline(self):
        self.fake_ssh("echo Linux")
        self.assertEqual(self.hidup().returncode, 1)

    def test_ssh_failure_is_offline(self):
        self.fake_ssh("exit 255")
        self.assertEqual(self.hidup().returncode, 1)

    def test_missing_config_is_offline(self):
        self.fake_ssh("echo QNX")
        self.assertEqual(self.hidup(cfg=self.tmp / "missing").returncode, 1)

    def test_unknown_command_is_usage_error(self):
        self.assertEqual(run("sasaran.sh", "nope", env=clean_env()).returncode, 2)


if __name__ == "__main__":
    unittest.main()
