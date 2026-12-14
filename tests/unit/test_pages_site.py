# SPDX-License-Identifier: GPL-3.0-only
"""The Pages site (slice L8, ADR 0059): landing page docs/index.html and the hosted replay docs/demo/."""
import contextlib
import hashlib
import importlib.util
import io
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


landing = load("landing", "landing.py")
demo_static = load("demo_static", "demo-static.py")
demo_record = load("demo_record", "demo-record.py")


def quiet(fn, *args):
    with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
        return fn(*args)


class Landing(unittest.TestCase):
    page = (REPO / "docs" / "index.html").read_text()

    def test_committed_page_is_current(self):
        self.assertEqual(quiet(landing.main, ["--check"]), 0, "run scripts/landing.py")

    def test_every_result_on_the_page_comes_from_its_results_file(self):
        conf = json.loads((REPO / "codelab" / "site" / "landing.json").read_text())
        rows = landing.proof_rows(conf)
        self.assertEqual(len(rows), len(conf["proof"]))
        for _test, result, file in rows:
            self.assertIn(f"<td>{result}</td>", self.page)
            self.assertIn(f"blob/main/{file}", self.page)

    def test_a_pattern_that_no_longer_matches_stops_the_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "r.md").write_text("nothing counted here\n")
            conf = {"proof": [{"test": "t", "file": "r.md", "pattern": r"(\d+) of (\d+) passed", "result": "{0} of {1}"}]}
            with self.assertRaises(landing.BuildError):
                landing.proof_rows(conf, Path(tmp))

    def test_share_card_and_icons(self):
        base = json.loads((REPO / "codelab" / "site" / "landing.json").read_text())["site_url"]
        self.assertIn(f'<meta property="og:image" content="{base}img/og.png">', self.page)
        self.assertTrue(base.startswith("https://"))
        self.assertIn('<meta name="twitter:card" content="summary_large_image">', self.page)
        self.assertIn('rel="icon"', self.page)
        self.assertLessEqual((REPO / "docs" / "img" / "og.png").stat().st_size, landing.OG_MAX)
        for m in re.finditer(r'(?:src|href)="(img/[^"]+)"', self.page):
            self.assertTrue((REPO / "docs" / m.group(1)).is_file(), m.group(1))

    def test_headline_numbers_come_from_the_results(self):
        conf = json.loads((REPO / "codelab" / "site" / "landing.json").read_text())
        values = landing.facts(conf)
        h1 = re.search(r'<h1 id="hero-title">(.*?)</h1>', self.page, re.S).group(1)
        words = re.sub(r"<[^>]+>", "", h1)
        for line in conf["headline"]:
            self.assertIn(line.format(**values), words)
        for name in re.findall(r"\{(\w+)\}", " ".join(conf["headline"])):
            self.assertRegex(values[name], r"^\d+$", name)

    def test_a_fact_that_no_longer_matches_stops_the_build(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "r.md").write_text("under the hog: nothing counted\n")
            conf = {"facts": [{"file": "r.md", "pattern": r"late scans: (\d+) of (\d+)", "names": ["late", "scans"]}]}
            with self.assertRaises(landing.BuildError):
                landing.facts(conf, Path(tmp))

    def test_hero_replay_plays_the_hog_recording_on_its_own(self):
        cfg = json.loads(re.search(r'<script type="application/json" id="hud-config">(.*?)</script>', self.page, re.S).group(1))
        self.assertEqual(cfg["recording"], "demo/data/hog.jsonl")
        self.assertTrue((REPO / "docs" / cfg["recording"]).is_file())
        self.assertGreater(cfg["step_ms"], 0)
        self.assertGreater(cfg["max_level"], 0)
        self.assertLess(self.page.index('id="hud-canvas"'), self.page.index('class="wrap record"'))  # first screen
        self.assertIn('id="hud-play"', self.page)
        self.assertIn("prefers-reduced-motion", self.page)

    def test_no_animated_blur_and_fonts_are_shipped(self):
        css = re.search(r"<style>(.*?)</style>", self.page, re.S).group(1)
        self.assertNotIn("backdrop-filter", css)
        self.assertNotIn("filter:", css)
        for m in re.finditer(r'url\("(fonts/[^"]+)"\)', css):
            self.assertTrue((REPO / "docs" / m.group(1)).is_file(), m.group(1))
        self.assertTrue((REPO / "docs" / "fonts" / "OFL-figtree.txt").is_file())

    def test_links_reach_the_replay_the_codelabs_and_the_video(self):
        self.assertIn('href="demo/index.html"', self.page)
        self.assertIn('href="codelab/en/index.html"', self.page)
        self.assertIn('href="codelab/ms/resmgr-safe-state/index.html"', self.page)
        vid = json.loads((REPO / "video" / "TERBIT.json").read_text())["youtube"]
        self.assertIn(f"https://youtu.be/{vid}", self.page)

    def test_no_timing_words(self):
        text = re.sub(r"<[^>]+>", " ", re.sub(r"<style>.*?</style>", "", self.page, flags=re.S))  # words, not lang="ms"
        for word in ("ms", "µs", "jitter", "latency", "benchmark"):
            self.assertIsNone(re.search(rf"\b{word}\b", text), word)


