# SPDX-License-Identifier: GPL-3.0-only
"""Tank page 3D view (ADR 0049): vendored three.js, its settings and text, and how web.py serves it."""
import hashlib
import json
import re
import shutil
import subprocess
import sys
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TANK = REPO / "demo" / "tank"
sys.path.insert(0, str(TANK))
import tankio  # noqa: E402
import web  # noqa: E402

JS = (TANK / "hmi3d.js").read_text()
VENDOR = TANK / "vendor"


def three_txt():
    return dict(line.split(" ", 1) for line in (VENDOR / "THREE.txt").read_text().splitlines())


class Vendor(unittest.TestCase):
    def test_bundle_matches_its_record(self):
        rec = three_txt()
        digest = hashlib.sha256((VENDOR / "three-hmi.min.js").read_bytes()).hexdigest()
        self.assertEqual(rec["sha256"], f"{digest}  three-hmi.min.js")

    def test_pin_record_matches_the_vendor_files(self):
        pin = json.loads((VENDOR / "SUMBER.json").read_text())
        self.assertEqual(pin["lesen"], "MIT")
        script = (REPO / "scripts" / "vendor-three.sh").read_text()
        self.assertIn(f'THREE_VERSION={pin["versi"]}', script)
        self.assertIn(f'THREE_TAG={pin["tag"]}', script)
        self.assertIn(f'THREE_COMMIT={pin["komit"]}', script)
        on_disk = sorted(p.name for p in VENDOR.iterdir() if p.name != "SUMBER.json")
        self.assertEqual(sorted(pin["fail"]), on_disk)
        for name, digest in pin["fail"].items():
            self.assertEqual(hashlib.sha256((VENDOR / name).read_bytes()).hexdigest(), digest, name)

    def test_every_three_name_the_view_uses_is_in_the_bundle(self):
        used = set(re.findall(r"\bTHREE\.([A-Z]\w*)", JS))
        self.assertTrue(used)
        self.assertLessEqual(used, set(three_txt()["exports:"].split()))
        script = (REPO / "scripts" / "vendor-three.sh").read_text()
        self.assertLessEqual(used, set(re.search(r'EXPORTS="([^"]+)"', script).group(1).split()))

    def test_licence_and_notice(self):
        self.assertIn("The MIT License", (VENDOR / "LICENSE").read_text())
        notice = (REPO / "NOTICE.md").read_text()
        self.assertIn("demo/tank/vendor/three-hmi.min.js", notice)
        self.assertIn("MIT", notice)
        head = (VENDOR / "three-hmi.min.js").read_text()[:600]
        self.assertIn("@license", head)


class Settings(unittest.TestCase):
    def test_every_setting_the_view_reads_is_in_tank_toml(self):
        conf = tankio.load_settings()["hmi3d"]
        used = set(re.findall(r"\bC3\.(\w+)", JS))
        self.assertLessEqual(used, set(conf))
        self.assertIn(conf["default_view"], ("2d", "3d"))
        self.assertEqual(len(conf["target"]), 3)
        self.assertEqual(len(conf["slab"]), 5)

    def test_page_config_carries_the_3d_settings(self):
        s = tankio.load_settings()
        self.assertEqual(web.page_config(s)["hmi3d"], s["hmi3d"])

    def test_view_text_exists_in_both_languages(self):
        teks = json.loads((TANK / "teks.json").read_text())
        state_js = (TANK / "hmi3d-state.js").read_text()
        keys = set(re.findall(r'"(view3d_\w+)"', state_js)) | {"view3d_" + k for k in re.findall(r'key: "(\w+)"', JS)}
        keys |= {"view_switch", "view3d_hint"}
        for lang in ("en", "ms"):
            self.assertLessEqual(keys, set(teks[lang]), lang)


class Page(unittest.TestCase):
    def test_without_scripts_the_page_shows_the_2d_drawing(self):
        html = (TANK / "page.html").read_text()
        self.assertIn('class="vessel" aria-labelledby="level-label" data-view="2d"', html)
        self.assertRegex(html, r'id="view-switch"[^>]* hidden>')
        self.assertIn('<script type="module" src="/hmi3d.js"></script>', html)

    def test_no_animated_blur(self):
        for text in (JS, (TANK / "page.html").read_text()):
            self.assertNotIn("backdrop-filter", text)
            self.assertNotRegex(text, r"filter:\s*blur")


class Serving(unittest.TestCase):
    def test_static_files_and_nothing_else(self):
        class NoIo:
            def read_level(self): return None
            def read_stop(self): return None
            def read_outputs(self): return None
        srv = web.ThreadingHTTPServer(("127.0.0.1", 0), web.make_handler(NoIo(), "<html></html>"))
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        try:
            for path, name in web.STATIC.items():
                with urllib.request.urlopen(base + path) as r:
                    self.assertTrue(r.headers["Content-Type"].startswith("text/javascript"), path)
                    self.assertEqual(r.read(), (TANK / name).read_bytes())
            for path in ("/web.py", "/vendor/LICENSE", "/../tank.toml", "/hmi3d.js/x"):
                with self.assertRaises(urllib.error.HTTPError) as err:
                    urllib.request.urlopen(base + path)
                self.assertEqual(err.exception.code, 404, path)
        finally:
            srv.shutdown()
            srv.server_close()


@unittest.skipUnless(shutil.which("node"), "node not installed")
class SceneState(unittest.TestCase):
    def test_node_scene_tests(self):
        run = subprocess.run(["node", "--test", str(TANK / "tests" / "hmi3d-state.test.mjs")],
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(run.returncode, 0, run.stdout[-2000:] + run.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
