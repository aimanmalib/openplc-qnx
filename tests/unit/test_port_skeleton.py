# SPDX-License-Identifier: GPL-3.0-only
"""Tests for the QNX port skeleton: port/qnx, scripts/*-qnx.sh, plugins/qnx_resmgr, codelab/en.

Nothing here reaches the QNX target. Scripts run in their dry-run or argument-check paths;
the plugin lifecycle harness runs only where a C compiler and the upstream checkout exist.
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
UPSTREAM_DRIVERS = REPO / "upstream" / "core" / "src" / "drivers"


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
                    "OPENPLC_SERVICE", "OPENPLC_HTTPS_PORT"):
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

    def run_install(self, *args):
        return subprocess.run(["sh", str(PORT / "install-qnx.sh"), *args],
                              env=env(OPENPLC_QNX_CONF=str(self.conf)),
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

    def test_dry_run_lists_steps_and_changes_nothing(self):
        r = self.run_install("--dry-run")
        self.assertEqual(r.returncode, 0, r.stderr)
        steps = [line for line in r.stdout.splitlines() if line.startswith("==> ")]
        self.assertEqual(len(steps), 7)
        for word, step in zip(("apk", "upstream", "patches", "native build", "venv",
                               "plugins.conf", "done"), steps):
            self.assertIn(word, step)
        self.assertFalse((self.tmp / "prefix").exists())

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
    def test_openrc_service(self):
        text = (PORT / "openplc-runtime.initd").read_text()
        self.assertTrue(text.startswith("#!/sbin/openrc-run\n"))
        self.assertIn("supervisor=supervise-daemon", text)
        self.assertIn("/etc/openplc-qnx.conf", text)
        self.assertIn("-m webserver.app", text)

    def test_compat_header_is_empty_off_qnx(self):
        cc = shutil.which("cc")
        if not cc:
            self.skipTest("no C compiler")
        src = '#include "qnx_compat.h"\n'
        r = subprocess.run([cc, "-dM", "-E", "-I", str(PORT), "-x", "c", "-"], input=src,
                           capture_output=True, text=True, check=True)
        self.assertIn("OPENPLC_QNX_COMPAT_H", r.stdout)
        self.assertNotIn("OPENPLC_QNX_NEEDS_SIGPIPE_IGNORE", r.stdout)


class HostScriptsTest(unittest.TestCase):
    SCRIPTS = ("build-qnx.sh", "run-tests-qnx.sh", "soak.sh")

    def test_syntax(self):
        for name in (*self.SCRIPTS, "lib-qnx.sh"):
            r = subprocess.run(["bash", "-n", str(REPO / "scripts" / name)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, f"{name}: {r.stderr}")

    def test_offline_target_exits_1(self):
        for name in self.SCRIPTS:
            r = subprocess.run(["bash", str(REPO / "scripts" / name)],
                               env=env(OPENPLC_QNX_SSH_CONFIG="/nonexistent/ssh_config",
                                       RESULTS_QNX=tempfile.gettempdir() + "/openplc-qnx-unused"),
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 1, name)
            self.assertIn("target offline", r.stderr + r.stdout, name)

    def test_bad_arguments_stop_before_the_target(self):
        cases = ((["soak.sh", "ten"], "whole seconds"), (["soak.sh", "60", "0"], "at least 1"),
                 (["build-qnx.sh", "../x"], "log name"), (["run-tests-qnx.sh", "a b"], "name may only"))
        for args, msg in cases:
            r = subprocess.run(["bash", str(REPO / "scripts" / args[0]), *args[1:]],
                               env=env(OPENPLC_QNX_SSH_CONFIG="/nonexistent/ssh_config"),
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 1, args)
            self.assertIn(msg, r.stderr, args)


class PluginTest(unittest.TestCase):
    HOOKS = ("int init(void *args)", "void start_loop(void)", "void stop_loop(void)",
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

    def test_lifecycle_harness(self):
        if not shutil.which("cc") or not shutil.which("make"):
            self.skipTest("no C compiler or make")
        if not (UPSTREAM_DRIVERS / "plugin_types.h").exists():
            self.skipTest("upstream checkout not present (scripts/fetch-upstream.sh)")
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "qnx_resmgr"
            shutil.copytree(PLUGIN, work, ignore=shutil.ignore_patterns("*.so", "*.o", "lifecycle"))
            r = subprocess.run(["make", "-s", f"OPENPLC_SRC={REPO / 'upstream'}", "test"], cwd=work,
                               capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stdout[-2000:] + r.stderr[-2000:])
        self.assertIn("OK: 0 failure(s)", r.stdout)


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
