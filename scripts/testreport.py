#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Turn raw upstream test output into a Markdown report (stdlib only).

  testreport.py t1 --log t1.log [header options]
      T1 = upstream tests/host/run.sh. Output is split on "=== <name> ===" sections; a section
      fails when it contains a "  FAIL  " line or "<name> did not compile". The final
      "exit=<rc>" line (added by the runner) and run.sh's own summary are cross-checked.

  testreport.py t2 --junit <suite>=<file.xml> [--junit ...] [header options]
      T2 = upstream pytest suites, one JUnit XML file per suite.

--exceptions <file.json> adds an "Explained failures" section: every failed test is matched
against reviewed rules {"match": <fnmatch pattern on the test id or T1 program name>, "class":
<one of EXCEPTION_CLASSES>, "reason": <text>} under the "t1" or "t2" key. Failures no rule
explains are listed as unexplained; rules that match nothing are listed as stale.

Header options: --title, --platform, --env <env.txt> (key=value lines), --upstream, --repo,
--generated (UTC timestamp; default now). The same script is meant for the QNX logs later, so
nothing in it is Linux specific.
"""
import argparse
import datetime as _dt
import fnmatch
import json
import re
import sys
import xml.etree.ElementTree as ET
from collections import OrderedDict

MSG_MAX = 160
# "upstream baseline" = the same test also fails in the Linux reference at the pinned commit
# (results/linux/T1.md, T2.md); "platform difference" = documented QNX behaviour the test assumes
# away; "port gap" = a feature the port does not provide yet (named slice or ADR in the reason).
EXCEPTION_CLASSES = ("upstream baseline", "platform difference", "port gap")
BASELINE_CLASS = EXCEPTION_CLASSES[0]


def short(text, limit=MSG_MAX):
    line = " ".join((text or "").split())
    line = line.replace("|", "\\|")
    return line if len(line) <= limit else line[: limit - 1] + "…"


# --------------------------------------------------------------------------- T1


def parse_t1(text):
    """Return dict(tests=[{name, ok, notes}], exit=int|None, summary=str|None)."""
    tests = []
    current = None
    exit_code = None
    summary = None
    for raw in text.splitlines():
        line = raw.rstrip("\n")
        m = re.match(r"^=== (.+) ===$", line)
        if m:
            current = {"name": m.group(1), "ok": True, "notes": []}
            tests.append(current)
            continue
        m = re.match(r"^exit=(-?\d+)$", line)
        if m:
            exit_code = int(m.group(1))
            current = None
            continue
        if re.match(r"^host tests: ", line):
            summary = line
            current = None
            continue
        if current is None:
            continue
        if line.startswith("  FAIL  "):
            current["ok"] = False
            current["notes"].append(line[len("  FAIL  "):])
        elif current["name"] + " did not compile" in line:
            current["ok"] = False
            current["notes"].append("did not compile")
    return {"tests": tests, "exit": exit_code, "summary": summary}


def t1_consistency(parsed):
    """Explain any mismatch between per-section results and the run's own summary."""
    failed = sum(1 for t in parsed["tests"] if not t["ok"])
    notes = []
    m = re.match(r"^host tests: (\d+) failed$", parsed["summary"] or "")
    reported = int(m.group(1)) if m else (0 if parsed["summary"] == "host tests: all passed" else None)
    if reported is None:
        notes.append("run.sh printed no final summary (the run stopped early or crashed).")
    elif reported != failed:
        notes.append(
            f"run.sh reported {reported} failed but {failed} section(s) carry a FAIL line; "
            "a test binary probably exited non-zero without printing one."
        )
    if parsed["exit"] is not None and (parsed["exit"] == 0) != (failed == 0 and reported == 0):
        notes.append(f"run.sh exit code was {parsed['exit']}.")
    return notes


def render_t1(parsed, header):
    tests = parsed["tests"]
    passed = sum(1 for t in tests if t["ok"])
    out = header_lines(header)
    out += [
        "## Summary",
        "",
        f"- Test programs: {len(tests)}",
        f"- Passed: {passed}",
        f"- Failed: {len(tests) - passed}",
        f"- run.sh summary: `{parsed['summary'] or 'none'}` (exit {parsed['exit']})",
        "",
    ]
    for note in t1_consistency(parsed):
        out.append(f"> {note}")
    out += ["", "## Results", "", "| Test program | Result | Notes |", "|---|---|---|"]
    for t in tests:
        notes = "; ".join(short(n, 100) for n in t["notes"][:3])
        if len(t["notes"]) > 3:
            notes += f"; +{len(t['notes']) - 3} more"
        out.append(f"| `{t['name']}` | {'pass' if t['ok'] else 'FAIL'} | {notes} |")
    out += render_exceptions([(t["name"], "FAIL") for t in tests if not t["ok"]], header.get("exceptions"))
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- T2


