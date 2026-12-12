#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Check the output of a codelab run, step by step, against the expected lines of the page.

The output is what the script from `codelab-arahan.py --emit` printed: every block starts with a
line "== step N: title (line L)". The expectation file maps a step number to a list of Python
regular expressions; each must match a later output line of that step than the one before it.
Prints one PASS or FAIL line per step and exits 1 when any step fails or a step has no output.

    codelab-expect.py <expect.json> <output.log>
"""
import json
import re
import sys

STEP = re.compile(r"^== step (\d+): (.*?) \(line \d+\)$")


def split_steps(text, titles=None):
    """{step number: [output lines]} of an emitted codelab script's output; fills titles {step: title}."""
    steps, current = {}, None
    for line in text.splitlines():
        mark = STEP.match(line)
        if mark:
            current = steps.setdefault(int(mark.group(1)), [])
            if titles is not None:
                titles[int(mark.group(1))] = mark.group(2)
        elif current is not None:
            current.append(line.rstrip("\r"))
    return steps


def check_step(lines, patterns):
    """None when every pattern matches a line, in order; otherwise the first pattern that did not."""
    at = 0
    for pattern in patterns:
        regex = re.compile(pattern)
        while at < len(lines) and not regex.search(lines[at]):
            at += 1
        if at == len(lines):
            return pattern
        at += 1
    return None


def check(expect, text):
    """(report lines, ok) for the output text against the expectation dict."""
    titles = {}
    steps = split_steps(text, titles)
    report, ok = [], True
    for key, patterns in sorted(expect["steps"].items(), key=lambda kv: int(kv[0])):
        n = int(key)
        if n not in steps:
            report.append(f"FAIL step {n}: no output")
            ok = False
            continue
        missing = check_step(steps[n], patterns)
        if missing is None:
            report.append(f"PASS step {n} ({titles[n]}): {len(patterns)} expected lines")
        else:
            report.append(f"FAIL step {n} ({titles[n]}): nothing matches {missing!r}")
            ok = False
    return report, ok


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 2:
        print(__doc__.strip().splitlines()[-1].strip(), file=sys.stderr)
        return 2
    with open(args[0], encoding="utf-8") as f:
        expect = json.load(f)
    with open(args[1], encoding="utf-8") as f:
        report, ok = check(expect, f.read())
    print("\n".join(report))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
