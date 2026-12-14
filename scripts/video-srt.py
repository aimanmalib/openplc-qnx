#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""video-srt.py: write the captions of the built demo video as SubRip (.srt).

Reads the caption clips that the video build step wrote into video/index.html (their times come from the voice) and
writes docs/hantar/sari-kata.srt, so the caption file for an upload matches the real video.
Usage: python3 scripts/video-srt.py [index.html] [out.srt]
"""
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAP = re.compile(r'<div id="cap-[^"]+" class="clip cap" data-start="([\d.]+)" data-duration="([\d.]+)"[^>]*>'
                 r"<span>(.*?)</span></div>", re.S)


def captions(page):
    """index.html text → [(start s, end s, text)] in time order."""
    out = [(float(s), float(s) + float(d), html.unescape(t).strip()) for s, d, t in CAP.findall(page)]
    return sorted(out)


def stamp(t):
    ms = int(round(t * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def srt(caps):
    return "".join("%d\n%s --> %s\n%s\n\n" % (i, stamp(a), stamp(b), t) for i, (a, b, t) in enumerate(caps, 1))


def main(argv):
    src = Path(argv[1]) if len(argv) > 1 else ROOT / "video" / "index.html"
    dst = Path(argv[2]) if len(argv) > 2 else ROOT / "docs" / "hantar" / "sari-kata.srt"
    caps = captions(src.read_text(encoding="utf-8"))
    if not caps:
        sys.exit("video-srt: no captions in %s (run the video build step first)" % src)
    dst.write_text(srt(caps), encoding="utf-8")
    print("%s: %d captions, last ends at %s" % (dst.name, len(caps), stamp(caps[-1][1])))


if __name__ == "__main__":
    main(sys.argv)
