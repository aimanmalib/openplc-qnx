#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Screenshots and width checks of the generated codelab pages: python3 codelab-shots.py OUT_DIR

Serves docs/ on a free local port, then: Chromium at 1280 px (top of the page and one step further
down), WebKit with the iPhone 13 profile and WebKit at 320 px. On every page and size the page must
not be wider than the screen after scrolling to the end, and on the narrow sizes the step list must
start folded and open on tap. Exit 1 on any problem. Needs Playwright for Python with Chromium and
WebKit (a host tool for this check; the pages themselves need nothing).
"""
import functools
import http.server
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

DOCS = Path(__file__).resolve().parent.parent / "docs"
PAGES = {"index": "index.html", "codelab-en": "codelab/en/index.html", "codelab-ms": "codelab/ms/index.html",
         "safe-en": "codelab/en/resmgr-safe-state/index.html", "safe-ms": "codelab/ms/resmgr-safe-state/index.html"}


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args):
        pass


def serve():
    handler = functools.partial(QuietHandler, directory=str(DOCS))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}/"


def overflow(page):
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(300)
    return page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")


def check(page, base, tag, out, problems, narrow):
    for name, path in PAGES.items():
        page.goto(base + path)
        page.wait_for_load_state("networkidle")
        page.screenshot(path=str(out / f"{name}-{tag}.png"))
        if name == "codelab-en":
            if narrow:
                if page.evaluate("document.querySelector('.toc').open"):
                    problems.append(f"{tag}: step list is open on a narrow screen")
                page.click(".toc summary")
                if not page.evaluate("document.querySelector('.toc').open"):
                    problems.append(f"{tag}: step list did not open on tap")
            page.goto(base + path + "#step-6")
            page.wait_for_timeout(500)
            page.screenshot(path=str(out / f"{name}-{tag}-step6.png"))
        extra = overflow(page)
        if extra > 0:
            problems.append(f"{tag} {name}: page is {extra}px wider than the screen")


def main(out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    server, base = serve()
    problems = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            check(browser.new_page(viewport={"width": 1280, "height": 900}), base, "1280", out, problems, False)
            browser.close()
            webkit = p.webkit.launch()
            ctx = webkit.new_context(**p.devices["iPhone 13"])
            check(ctx.new_page(), base, "390", out, problems, True)
            ctx = webkit.new_context(viewport={"width": 320, "height": 640}, is_mobile=True, has_touch=True)
            check(ctx.new_page(), base, "320", out, problems, True)
            webkit.close()
    finally:
        server.shutdown()
    for line in problems:
        print("FAIL", line)
    print("ok" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