def parse_junit(xml_text):
    """Return list of {id, file, outcome, message} for every testcase in a pytest JUnit file."""
    root = ET.fromstring(xml_text)
    cases = []
    for tc in root.iter("testcase"):
        classname = tc.get("classname", "")
        name = tc.get("name", "")
        file = tc.get("file") or classname_to_file(classname)
        outcome, message = "passed", ""
        for tag in ("failure", "error", "skipped"):
            el = tc.find(tag)
            if el is not None:
                outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[tag]
                message = el.get("message") or (el.text or "")
                break
        test_id = f"{classname}::{name}" if classname else name
        cases.append({"id": test_id, "file": file, "outcome": outcome, "message": message})
    return cases


def classname_to_file(classname):
    """pytest classname 'tests.pytest.restapi.test_x.TestY' -> 'tests/pytest/restapi/test_x.py'."""
    if not classname:
        return ""
    parts = classname.split(".")
    for i in range(len(parts), 0, -1):
        if parts[i - 1].startswith("test_") or parts[i - 1].endswith("_test"):
            return "/".join(parts[:i]) + ".py"
    return "/".join(parts)


def group_of(file):
    """Group by the directory that holds the test file (stable, readable)."""
    if "/" not in file:
        return file or "(collection)"
    return file.rsplit("/", 1)[0]


def count(cases):
    c = OrderedDict((k, 0) for k in ("passed", "failed", "error", "skipped"))
    for case in cases:
        c[case["outcome"]] += 1
    return c


