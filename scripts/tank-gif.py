#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Animated GIF of the live tank page: python3 tank-gif.py BASE_URL OUT.gif [options]

Takes a Chromium screenshot of the page every --every-ms for --seconds, then joins the frames
with ffmpeg (two-pass palette) into a GIF played back --speed times faster. Fails when the GIF is
larger than --max-mb (the README limit) or when the page never shows a level. Host tool only:
needs Playwright for Python with Chromium, and ffmpeg on PATH.
Educational prototype, not for controlling real machinery.
"""
import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def parse(argv):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("base")
    p.add_argument("out")
    p.add_argument("--seconds", type=float, default=24.0, help="how long to record (one pump cycle is about 20 s)")
    p.add_argument("--every-ms", type=int, default=500, help="time between frames; the page polls every 500 ms")
    p.add_argument("--speed", type=float, default=2.0, help="playback speed-up")
    p.add_argument("--width", type=int, default=960, help="browser width; the GIF keeps this width")
    p.add_argument("--height", type=int, default=600)
    p.add_argument("--max-mb", type=float, default=5.0)
    return p.parse_args(argv)


def ffmpeg_cmds(frames, fps, width, palette, out):
    """The two ffmpeg passes: build one palette for all frames, then encode with it."""
    src = ["-framerate", f"{fps:g}", "-i", str(Path(frames) / "f%04d.png")]
    scale = f"scale={width}:-1:flags=lanczos"
    return [
        ["ffmpeg", "-loglevel", "error", "-y", *src, "-vf", f"{scale},palettegen=stats_mode=diff", str(palette)],
        ["ffmpeg", "-loglevel", "error", "-y", *src, "-i", str(palette),
         "-lavfi", f"{scale}[x];[x][1:v]paletteuse=dither=bayer:bayer_scale=5", "-loop", "0", str(out)],
    ]


def record(base, frames, args):
    from playwright.sync_api import sync_playwright

    count = max(2, int(args.seconds * 1000 / args.every_ms))
    levels = set()
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": args.width, "height": args.height})
        page.goto(base + "/")
        page.wait_for_function("document.querySelector('#level').textContent !== '—'", timeout=15000)
        page.click("[data-lang=en]")
        for i in range(count):
            page.screenshot(path=str(Path(frames) / f"f{i:04d}.png"))
            levels.add(page.text_content("#level"))
            page.wait_for_timeout(args.every_ms)
        browser.close()
    return count, levels


def main(argv):
    args = parse(argv)
    if not shutil.which("ffmpeg"):
        print("FAIL ffmpeg is not on PATH")
        return 1
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        count, levels = record(args.base, work, args)
        fps = 1000 / args.every_ms * args.speed
        for cmd in ffmpeg_cmds(work, fps, args.width, Path(work) / "palette.png", out):
            subprocess.run(cmd, check=True)
    size_mb = out.stat().st_size / 1_000_000
    print(f"{out.name}: {count} frames, {len(levels)} different level readings, {size_mb:.2f} MB")
    if len(levels) < 3:
        print("FAIL the level did not move while recording")
        return 1
    if size_mb > args.max_mb:
        print(f"FAIL larger than {args.max_mb:g} MB")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
