#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Turn results/qnx/serangan.log (scripts/qnx-attack.sh) into the Markdown table results/qnx/serangan.md.

    python3 scripts/attack-table.py results/qnx/serangan.log > results/qnx/serangan.md

One row per attack: role, what it tried, the expected result (refused), the result and the errno
name or HTTP code the target gave. Then the checks run after the attacks. Every value comes from the
log; nothing is typed here. Educational prototype, not for controlling real machinery.
"""

import re
import sys

ROLE = re.compile(r"^## (attacker|advisor|runtime)\b(.*)$")


def parse(text):
    header, cases, checks, role, who = [], [], [], None, {}
    for line in text.splitlines():
        if line.startswith("# uname -a:") or line.startswith("# repo:") or line.startswith("# upstream:"):
            header.append(line[2:])
        m = ROLE.match(line)
        if m:
            role = m.group(1)
            who[role] = m.group(2).lstrip(": ").strip()
            continue
        if line.startswith("CASE\t"):
            _, name, result, detail, tried = line.split("\t", 4)
            cases.append((role, name, tried, result, detail))
        elif line.startswith(("PASS ", "FAIL ")):
            checks.append(line)
    return header, cases, checks, who


def render(text):
    header, cases, checks, who = parse(text)
    refused = sum(1 for c in cases if c[3] == "refused")
    out = [
        "# Attack matrix on the QNX target",
        "",
        "Made by `scripts/qnx-attack.sh` from `results/qnx/serangan.log` (ADR 0041). The service runs",
        "without root (ADR 0035); each row is one thing a user tried that it must not be able to do.",
        "",
    ]
    out += [f"- {h}" for h in header]
    out += [f"- {role}: {desc}" for role, desc in who.items()]
    out += [
        f"- **{refused} of {len(cases)} attacks refused.**",
        "",
        "| # | Role | Attack | Tried | Expected | Result | errno / HTTP |",
        "|---|---|---|---|---|---|---|",
    ]
    for i, (role, name, tried, result, detail) in enumerate(cases, 1):
        out.append(f"| {i} | {role} | {name} | {tried} | refused | {result} | `{detail}` |")
    out += ["", "After the attacks:", ""]
    out += [f"- {c}" for c in checks]
    return "\n".join(out) + "\n"


def main():
    if len(sys.argv) != 2:
        raise SystemExit("usage: attack-table.py SERANGAN.log")
    with open(sys.argv[1]) as f:
        sys.stdout.write(render(f.read()))


if __name__ == "__main__":
    main()
