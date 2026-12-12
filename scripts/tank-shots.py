#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Screenshots and width checks of the tank page: python3 tank-shots.py BASE_URL OUT_DIR

Chromium at 1280 px -> tank-1280.png; WebKit with the iPhone 13 profile -> tank-390.png; WebKit at
320 px, both languages, after scrolling: the page must not be wider than the screen. Those three show the
flat 2D drawing (the codelab describes it); the same pages in the 3D view (ADR 0049) -> tank-3d-1280.png and
tank-3d-390.png, and the 320 px width check runs in both views. A page without the 2D/3D switch (no WebGL)
is a problem. The 1280 and
iPhone shots wait TANK_TREND_WAIT_S seconds (default 30) so the level trend has a history to show. Needs Playwright
for Python with Chromium and WebKit (a host tool for this check; the demo itself is stdlib only).
"""
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright


def settle(page, lang):
    page.wait_for_function("document.querySelector('#level').textContent !== '—'", timeout=15000)
    page.click(f"[data-lang={lang}]")
    page.wait_for_timeout(700)


def fill_trend(page):
    page.wait_for_timeout(1000 * int(os.environ.get("TANK_TREND_WAIT_S", "30")))


def view(page, name):
    """Switch the plant drawing; False when the page has no 3D view (the switch stays hidden without WebGL)."""
    if not page.is_visible("#view-switch"):
        return False
    page.click(f"#view-switch [data-view='{name}']")
    page.wait_for_timeout(900)
    return page.evaluate("document.querySelector('.vessel').dataset.view") == name


def overflow(page):
    page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
    page.wait_for_timeout(200)
    return page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")


def main(base, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    problems = []
    with sync_playwright() as p:
        chromium = p.chromium.launch()
        page = chromium.new_page(viewport={"width": 1280, "height": 860})
        page.goto(base + "/")
        settle(page, "en")
        fill_trend(page)
        if not view(page, "3d"):
            problems.append("Chromium 1280: no 3D view")
        page.screenshot(path=str(out / "tank-3d-1280.png"))
        view(page, "2d")
        page.screenshot(path=str(out / "tank-1280.png"))
        chromium.close()
        webkit = p.webkit.launch()
        phone = webkit.new_context(**p.devices["iPhone 13"])
        page = phone.new_page()
        page.goto(base + "/")
        settle(page, "en")
        fill_trend(page)
        if not view(page, "3d"):
            problems.append("iPhone 13: no 3D view")
        page.screenshot(path=str(out / "tank-3d-390.png"))
        view(page, "2d")
        page.screenshot(path=str(out / "tank-390.png"), full_page=True)
        for lang in ("en", "ms"):
            settle(page, lang)
            if overflow(page) > 0:
                problems.append(f"iPhone 13 {lang}: page wider than the screen")
        narrow = webkit.new_context(viewport={"width": 320, "height": 640}, is_mobile=True, has_touch=True)
        page = narrow.new_page()
        page.goto(base + "/")
        for name in ("3d", "2d"):
            view(page, name)
            for lang in ("en", "ms"):
                settle(page, lang)
                extra = overflow(page)
                if extra > 0:
                    problems.append(f"320 px {name} {lang}: {extra} px wider than the screen")
        page.screenshot(path=str(out / "tank-320-ms.png"), full_page=True)
        webkit.close()
    for line in problems:
        print("FAIL", line)
    print(f"screenshots in {out}; {len(problems)} width problems")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
