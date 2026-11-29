#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Turn the JSON results of tests/e2e/t3.py into a Markdown report (stdlib only).

  t3report.py --results t3.json --title TITLE --uname "..." --upstream "tag sha" --repo SHA \
      [--runtime-log runtime.log] [--generated "YYYY-MM-DD HH:MM:SSZ"] > T3.md

The same script renders the QNX run later; nothing in it is Linux specific.
"""
import argparse
import datetime as _dt
import json
import sys

LOG_TAIL = 12
DETAIL_MAX = 220


def cell(text, limit=DETAIL_MAX):
    line = " ".join(str(text).split()).replace("|", "\\|")
    return line if len(line) <= limit else line[: limit - 1] + "…"


def render(results, title, uname, upstream, repo, generated, log_lines=()):
    steps = results.get("steps", [])
    passed = sum(1 for s in steps if s.get("ok"))
    out = [
        f"# {title}",
        "",
        "Educational prototype, not for controlling real machinery.",
        "",
        f"- uname: `{uname}`",
        f"- upstream: `{upstream}`",
        f"- repo: `{repo}`",
        f"- program MD5: `{results.get('payload_md5', 'unknown')}`",
        f"- generated: {generated}",
        f"- result: **{passed} of {len(steps)} steps passed**"
        + ("" if steps and passed == len(steps) else " (see FAIL rows)"),
        "",
        "| # | Step | Result | Detail |",
        "|---|---|---|---|",
    ]
    for s in steps:
        out.append(f"| {s.get('id')} | {cell(s.get('step'))} | {'PASS' if s.get('ok') else 'FAIL'} | {cell(s.get('detail'))} |")
    if log_lines:
        out += ["", f"Runtime log, last {len(log_lines)} lines:", "", "```"]
        out += [line.rstrip() for line in log_lines]
        out.append("```")
    return "\n".join(out) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--results", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--uname", required=True)
    parser.add_argument("--upstream", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--runtime-log")
    parser.add_argument("--generated",
                        default=_dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ"))
    args = parser.parse_args(argv)
    with open(args.results, encoding="utf-8") as fh:
        results = json.load(fh)
    lines = []
    if args.runtime_log:
        with open(args.runtime_log, encoding="utf-8", errors="replace") as fh:
            lines = fh.read().splitlines()[-LOG_TAIL:]
    sys.stdout.write(render(results, args.title, args.uname, args.upstream, args.repo, args.generated, lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
