#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Screenshots and checks of the Pages site (landing page + hosted replay): python3 pages-shots.py OUT_DIR

Serves docs/ from a local static server (what GitHub Pages serves), then:
  Landing hero replay (every engine): the reading counter must move, then Pause must hold it
  Chromium 1440 px: landing-fold.png (first screen), landing.png; the replay: waits for readings, presses "CPU hog run", then "Normal run",
    shows the 3D view -> replay-1440.png
  WebKit, iPhone 13 profile: landing-fold-390.png, landing-390.png; replay-390.png after pressing Pause
  WebKit at 320 px: landing-320.png; landing and replay, after scrolling to the end: the page must not be wider than the screen
Every press is a step in OUT_DIR/laporan.json (ok true/false). Exit 1 on any failed step.
Needs Playwright for Python with Chromium and WebKit (a host tool; run it through the browser-test queue).
"""
import functools
import http.server
import json
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

DOCS = Path(__file__).resolve().parent.parent / "docs"
WAIT_READINGS_MS = 20000


def serve():
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *_args):
            pass

    handler = functools.partial(Quiet, directory=str(DOCS))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


class Report:
    def __init__(self):
        self.steps = []

    def step(self, name, fn):
        try:
            ok = fn() is not False
            err = None
        except Exception as exc:  # a failed press or wait is a failed step, not a crash
            ok, err = False, str(exc).splitlines()[0]
        self.steps.append({"step": name, "ok": ok, **({"error": err} if err else {})})
        return ok


def reading(page, at_least):
    """Wait until the replay shows reading N or later."""
    page.wait_for_function(
        "(n) => { const m = (document.getElementById('updated').textContent || '').match(/(\\d+)/);"
        " return m && Number(m[1]) >= n; }", arg=at_least, timeout=WAIT_READINGS_MS)


def hud_count(page):
    m = (page.text_content("#hud-step") or "").split()
    return int(m[1]) if len(m) > 1 and m[1].isdigit() else -1


def hud_moves(page):
    """The landing replay counter goes up by itself, then Pause holds it. The replay only runs on screen."""
    page.locator("#hud-canvas").scroll_into_view_if_needed()
    page.wait_for_function("() => /\\d/.test(document.getElementById('hud-step').textContent)", timeout=WAIT_READINGS_MS)
    first = hud_count(page)
    page.wait_for_function("(n) => { const m = document.getElementById('hud-step').textContent.split(' ');"
                           " return Number(m[1]) !== n; }", arg=first, timeout=WAIT_READINGS_MS)
    if not press(page, "#hud-play"):
        return False
    held = hud_count(page)
    page.wait_for_timeout(2500)
    return hud_count(page) == held


def overflow(page):
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(300)
    return page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")


def press(page, selector):
    page.click(selector)
    page.wait_for_timeout(300)
    return page.get_attribute(selector, "aria-pressed") == "true"


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    srv, base = serve()
    r = Report()
    errors = []
    with sync_playwright() as p:
        chromium = p.chromium.launch()
        page = chromium.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda e: errors.append(f"chromium: {e}"))
        r.step("chromium-landing-load", lambda: page.goto(base + "/").ok)
        r.step("chromium-landing-replay-moves", lambda: hud_moves(page))
        r.step("chromium-landing-fold", lambda: page.screenshot(path=str(out / "landing-fold.png")))
        r.step("chromium-landing-shot", lambda: page.screenshot(path=str(out / "landing.png"), full_page=True))
        r.step("click-replay-link", lambda: (page.click("a.go"), page.wait_for_url("**/demo/index.html"))[1] is None)
        r.step("wait-readings-normal", lambda: reading(page, 5))
        r.step("click-hog-run", lambda: press(page, "[data-recording=hog]"))
        r.step("wait-readings-hog", lambda: reading(page, 4))
        r.step("hog-shows-not-recorded", lambda: "recording" in page.text_content("#wd-text"))
        r.step("click-normal-run", lambda: press(page, "[data-recording=normal]"))
        r.step("wait-readings-normal-again", lambda: reading(page, 8))
        r.step("click-3d-view", lambda: page.is_visible("#view-switch") and press(page, "#view-switch [data-view='3d']"))
        r.step("chromium-replay-shot", lambda: page.screenshot(path=str(out / "replay-1440.png")))
        chromium.close()

        webkit = p.webkit.launch()
        ctx = webkit.new_context(**p.devices["iPhone 13"])
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(f"webkit: {e}"))
        r.step("webkit-landing-load", lambda: page.goto(base + "/").ok)
        r.step("webkit-landing-replay-moves", lambda: hud_moves(page))
        r.step("webkit-landing-fold", lambda: page.screenshot(path=str(out / "landing-fold-390.png")))
        r.step("webkit-landing-shot", lambda: page.screenshot(path=str(out / "landing-390.png"), full_page=True))
        r.step("webkit-390-landing-no-overflow", lambda: overflow(page) <= 0)
        r.step("webkit-replay-load", lambda: page.goto(base + "/demo/").ok)
        r.step("webkit-wait-readings", lambda: reading(page, 6))
        r.step("webkit-click-pause", lambda: press(page, "#replay-play"))
        r.step("webkit-replay-shot", lambda: page.screenshot(path=str(out / "replay-390.png"), full_page=True))
        ctx.close()
        for name, path in (("landing", "/"), ("replay", "/demo/")):
            ctx = webkit.new_context(viewport={"width": 320, "height": 640})
            page = ctx.new_page()
            page.goto(base + path)
            if name == "replay":
                reading(page, 2)
            else:
                page.wait_for_timeout(1500)
                r.step("webkit-320-landing-shot", lambda: page.screenshot(path=str(out / "landing-320.png"), full_page=True))
            r.step(f"webkit-320-{name}-no-overflow", lambda: overflow(page) <= 0)
            ctx.close()
        webkit.close()
    srv.shutdown()
    for e in errors:
        r.steps.append({"step": "page-error", "ok": False, "error": e})
    (out / "laporan.json").write_text(json.dumps(r.steps, indent=1) + "\n")
    bad = [s for s in r.steps if not s["ok"]]
    for s in r.steps:
        print(("ok   " if s["ok"] else "FAIL ") + s["step"] + (f": {s['error']}" if "error" in s else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
