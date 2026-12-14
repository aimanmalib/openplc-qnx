#!/usr/bin/env python3
"""Recount every quoted number from results/ and check the public text quotes it.

Each metric in scripts/verify-numbers.json names a results file and a pattern that
yields "N of M". The script reads the counts from those files, then looks for every
"n of M" (or "n/M", "n of the same M") in the surfaces a reader sees: README,
HANTAR, the slide text and the landing page.

Exit 0: every quoted count matches its source and each metric appears in the README.
Exit 1: a surface quotes a different count, or the README lacks one; each is listed.
Exit 2: a pattern no longer matches its results file (the source changed).

Standard library only; it runs on the host and in CI, no target needed (ADR 0061).
"""
import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = Path(__file__).with_suffix(".json")


class SourceChanged(Exception):
    pass


def read_counts(conf, root):
    """[(metric, n, m)] read from the results files."""
    out = []
    for metric in conf["metrics"]:
        path = root / metric["file"]
        try:
            text = path.read_text(encoding="utf-8")
        except FileNotFoundError:
            raise SourceChanged(f"{metric['file']}: missing ({metric['name']})")
        m = re.search(metric["pattern"], text)
        if not m:
            raise SourceChanged(f"{metric['file']}: no match for {metric['pattern']!r} ({metric['name']})")
        a, b = (int(g.replace(",", "")) for g in m.groups())
        if metric.get("total") == "sum":  # pattern yields passed and failed
            a, b = a, a + b
        out.append((metric, a, b))
    return out


def quote_re(total):
    digits = f"{total:,}" if total >= 1000 else str(total)
    den = re.escape(digits) if digits == str(total) else f"(?:{total}|{re.escape(digits)})"
    return re.compile(rf"(?<![\d.,])(\d[\d,]*)\s*(?:of|/)\s*(?:the same\s+)?{den}(?![\d,]*\d)")


def check_surface(name, text, counts, window):
    """Problems in one surface: quotes of a tracked total whose count differs."""
    problems, seen = [], set()
    by_total = {}
    for metric, n, m in counts:
        by_total.setdefault(m, []).append((metric, n))
    for total, metrics in by_total.items():
        plain = [x for x in metrics if not x[0].get("context")]
        prev_end = 0
        for hit in quote_re(total).finditer(text):
            start = max(prev_end, text.rfind("\n", 0, hit.start()) + 1, hit.start() - window)
            before = text[start:hit.start()]
            prev_end = hit.end()
            chosen = next((x for x in metrics if x[0].get("context")
                           and re.search(x[0]["context"], before + hit.group(0))), None)
            chosen = chosen or (plain[0] if plain else None)
            if chosen is None:
                continue
            metric, want = chosen
            got = int(hit.group(1).replace(",", ""))
            if got != want:
                line = text.count("\n", 0, hit.start()) + 1
                problems.append(f"{name}:{line}: '{hit.group(0)}' but {metric['file']} says {want} of {total} ({metric['name']})")
            seen.add(metric["name"])
    return problems, seen


def verify(conf, root):
    counts = read_counts(conf, root)
    problems = []
    for surface in conf["surfaces"]:
        path = root / surface
        if not path.exists():
            problems.append(f"{surface}: missing")
            continue
        found, seen = check_surface(surface, path.read_text(encoding="utf-8"), counts, conf["window"])
        problems += found
        if surface == conf["required_in"]:
            for metric, n, m in counts:
                if metric["name"] not in seen:
                    problems.append(f"{surface}: no '{n} of {m}' ({metric['name']}, {metric['file']})")
    return counts, problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=ROOT, help="repository root (default: this checkout)")
    ap.add_argument("--config", type=Path, default=CONFIG)
    args = ap.parse_args(argv)
    conf = json.loads(args.config.read_text(encoding="utf-8"))
    try:
        counts, problems = verify(conf, args.root)
    except SourceChanged as exc:
        print(f"source changed: {exc}", file=sys.stderr)
        return 2
    for metric, n, m in counts:
        print(f"{n} of {m}\t{metric['name']}\t{metric['file']}")
    if problems:
        print(f"\n{len(problems)} quoted number(s) differ from results/:", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    print(f"\nOK: every quoted count in {len(conf['surfaces'])} files matches results/.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
