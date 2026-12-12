#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""The opening scene of the demo video, from the readings recorded under the CPU hog (ADR 0057).

    python3 scripts/video-hog.py            write the chart into video/filem.json ("teks" hog_* keys)
    python3 scripts/video-hog.py --check    exit 1 when video/filem.json does not match the record

Input: results/qnx/hog-record.jsonl, written by scripts/qnx-cpuhog.sh (demo/tank/tests/hog_watch.py --record):
one header line, then one /dev/openplc reading per sample under the hog. Output: SVG geometry for the tank
level (a polyline), the pump-on stretches (one SVG path), the band marks and the counts the scene prints.
Values only, no clock (QDL 4.6(i)). Educational prototype, not for controlling real machinery.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RECORD = ROOT / "results" / "qnx" / "hog-record.jsonl"
FILM = ROOT / "video" / "filem.json"
W, H, FULL = 1000, 420, 1000  # chart box in SVG units; the tank's level is read "of 1000"


def load(path):
    lines = [json.loads(x) for x in Path(path).read_text(encoding="utf-8").splitlines() if x.strip()]
    head, rows = lines[0], lines[1:]
    if head.get("kind") != "hog" or not rows:
        raise ValueError("%s: not a hog record" % path)
    return head, rows


def y(level):
    return round(H - level * H / FULL, 1)


def chart(head, rows):
    n = len(rows)
    xs = [round(i * W / (n - 1), 1) if n > 1 else 0.0 for i in range(n)]
    pts = " ".join("%s,%s" % (x, y(r["level"])) for x, r in zip(xs, rows) if r["level"] is not None)
    step = W / max(n - 1, 1)
    pump = []
    i = 0
    while i < n:  # one rectangle per run of pump-on readings
        if rows[i]["pump"] == 1:
            j = i
            while j + 1 < n and rows[j + 1]["pump"] == 1:
                j += 1
            pump.append("M%s 0h%sv18H%sZ" % (xs[i], round((j - i) * step + step / 2, 1), xs[i]))
            i = j + 1
        else:
            i += 1
    levels = [r["level"] for r in rows if r["level"] is not None]
    running = sum(r["plc"] == "RUNNING" for r in rows)
    return {
        "hog_line": pts,
        "hog_pump": " ".join(pump),
        "hog_low_y": str(y(head["low"])),
        "hog_high_y": str(y(head["high"])),
        "hog_low": str(head["low"]),
        "hog_high": str(head["high"]),
        "hog_n": str(head["hogs"]),
        "hog_prio": str(head["priority"]),
        "hog_rest": head["rest"],
        "hog_readings": str(n),
        "hog_running": "%d of %d" % (running, n),
        "hog_alarm": str(sum(r["alarm"] == 1 for r in rows)),
        "hog_range": "%d..%d" % (min(levels), max(levels)),
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true", help="only compare video/filem.json with the record")
    a = p.parse_args(argv)
    keys = chart(*load(RECORD))
    film = json.loads(FILM.read_text(encoding="utf-8"))
    if a.check:
        bad = sorted(k for k, v in keys.items() if film["teks"].get(k) != v)
        if bad:
            print("video/filem.json differs from %s: %s" % (RECORD.name, ", ".join(bad)), file=sys.stderr)
        return 1 if bad else 0
    film["teks"].update(keys)
    FILM.write_text(json.dumps(film, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print("video/filem.json: %s readings, level %s, plc RUNNING %s" % (keys["hog_readings"], keys["hog_range"],
                                                                      keys["hog_running"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