class Replay(unittest.TestCase):
    def test_committed_replay_is_current(self):
        self.assertEqual(quiet(demo_static.main, ["--check"]), 0, "run scripts/demo-static.py")

    def test_page_loads_only_relative_scripts_and_carries_its_recordings(self):
        page = (REPO / "docs" / "demo" / "index.html").read_text()
        self.assertNotIn('src="/', page)
        conf = json.loads(re.search(r'<script type="application/json" id="replay-config">(.*?)</script>', page).group(1))
        self.assertEqual([r["id"] for r in conf["recordings"]], ["normal", "hog"])
        for r in conf["recordings"]:
            self.assertGreater(demo_static.check_recording((REPO / "docs" / "demo" / r["file"]).read_text(), r["file"]), 0)
        self.assertLess(page.index("dist/replay.js"), page.index("const SOURCE"))

    def test_replay_page_has_an_icon_and_an_absolute_share_card(self):
        page = (REPO / "docs" / "demo" / "index.html").read_text()
        img = re.search(r'<meta property="og:image" content="([^"]+)">', page).group(1)
        self.assertTrue(img.startswith("https://"), img)
        base = json.loads((REPO / "codelab" / "site" / "landing.json").read_text())["site_url"]
        local = REPO / "docs" / img.removeprefix(base)
        self.assertLessEqual(local.stat().st_size, demo_static.SHARE_MAX)
        self.assertIn('<meta property="og:title"', page)
        self.assertIn('<meta name="twitter:card" content="summary_large_image">', page)
        icon = re.search(r'<link rel="icon"[^>]* href="([^"]+)"', page).group(1)
        self.assertTrue((REPO / "docs" / "demo" / icon).resolve().is_file(), icon)

    def test_vendored_copy_carries_its_pin_and_licence(self):
        vendor = REPO / "docs" / "demo" / "dist" / "vendor"
        pin = json.loads((vendor / "SUMBER.json").read_text())
        self.assertEqual(pin["lesen"], "MIT")
        self.assertIn("three-hmi.min.js", pin["fail"])
        for rel, digest in pin["fail"].items():
            self.assertEqual(hashlib.sha256((vendor / rel).read_bytes()).hexdigest(), digest, rel)

    def test_a_recording_with_a_time_is_refused(self):
        with self.assertRaises(demo_static.BuildError):
            demo_static.check_recording('{"kind": "x"}\n{"n": 0, "level": 1, "age_s": 3}\n', "x")
        with self.assertRaises(demo_static.BuildError):
            demo_static.check_recording('{"kind": "x"}\n{"n": 1, "level": 1}\n', "x")

    def test_every_replay_word_exists_in_both_languages(self):
        teks = json.loads((REPO / "demo" / "tank" / "teks.json").read_text())
        keys = {k for k in teks["en"] if k.startswith("replay_")} | {"not_recorded"}
        self.assertGreaterEqual(len(keys), 12)
        for k in keys:
            self.assertTrue(teks["en"].get(k) and teks["ms"].get(k), k)


class Recorder(unittest.TestCase):
    def state(self, **kw):
        s = {"level": 500, "stop": False, "pump": True, "alarm": False, "runtime": "RUNNING",
             "watchdog": {"state": "armed", "safe": False, "trips": 0},
             "advisor": {"key": "filling", "age_s": 2, "text": {"en": "e", "ms": "m"}, "source": {"en": "rule"}}}
        s.update(kw)
        return s

    def test_clean_drops_ages_and_counters(self):
        row = demo_record.clean(self.state())
        self.assertNotIn("age_s", row["advisor"])
        self.assertEqual(row["watchdog"], {"state": "armed", "safe": False})
        self.assertIsNone(demo_record.clean({})["watchdog"])

    def rows(self, held_pump):
        out = []
        for n in range(6):
            held = 2 <= n < 4
            out.append(dict(n=n, **demo_record.clean(self.state(
                stop=held, pump=held_pump if held and n > 2 else n % 2 == 0))))
        return out

    def test_checks_pass_on_a_good_run(self):
        self.assertTrue(all(ok for ok, _, _ in demo_record.checks(self.rows(False), 2, 4)))

    def test_pump_on_while_stop_held_fails(self):
        results = demo_record.checks(self.rows(True), 2, 4)
        self.assertFalse(results[-1][0])


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Player(unittest.TestCase):
    def test_node_replay_tests(self):
        run = subprocess.run(["node", "--test", str(REPO / "demo" / "tank" / "tests" / "replay.test.mjs")],
                             capture_output=True, text=True, timeout=120)
        self.assertEqual(run.returncode, 0, run.stdout[-2000:] + run.stderr[-2000:])

    def test_landing_replay_reads_the_recording(self):
        js = (
            "const h = require(process.argv[1]);"
            "const r = h.parse(require('fs').readFileSync(process.argv[2], 'utf8'));"
            "if (r.head.kind !== 'hog' || !r.rows.length || r.rows.some((x, i) => x.n !== i)) process.exit(3);"
            "if (h.fill('Reading {n} of {total}', {n: 2, total: 40}) !== 'Reading 2 of 40') process.exit(4);"
            "if (h.fill('{x}', {}) !== '{x}') process.exit(5);")
        run = subprocess.run(["node", "-e", js, str(REPO / "codelab" / "site" / "landing-hud.js"),
                              str(REPO / "docs" / "demo" / "data" / "hog.jsonl")], capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
