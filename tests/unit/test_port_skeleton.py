# SPDX-License-Identifier: GPL-3.0-only
"""Tests for the QNX port skeleton: port/qnx, scripts/*-qnx.sh, plugins/qnx_resmgr, codelab/en.

Nothing here reaches the QNX target. Scripts run in their dry-run or argument-check paths;
the plugin lifecycle harness runs through scripts/resmgr-lifecycle.sh (needs the upstream checkout).
"""
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PORT = REPO / "port" / "qnx"
PLUGIN = REPO / "plugins" / "qnx_resmgr"
CODELAB = REPO / "codelab" / "en" / "run-openplc-on-qnx.md"


def env(**extra):
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    e.update(extra)
    return e


def read_conf(path):
    """KEY=value pairs of a shell settings file (quotes stripped)."""
    out = {}
    for line in path.read_text().splitlines():
        m = re.match(r"^([A-Z_][A-Z0-9_]*)=(.*)$", line)
        if m:
            out[m.group(1)] = m.group(2).strip('"')
    return out


class ConfTest(unittest.TestCase):
    def test_required_keys(self):
        conf = read_conf(PORT / "openplc-qnx.conf")
        for key in ("OPENPLC_PREFIX", "OPENPLC_PORT_DIR", "OPENPLC_RUNTIME_DIR",
                    "OPENPLC_PERSISTENT_DATA_DIR", "OPENPLC_APK_PACKAGES", "OPENPLC_CC",
                    "OPENPLC_CXX", "OPENPLC_VENV", "OPENPLC_PLUGINS_ENABLED",
                    "OPENPLC_SERVICE", "OPENPLC_HTTPS_PORT", "OPENPLC_STATE_DIR",
                    "OPENPLC_LOG_FILE", "OPENPLC_START_TIMEOUT", "OPENPLC_RUN_LINK_TARGET"):
            self.assertTrue(conf.get(key), key)
        self.assertIn("modbus_slave", conf["OPENPLC_PLUGINS_ENABLED"].split())
        self.assertFalse(set(conf["OPENPLC_PLUGINS_ENABLED"].split())
                         & set(conf["OPENPLC_PLUGINS_DISABLED"].split()))


class InstallScriptTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        conf = (PORT / "openplc-qnx.conf").read_text()
        conf = conf.replace("OPENPLC_PREFIX=/opt/openplc-runtime", f"OPENPLC_PREFIX={self.tmp}/prefix")
        self.conf = self.tmp / "test.conf"
        self.conf.write_text(conf)

    def run_install(self, *args, **extra_env):
        return subprocess.run(["sh", str(PORT / "install-qnx.sh"), *args],
                              env=env(OPENPLC_QNX_CONF=str(self.conf), **extra_env),
                              capture_output=True, text=True, timeout=60)

    def test_plugins_conf(self):
        defaults = self.tmp / "plugins_default.conf"
        defaults.write_text(textwrap.dedent("""\
            modbus_slave,./a.py,0,0,./a.json,./venvs/modbus_slave
            opcua,./b.py,1,0,./b.json,./venvs/opcua
            # a comment stays
            s7comm,./build/plugins/libs7comm_plugin.so,0,1,./s.json,
            """))
        r = self.run_install("--plugins-conf", str(defaults))
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = {line.split(",")[0]: line.split(",") for line in r.stdout.splitlines()
                if line and not line.startswith("#")}
        self.assertEqual(rows["modbus_slave"][2], "1")
        self.assertEqual(rows["opcua"][2], "0")
        self.assertEqual(rows["s7comm"][2], "0")
        self.assertEqual(rows["modbus_slave"][5], "./venvs/modbus_slave")
        self.assertIn("# a comment stays", r.stdout)
        resmgr = rows["qnx_resmgr"]
        self.assertEqual(resmgr[2:4], ["1", "1"])  # enabled, native
        self.assertTrue(resmgr[1].endswith("/plugins/qnx_resmgr/libqnx_resmgr.so"))
        self.assertTrue(resmgr[4].endswith("/plugins/qnx_resmgr/qnx_resmgr.json"))
        # ADR 0046: the core stops plugins in file order; qnx_resmgr disarms the watchdog, so it goes first.
        self.assertEqual(list(rows)[0], "qnx_resmgr")

    def test_plugins_first_moves_qnx_resmgr_in_an_existing_file(self):
        """ADR 0046 regression: listed after modbus_slave, a REST STOP tripped the scan watchdog."""
        conf = self.tmp / "plugins.conf"
        conf.write_text(textwrap.dedent("""\
            # upstream header
            modbus_slave,./a.py,1,0,./a.json,./venvs/modbus_slave
            # a comment stays
            s7comm,./build/plugins/libs7comm_plugin.so,0,1,./s.json,
            # QNX port: plugins not in OPENPLC_PLUGINS_ENABLED (openplc-qnx.conf) are disabled.
            qnx_resmgr,/x/libqnx_resmgr.so,0,1,/x/qnx_resmgr.json,
            """))
        r = self.run_install("--plugins-first", str(conf))
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout.splitlines()
        rows = [line for line in out if line and not line.startswith("#")]
        self.assertEqual([row.split(",")[0] for row in rows], ["qnx_resmgr", "modbus_slave", "s7comm"])
        self.assertEqual(rows[0], "qnx_resmgr,/x/libqnx_resmgr.so,0,1,/x/qnx_resmgr.json,")  # kept as it was
        self.assertEqual(out[0], "# upstream header")
        self.assertIn("# a comment stays", out)
        self.assertEqual(sum(line.startswith("# QNX port:") for line in out), 1)
        conf.write_text(r.stdout)
        again = self.run_install("--plugins-first", str(conf))
        self.assertEqual(again.stdout, r.stdout)  # idempotent: every install runs it

    def test_dry_run_lists_steps_and_changes_nothing(self):
        r = self.run_install("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        steps = [line for line in r.stdout.splitlines() if line.startswith("==> ")]
        self.assertEqual(len(steps), 11)
        for word, step in zip(("apk", "this repository", "upstream", "patches", "native build", "venv", "psutil",
                               "HTTPS certificate", "plugins.conf", "start at boot", "done"), steps):
            self.assertIn(word, step)
        self.assertFalse((self.tmp / "prefix").exists())

    def test_dry_run_takes_the_install_root_back_before_git(self):
        """ADR 0035 regression: after the non-root service ran, git refused the root-owned install."""
        prefix = self.tmp / "prefix"
        (prefix / "core").mkdir(parents=True)
        self.conf.write_text(self.conf.read_text() + f"OPENPLC_PREFIX={prefix}\n")
        r = self.run_install("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout.splitlines()
        own = [line for line in out if line.startswith("    [dry-run] chown 0:0 ")]
        self.assertEqual(own, [f"    [dry-run] chown 0:0 {prefix}/.", f"    [dry-run] chown 0:0 {prefix}/core"])
        upstream = next(i for i, line in enumerate(out) if line.startswith("==> upstream"))
        self.assertGreater(out.index(own[0]), upstream)
        self.assertLess(out.index(own[-1]), next(i for i, line in enumerate(out) if "git clone" in line or "already cloned" in line))

    def test_dry_run_copies_a_clone_into_the_port_dir(self):
        """T5 regression: a reader's clone in ~ must reach OPENPLC_PORT_DIR, or no patch is applied."""
        port = self.tmp / "port"
        self.conf.write_text(self.conf.read_text() + f"OPENPLC_PORT_DIR={port}\n")
        r = self.run_install("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"[dry-run] cp -R {REPO}/. {port}.new/", r.stdout)
        self.assertIn(f"[dry-run] mv {port}.new {port}", r.stdout)
        self.assertFalse(port.exists())

    def test_dry_run_skips_the_copy_when_run_from_the_port_dir(self):
        self.conf.write_text(self.conf.read_text() + f"OPENPLC_PORT_DIR={REPO}\n")
        r = self.run_install("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("already there", r.stdout)
        self.assertNotIn("cp -R", r.stdout)

    def test_boot_hook_goes_before_the_final_exit_and_is_idempotent(self):
        orig = self.tmp / "post_startup.sh"
        orig.write_text("#!/bin/sh\nif true; then\n  exit 1\nfi\necho done\nexit 0\n")
        added = self.run_install("--boot-hook", "add", str(orig))
        self.assertEqual(added.returncode, 0, added.stderr)
        lines = added.stdout.splitlines()
        self.assertEqual(lines[-1], "exit 0")
        self.assertEqual(lines[:5], orig.read_text().splitlines()[:5])
        block = lines[5:-1]
        self.assertEqual(len(block), 3)
        self.assertTrue(block[0].startswith("# >>> openplc-qnx autostart"))
        self.assertIn("/usr/bin/openplc-ctl boot", block[1])
        self.assertTrue(block[2].startswith("# <<< openplc-qnx autostart"))
        once = self.tmp / "once.sh"
        once.write_text(added.stdout)
        self.assertEqual(self.run_install("--boot-hook", "add", str(once)).stdout, added.stdout)
        self.assertEqual(self.run_install("--boot-hook", "remove", str(once)).stdout, orig.read_text())
        # No exit line: the block goes at the end.
        plain = self.tmp / "plain.sh"
        plain.write_text("echo one\n")
        self.assertIn("openplc-ctl boot",
                      self.run_install("--boot-hook", "add", str(plain)).stdout.splitlines()[-2])
        self.assertEqual(self.run_install("--boot-hook", "move", str(plain)).returncode, 1)

    def test_slm_xml_runs_the_server_in_the_foreground(self):
        r = self.run_install("--slm-xml")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('<SLM:component name="openplc-runtime">', r.stdout)
        self.assertIn("<SLM:command>/usr/bin/openplc-ctl</SLM:command>", r.stdout)
        self.assertIn("<SLM:args>run</SLM:args>", r.stdout)
        self.assertTrue(r.stdout.strip().endswith("</SLM:system>"))

    def test_patches_follow_a_changed_series(self):
        """A patch added to an already patched checkout: reset to the tag, then the new series."""
        tag = re.search(r"^tag=(.+)$", (REPO / "UPSTREAM").read_text(), re.M).group(1)
        prefix, port = self.tmp / "prefix", self.tmp / "port"
        (port / "patches").mkdir(parents=True)
        git = lambda *a, cwd=prefix: subprocess.run(  # noqa: E731
            ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *a], cwd=cwd, env=env(),
            check=True, capture_output=True, text=True).stdout
        prefix.mkdir()
        git("init", "-q")
        (prefix / "a.txt").write_text("one\n")
        git("add", "a.txt")
        git("commit", "-q", "-m", "base")
        git("tag", tag)
        for n, text in ((1, "one\ntwo\n"), (2, "one\ntwo\nthree\n")):
            (prefix / "a.txt").write_text(text)
            git("commit", "-q", "-am", f"change {n}")
        git("format-patch", "-q", "--zero-commit", "-o", str(port / "patches"), f"{tag}..HEAD")
        git("reset", "-q", "--hard", tag)
        second = sorted((port / "patches").iterdir())[1]
        held = second.read_text()
        second.unlink()
        self.conf.write_text(self.conf.read_text() + f"OPENPLC_PORT_DIR={port}\n")

        first = self.run_install("--patches")
        self.assertEqual(first.returncode, 0, first.stderr)
        # A failed earlier run leaves an am session behind; root on the target has no git identity.
        first_patch = sorted((port / "patches").iterdir())[0]
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@localhost", "am", str(first_patch)],
                       cwd=prefix, env=env(), capture_output=True)
        self.assertTrue((prefix / ".git" / "rebase-apply").exists())
        second.write_text(held)
        grown = subprocess.run(["sh", str(PORT / "install-qnx.sh"), "--patches"], capture_output=True,
                               text=True, timeout=60,
                               env=env(OPENPLC_QNX_CONF=str(self.conf), HOME=str(self.tmp),
                                       GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1",
                                       EMAIL="", GIT_AUTHOR_EMAIL="", GIT_COMMITTER_EMAIL=""))
        self.assertEqual(grown.returncode, 0, grown.stderr)
        self.assertIn(f"1 applied, the repository has 2: back to {tag} first", grown.stdout)
        self.assertEqual((prefix / "a.txt").read_text(), "one\ntwo\nthree\n")
        self.assertEqual(git("rev-list", "--count", f"{tag}..HEAD").strip(), "2")
        self.assertIn("already applied", self.run_install("--patches").stdout)

    def test_patches_take_another_pin_and_its_extra_folder(self):
        """OPENPLC_UPSTREAM_FILE (ADR 0034): that pin's tag, patches/*.patch, then its extra_patches folder."""
        prefix, port, pin_dir = self.tmp / "prefix", self.tmp / "port", self.tmp / "pins"
        (port / "patches").mkdir(parents=True)
        (pin_dir / "next").mkdir(parents=True)
        git = lambda *a, cwd=prefix: subprocess.run(  # noqa: E731
            ["git", "-c", "user.name=t", "-c", "user.email=t@localhost", *a], cwd=cwd, env=env(),
            check=True, capture_output=True, text=True).stdout
        prefix.mkdir()
        git("init", "-q")
        (prefix / "a.txt").write_text("one\n")
        git("add", "a.txt")
        git("commit", "-q", "-m", "base")
        git("tag", "v8.8.8")
        for n, text, out in ((1, "one\ntwo\n", port / "patches"), (2, "one\ntwo\nthree\n", pin_dir / "next")):
            (prefix / "a.txt").write_text(text)
            git("commit", "-q", "-am", f"change {n}")
            git("format-patch", "-q", "--zero-commit", "--start-number", str(n), "-o", str(out), "-1")
        commit = git("rev-parse", "v8.8.8").strip()
        git("reset", "-q", "--hard", "v8.8.8")
        pin = pin_dir / "v8.8.8.upstream"
        pin.write_text(f"tag=v8.8.8\nurl=file:///nowhere\ncommit={commit}\nextra_patches=next\n")
        self.conf.write_text(self.conf.read_text() + f"OPENPLC_PORT_DIR={port}\n")
        r = self.run_install("--patches", OPENPLC_UPSTREAM_FILE=str(pin))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"and {pin_dir / 'next'} for v8.8.8", r.stdout)
        self.assertEqual((prefix / "a.txt").read_text(), "one\ntwo\nthree\n")
        self.assertEqual(git("rev-list", "--count", "v8.8.8..HEAD").strip(), "2")
        pin.write_text(pin.read_text().replace("extra_patches=next", "extra_patches=gone"))
        r = self.run_install("--patches", OPENPLC_UPSTREAM_FILE=str(pin))
        self.assertEqual(r.returncode, 1)
        self.assertIn("no patches in", r.stderr)

    def test_refuses_off_target_with_one_line(self):
        if os.uname().sysname == "QNX":
            self.skipTest("running on QNX")
        r = self.run_install()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(len(r.stderr.strip().splitlines()), 1)
        self.assertIn("QNX only", r.stderr)

    def test_unknown_option(self):
        r = self.run_install("--yes")
        self.assertEqual(r.returncode, 1)
        self.assertIn("unknown option", r.stderr)


class ServiceAndHeaderTest(unittest.TestCase):
    CTL = PORT / "openplc-ctl.sh"

    def ctl(self, *args):
        return subprocess.run(["sh", str(self.CTL), *args],
                              env=env(OPENPLC_QNX_CONF=str(PORT / "openplc-qnx.conf")),
                              capture_output=True, text=True, timeout=30)

    def test_control_script(self):
        text = self.CTL.read_text()
        self.assertTrue(text.startswith("#!/bin/sh\n"))
        self.assertEqual(subprocess.run(["sh", "-n", str(self.CTL)]).returncode, 0)
        # QNX tools, measured on the QSTI: no OpenRC there, / is read-only, /run is absent.
        self.assertIn("on -d ", text)
        self.assertIn("ln -sP ", text)
        self.assertIn("-m webserver.app", text)
        self.assertIn("export OPENPLC_RUNTIME_DIR OPENPLC_PERSISTENT_DATA_DIR", text)
        # Supervised by a second slm instance (ADR 0013): stop goes through slmctl first.
        self.assertIn('slmctl -n "$OPENPLC_SLM_DEV"', text)
        self.assertIn('on -d slm -n "$OPENPLC_SLM_DEV"', text)
        stop = text[text.index("ctl_stop() {"):]
        self.assertLess(stop.index("slm_cmd stop"), stop.index("kill -TERM"))

    def test_control_script_arguments(self):
        r = self.ctl()
        self.assertEqual(r.returncode, 2)
        self.assertIn("usage", r.stderr)
        if os.getuid() != 0:
            r = self.ctl("start")
            self.assertEqual(r.returncode, 1)
            self.assertIn("run as root", r.stderr)

    def test_psutil_patch_is_a_plain_unified_diff(self):
        text = (PORT / "psutil-qnx.patch").read_text()
        self.assertIn("--- a/psutil/_psqnx.py\n+++ b/psutil/_psqnx.py\n", text)
        self.assertEqual(text.count("\n@@ "), 5)
        self.assertNotIn("self.self.", "\n".join(l for l in text.splitlines() if l.startswith("+")))

    def test_compat_header_is_empty_off_qnx(self):
        cc = shutil.which("cc")
        if not cc:
            self.skipTest("no C compiler")
        src = '#include "qnx_compat.h"\n'
        r = subprocess.run([cc, "-dM", "-E", "-I", str(PORT), "-x", "c", "-"], input=src,
                           capture_output=True, text=True, check=True)
        self.assertIn("OPENPLC_QNX_COMPAT_H", r.stdout)
        self.assertNotIn("OPENPLC_QNX_NEEDS_SIGPIPE_IGNORE", r.stdout)


class LogHeaderTest(unittest.TestCase):
    """qnx_log_header marks the repo line only for changes outside results/ (the log itself)."""

    def header(self, tmp):
        script = ('. scripts/lib-qnx.sh; qnx_ssh() { echo "QNX test 8.0.0"; }; '
                  'qnx_log_header | sed -n "s/^# repo: //p"')
        return subprocess.run(["bash", "-c", script], cwd=tmp, env=env(), capture_output=True,
                              text=True, timeout=30, check=True).stdout.strip()

    def test_own_log_does_not_mark_the_tree_modified(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            for rel in ("scripts/lib-qnx.sh", "scripts/lib-upstream.sh", "port/qnx/openplc-qnx.conf",
                        "UPSTREAM"):
                (t / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(REPO / rel, t / rel)
            (t / "results/qnx").mkdir(parents=True)
            (t / "results/qnx/x.log").write_text("old\n")
            git = ["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@example.invalid"]
            subprocess.run([*git, "init", "-q"], env=env(), check=True)
            subprocess.run([*git, "add", "."], env=env(), check=True)
            subprocess.run([*git, "commit", "-q", "-m", "t"], env=env(), check=True)
            (t / "results/qnx/x.log").write_text("")  # what tee does before the header runs
            self.assertNotIn("modified", self.header(tmp))
            (t / "port/qnx/openplc-qnx.conf").write_text(
                (REPO / "port/qnx/openplc-qnx.conf").read_text() + "# changed\n")
            self.assertIn("(working tree modified)", self.header(tmp))


class PrependHeaderTest(unittest.TestCase):
    """Raw suite logs copied back from the target start with the QNX header, once."""

    def test_header_goes_on_top_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            (t / "header.txt").write_text("# uname -a: QNX test 8.0.0\n# repo: abc\n")
            (t / "t2.log").write_text("raw output\n")
            script = (f'. "{REPO}/scripts/lib-qnx.sh"; '
                      f'qnx_prepend_header "{t}/header.txt" "{t}"/*.log "{t}/missing.log"; '
                      f'qnx_prepend_header "{t}/header.txt" "{t}"/*.log')
            subprocess.run(["bash", "-c", script], env=env(), check=True, timeout=30)
            self.assertEqual((t / "t2.log").read_text(),
                             "# uname -a: QNX test 8.0.0\n# repo: abc\nraw output\n")
            self.assertFalse((t / "missing.log").exists())

    def test_run_tests_script_uses_it_after_the_copy(self):
        text = (REPO / "scripts" / "run-tests-qnx.sh").read_text()
        copy = text.index("could not copy the test output back")
        self.assertLess(copy, text.index('qnx_prepend_header "$out/header.txt" "$out"/*.log'))


class HostScriptsTest(unittest.TestCase):
    SCRIPTS = ("build-qnx.sh", "run-tests-qnx.sh", "soak.sh", "g0-inventory.sh", "target-keyonly-ssh.sh")

    def test_syntax(self):
        for name in (*self.SCRIPTS, "lib-qnx.sh", "qnx-check.sh", "qnx-t3.sh"):
            r = subprocess.run(["bash", "-n", str(REPO / "scripts" / name)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{name}: {r.stderr}")

    def test_offline_target_exits_1(self):
        for args in [[n] for n in self.SCRIPTS] + [["qnx-check.sh", "core"], ["qnx-check.sh", "payload"],
                                                   ["qnx-t3.sh"]]:
            name = args[0]
            r = subprocess.run(["bash", str(REPO / "scripts" / name), *args[1:]],
                               env=env(OPENPLC_QNX_SSH_CONFIG="/nonexistent/ssh_config",
                                       RESULTS_QNX=tempfile.gettempdir() + "/openplc-qnx-unused"),
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 1, name)
            self.assertIn("target offline", r.stderr + r.stdout, name)

    def test_bad_arguments_stop_before_the_target(self):
        cases = ((["soak.sh", "ten"], "whole seconds"), (["soak.sh", "60", "0"], "at least 1"),
                 (["build-qnx.sh", "../x"], "log name"), (["run-tests-qnx.sh", "a b"], "name may only"),
                 (["g0-inventory.sh", "x/y"], "log name"), (["target-keyonly-ssh.sh", "--yes"], "unknown option"),
                 (["qnx-check.sh"], "usage"), (["qnx-check.sh", "core", "a b"], "log name"),
                 (["qnx-t3.sh", "x"], "usage"))
        for args, msg in cases:
            r = subprocess.run(["bash", str(REPO / "scripts" / args[0]), *args[1:]],
                               env=env(OPENPLC_QNX_SSH_CONFIG="/nonexistent/ssh_config"),
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 1, args)
            self.assertIn(msg, r.stderr, args)


class TargetShellTest(unittest.TestCase):
    """lib-qnx.sh sends every command with its own PATH and runs root steps through sudo.

    Measured on the QSTI (results/qnx/g0-inventori.log): a non-interactive SSH command starts
    with PATH=/proc/boot:/system/bin and root logins over SSH are refused.
    """

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        fake = self.tmp / "ssh"
        # Records the remote command (last argument) and the stdin it was given.
        fake.write_text('#!/bin/sh\nfor a; do last=$a; done\nprintf "%s\\n" "$last" > "$FAKE_OUT/cmd"\n'
                        'cat > "$FAKE_OUT/stdin"\n')
        fake.chmod(0o755)

    def call(self, snippet, stdin=""):
        r = subprocess.run(["bash", "-c", f'. "{REPO}/scripts/lib-qnx.sh"; {snippet}'],
                           input=stdin, capture_output=True, text=True, timeout=30,
                           env=env(PATH=f"{self.tmp}:{os.environ['PATH']}", FAKE_OUT=str(self.tmp),
                                   OPENPLC_QNX_SSH_CONFIG="/nonexistent/ssh_config"))
        self.assertEqual(r.returncode, 0, r.stderr)
        return (self.tmp / "cmd").read_text(), (self.tmp / "stdin").read_text()

    def test_qnx_ssh_sets_path_first(self):
        cmd, _ = self.call("qnx_ssh 'uname -s'")
        self.assertTrue(cmd.startswith("PATH=/usr/bin:"), cmd)
        self.assertIn("export PATH; uname -s", cmd)

    def test_qnx_root_uses_sudo_and_path(self):
        cmd, stdin = self.call("qnx_root", stdin="id -u\n")
        self.assertTrue(cmd.rstrip().endswith("sudo -n sh -s"), cmd)
        lines = stdin.splitlines()
        self.assertTrue(lines[0].startswith("PATH=/usr/bin:"), stdin)
        self.assertEqual(lines[1], "id -u")

    def test_push_repo_writes_through_sudo(self):
        # A stand-in git, so the test also runs from an exported tree without .git.
        fake_git = self.tmp / "git"
        fake_git.write_text('#!/bin/sh\ncase "$*" in *" archive "*) printf TARSTREAM ;; *) exit 1 ;; esac\n')
        fake_git.chmod(0o755)
        cmd, stdin = self.call("qnx_push_repo")
        self.assertIn("sudo -n sh -c", cmd)
        self.assertIn("/opt/openplc-qnx", cmd)
        self.assertEqual(stdin, "TARSTREAM")


class PluginTest(unittest.TestCase):
    # Signatures of runtime v4.3.2 core/src/drivers/plugin_driver.h: start_loop returns int (0 =
    # started); a void start_loop made the runtime mark the plugin as not started (ADR 0014).
    HOOKS = ("int init(void *args)", "int start_loop(void)", "void stop_loop(void)",
             "void cleanup(void)", "void cycle_start(void)", "void cycle_end(void)")

    def test_exports_native_plugin_hooks(self):
        src = (PLUGIN / "qnx_resmgr.c").read_text()
        for hook in self.HOOKS:
            self.assertIn(hook, src)
        # The service thread starts in start_loop, never in init (it would outlive dlclose).
        init_body = src.split("int init(void *args)")[1].split("\n}\n")[0]
        self.assertNotIn("pthread_create", init_body)
        cleanup_body = src.split("void cleanup(void)")[1].split("\n}\n")[0]
        self.assertIn("stop_loop();", cleanup_body)

    def test_settings_file(self):
        import json
        cfg = json.loads((PLUGIN / "qnx_resmgr.json").read_text())
        self.assertEqual(cfg["mount_point"], "/dev/openplc")
        for key in ("ix_bytes", "iw_words", "qx_bytes", "qw_words", "service_priority"):
            self.assertIsInstance(cfg[key], int)

    # The lifecycle harness (tests/lifecycle.c) needs the upstream checkout, which a clean
    # git archive does not have; scripts/resmgr-lifecycle.sh runs it and keeps the log in results/.


class CodelabTest(unittest.TestCase):
    def setUp(self):
        self.text = CODELAB.read_text()

    def test_front_matter(self):
        head = self.text.split("\n\n", 1)[0]
        meta = dict(line.split(": ", 1) for line in head.splitlines())
        self.assertEqual(meta["id"], CODELAB.stem)
        for key in ("title", "summary", "categories", "tags", "status", "authors", "feedback_link"):
            self.assertTrue(meta.get(key), key)
        self.assertIn(meta["tags"], ("beginner", "intermediate", "advanced"))

    def test_steps_and_duration(self):
        steps = re.findall(r"^## (.+)$", self.text, re.M)
        self.assertTrue(10 <= len(steps) <= 12, steps)
        minutes = [int(m) for m, _ in re.findall(r"^Duration: (\d+):(\d\d)$", self.text, re.M)]
        self.assertEqual(len(minutes), len(steps))
        self.assertTrue(45 <= sum(minutes) <= 60, sum(minutes))

    def test_wording(self):
        self.assertIn("educational prototype, not for controlling real machinery", self.text)
        for banned in ("e-stop", "emergency stop", "unattended", "production ready", "a human runs git"):
            self.assertNotIn(banned, self.text.lower())


if __name__ == "__main__":
    unittest.main()