def render_t2(suites, header):
    """suites = OrderedDict(name -> list of cases)."""
    out = header_lines(header)
    all_cases = [c for cases in suites.values() for c in cases]
    out += [
        "## Summary",
        "",
        "Applicable = collected minus skipped. Errors include collection errors.",
        "",
        "| Suite | Collected | Passed | Failed | Errors | Skipped | Passed of applicable |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, cases in list(suites.items()) + [("**all**", all_cases)]:
        c = count(cases)
        appl = len(cases) - c["skipped"]
        out.append(
            f"| {name} | {len(cases)} | {c['passed']} | {c['failed']} | {c['error']} | "
            f"{c['skipped']} | {c['passed']}/{appl} |"
        )
    out += ["", "## By directory", "", "| Directory | Passed | Failed | Errors | Skipped |", "|---|---|---|---|---|"]
    groups = OrderedDict()
    for case in sorted(all_cases, key=lambda c: c["file"]):
        groups.setdefault(group_of(case["file"]), []).append(case)
    for g, cases in groups.items():
        c = count(cases)
        out.append(f"| `{g}` | {c['passed']} | {c['failed']} | {c['error']} | {c['skipped']} |")
    bad = [c for c in all_cases if c["outcome"] in ("failed", "error")]
    out += ["", f"## Failures and errors ({len(bad)})", ""]
    if bad:
        out += ["| Test | Outcome | First line of message |", "|---|---|---|"]
        for c in bad:
            out.append(f"| `{short(c['id'], 120)}` | {c['outcome']} | {short(c['message'])} |")
    else:
        out.append("None.")
    out += render_exceptions([(c["id"], c["outcome"]) for c in bad], header.get("exceptions"))
    skipped = [c for c in all_cases if c["outcome"] == "skipped"]
    out += ["", f"## Skipped ({len(skipped)})", ""]
    if skipped:
        reasons = OrderedDict()
        for c in skipped:
            key = short(c["message"], 120) or "(no reason given)"
            reasons[key] = reasons.get(key, 0) + 1
        out += ["| Reason | Count |", "|---|---|"]
        for reason, n in sorted(reasons.items(), key=lambda kv: (-kv[1], kv[0])):
            out.append(f"| {reason} | {n} |")
    else:
        out.append("None.")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- exceptions


def load_exceptions(path, kind):
    """Return the validated rule list for kind ('t1' or 't2') from a JSON file."""
    with open(path, encoding="utf-8") as fh:
        rules = json.load(fh).get(kind, [])
    for i, r in enumerate(rules):
        missing = [k for k in ("match", "class", "reason") if not str(r.get(k, "")).strip()]
        if missing:
            raise ValueError(f"{kind} rule {i}: missing {', '.join(missing)}")
        if r["class"] not in EXCEPTION_CLASSES:
            raise ValueError(f"{kind} rule {i}: class {r['class']!r} is not one of {EXCEPTION_CLASSES}")
    return rules


def explain(failed, rules):
    """failed = [(test_id, outcome)]. Return (rows, unexplained ids, stale rule patterns)."""
    rows, unexplained, used = [], [], set()
    for test_id, outcome in failed:
        rule = next((r for r in rules if fnmatch.fnmatchcase(test_id, r["match"])), None)
        if rule is None:
            unexplained.append(test_id)
            continue
        used.add(rule["match"])
        rows.append((test_id, outcome, rule["class"], rule["reason"]))
    stale = [r["match"] for r in rules if r["match"] not in used]
    return rows, unexplained, stale


def render_exceptions(failed, rules):
    if rules is None:
        return []
    rows, unexplained, stale = explain(failed, rules)
    out = ["", f"## Explained failures ({len(rows)} of {len(failed)})", ""]
    out.append("Classes: " + ", ".join(f"`{c}`" for c in EXCEPTION_CLASSES) + " (see `scripts/testreport.py`).")
    out.append("")
    if rows:
        out += ["| Test | Outcome | Class | Reason |", "|---|---|---|---|"]
        for test_id, outcome, cls, reason in rows:
            out.append(f"| `{short(test_id, 120)}` | {outcome} | {cls} | {short(reason, 240)} |")
    else:
        out.append("None.")
    out += ["", f"Unexplained failures: {len(unexplained)}"]
    out += [f"- `{short(t, 120)}`" for t in unexplained]
    differ = [(t, cls) for t, _o, cls, _r in rows if cls != BASELINE_CLASS]
    out += ["", f"## Not failing in the Linux reference ({len(differ)})", ""]
    out.append(f"Every explained failure not classed `{BASELINE_CLASS}` passes in the Linux reference "
               "at the same upstream commit; the reason for each is in the table above.")
    out.append("")
    out += [f"- `{short(t, 120)}` ({cls})" for t, cls in differ] or ["None."]
    if stale:
        out += ["", f"Rules that matched no failure in this run: {len(stale)}"]
        out += [f"- `{short(m, 120)}`" for m in stale]
    return out


# --------------------------------------------------------------------------- header


def read_env(path):
    env = OrderedDict()
    if not path:
        return env
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if "=" in line:
                k, v = line.rstrip("\n").split("=", 1)
                env[k.strip()] = v.strip()
    return env


def header_lines(h):
    out = [f"# {h['title']}", ""]
    out.append(f"- Platform: {h['platform']}")
    env = h["env"]
    if "uname" in env:
        out.append(f"- `uname -a`: `{env['uname']}`")
    out.append(f"- Upstream commit: `{h['upstream']}`")
    out.append(f"- This repository commit: `{h['repo']}`")
    out.append(f"- Generated (UTC): {h['generated']}")
    for key in ("cc", "cxx", "python", "pytest"):
        if key in env:
            out.append(f"- {key}: `{env[key]}`")
    if h.get("note"):
        out += ["", h["note"]]
    out.append("")
    out.append("_Generated by `scripts/testreport.py`; do not edit by hand._")
    out.append("")
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("kind", choices=("t1", "t2"))
    p.add_argument("--log", help="T1: run.sh output with exit=<rc> line")
    p.add_argument("--junit", action="append", default=[], help="T2: <suite>=<file.xml>")
    p.add_argument("--title", required=True)
    p.add_argument("--platform", required=True)
    p.add_argument("--note", default="")
    p.add_argument("--env")
    p.add_argument("--upstream", required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--generated")
    p.add_argument("--exceptions", help="JSON file of reviewed failure explanations")
    a = p.parse_args(argv)
    header = {
        "title": a.title, "platform": a.platform, "note": a.note, "env": read_env(a.env),
        "upstream": a.upstream, "repo": a.repo,
        "generated": a.generated or _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%SZ"),
    }
    if a.exceptions:
        try:
            header["exceptions"] = load_exceptions(a.exceptions, a.kind)
        except (OSError, ValueError) as exc:
            print(f"testreport: exceptions: {exc}", file=sys.stderr)
            return 1
    if a.kind == "t1":
        if not a.log:
            p.error("t1 needs --log")
        with open(a.log, encoding="utf-8", errors="replace") as fh:
            sys.stdout.write(render_t1(parse_t1(fh.read()), header))
        return 0
    if not a.junit:
        p.error("t2 needs at least one --junit suite=file.xml")
    suites = OrderedDict()
    for spec in a.junit:
        name, _, path = spec.partition("=")
        if not path:
            p.error(f"--junit expects suite=file.xml, got {spec!r}")
        try:
            with open(path, encoding="utf-8") as fh:
                suites[name] = parse_junit(fh.read())
        except (OSError, ET.ParseError) as exc:
            print(f"testreport: suite {name}: cannot read {path}: {exc}", file=sys.stderr)
            return 1
    sys.stdout.write(render_t2(suites, header))
    return 0


if __name__ == "__main__":
    sys.exit(main())
