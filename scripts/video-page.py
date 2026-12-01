#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Record a web page as a 1080p WebM clip for the demo video (slice P22).

Used by scripts/qnx-video-takes.sh for the tank page served by the QNX target, and for the codelab
pages. Run through the host's browser-test queue. With --scroll the page scrolls slowly to the end.
Educational prototype, not for controlling real machinery.
"""
import argparse
import shutil
import sys
import tempfile
from pathlib import Path


def parse(argv):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("url")
    p.add_argument("out", help="output .webm")
    p.add_argument("--seconds", type=float, default=30.0, help="how long to record")
    p.add_argument("--width", type=int, default=1920)
    p.add_argument("--height", type=int, default=1080)
    p.add_argument("--wait-for", help="CSS selector that must have text other than an em dash before recording")
    p.add_argument("--click", help="CSS selector to click once the page is ready (for example the EN switch)")
    p.add_argument("--scroll", action="store_true", help="scroll to the end of the page over the recording")
    return p.parse_args(argv)


def scroll_steps(seconds, every_ms=100):
    """How many scroll steps fit in the recording, leaving one second still at each end."""
    return max(1, int((seconds - 2) * 1000 / every_ms))


def main(argv):
    args = parse(argv)
    from playwright.sync_api import sync_playwright

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    size = {"width": args.width, "height": args.height}
    with tempfile.TemporaryDirectory() as work, sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(viewport=size, record_video_dir=work, record_video_size=size)
        page = ctx.new_page()
        page.goto(args.url)
        if args.wait_for:
            page.wait_for_function(
                "s => { const e = document.querySelector(s); return e && e.textContent.trim() !== '—' }",
                arg=args.wait_for, timeout=20000)
        if args.click:
            page.click(args.click)
        if args.scroll:
            steps = scroll_steps(args.seconds)
            page.wait_for_timeout(1000)
            for i in range(1, steps + 1):
                page.evaluate("f => window.scrollTo(0, f * (document.body.scrollHeight - innerHeight))", i / steps)
                page.wait_for_timeout(100)
            page.wait_for_timeout(1000)
        else:
            page.wait_for_timeout(args.seconds * 1000)
        video = page.video
        ctx.close()
        browser.close()
        shutil.move(video.path(), out)
    print(f"{out.name}: {args.seconds:g} s at {args.width}x{args.height}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
