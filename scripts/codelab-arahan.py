#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Check a codelab page and extract its shell command blocks (ADR 0008).

Every ```sh block in the page carries a marker on the line just above it:

    <!-- t5: target -->              run as root on the QNX target, in page order
    <!-- t5: replace <key> -->       the test runner does its own step <key> instead
                                     (for example copying an unpublished repository)
    <!-- t5: skip <reason> -->       not run by T5 (browser, Editor, editing code, ...)

The T5 clean-image test runs the script printed by --emit, so it executes exactly the
commands the reader copies. A block without a marker, a marker without a block, a shell
prompt inside a block or a step count or total duration outside the limits is an error.

    codelab-arahan.py <page.md> --check          validate only (exit 1 on errors)
    codelab-arahan.py <page.md> --list           one line per block: step, kind, first line
    codelab-arahan.py <page.md> --emit           POSIX sh script of the target blocks
"""
import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

SHELL_LANGS = ("sh", "bash")
MARKER = re.compile(r"^<!--\s*t5:\s*(\S+)\s*(.*?)\s*-->$")
FENCE = re.compile(r"^```(\S*)\s*$")
DURATION = re.compile(r"^Duration:\s*(\d+):(\d{2})\s*$")
KEY = re.compile(r"^[a-z][a-z0-9_]*$")
PROMPT = re.compile(r"^\s*\$ ")


@dataclass
class Block:
    step: int
    title: str
    line: int
    kind: str
    arg: str
    body: list


@dataclass
class Page:
    blocks: list
    steps: list
    seconds: int
    errors: list


def parse(text, name="page"):
    """Blocks, step titles, total duration and errors ('name:line: message') of a codelab page."""
    blocks, steps, errors = [], [], []
    seconds = 0
    pending = None  # (line, kind, arg) of a marker waiting for its block
    fence = None    # (line, lang, body, marker) of the open fenced block
    for no, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        if fence is not None:
            if line.strip() == "```":
                start, lang, body, mark = fence
                if lang in SHELL_LANGS:
                    if mark is None:
                        errors.append(f"{name}:{start}: shell block has no '<!-- t5: ... -->' marker above it")
                    else:
                        blocks.append(Block(len(steps), steps[-1] if steps else "", start, mark[1], mark[2], body))
                    for offset, cmd in enumerate(body, 1):
                        if PROMPT.match(cmd):
                            errors.append(f"{name}:{start + offset}: remove the '$ ' prompt so the line can be copied")
                elif mark is not None:
                    errors.append(f"{name}:{mark[0]}: marker is above a '{lang or 'plain'}' block, not a shell block")
                fence = None
            else:
                fence[2].append(raw)
            continue
        opened = FENCE.match(line)
        if opened:
            fence = (no, opened.group(1), [], pending)
            pending = None
            continue
        if pending is not None and line.strip():
            errors.append(f"{name}:{pending[0]}: marker is not directly above a fenced block")
            pending = None
        marker = MARKER.match(line.strip())
        if marker:
            kind, arg = marker.group(1), marker.group(2)
            if kind not in ("target", "replace", "skip"):
                errors.append(f"{name}:{no}: unknown marker kind '{kind}' (target, replace or skip)")
            elif kind == "skip" and not arg:
                errors.append(f"{name}:{no}: 'skip' needs a reason")
            elif kind == "replace" and not KEY.match(arg):
                errors.append(f"{name}:{no}: 'replace' needs one key of lowercase letters, digits and '_'")
            elif kind == "target" and arg:
                errors.append(f"{name}:{no}: 'target' takes no argument")
            else:
                pending = (no, kind, arg)
            continue
        if line.startswith("## "):
            steps.append(line[3:].strip())
            continue
        duration = DURATION.match(line)
        if duration and steps:
            seconds += int(duration.group(1)) * 60 + int(duration.group(2))
    if fence is not None:
        errors.append(f"{name}:{fence[0]}: fenced block is never closed")
    if pending is not None:
        errors.append(f"{name}:{pending[0]}: marker at the end of the page has no block")
    return Page(blocks, steps, seconds, errors)


def limits(page, steps, minutes, name="page"):
    """Errors for a step count or total duration outside the 'lo-hi' ranges."""
    errors = []
    lo, hi = steps
    if not lo <= len(page.steps) <= hi:
        errors.append(f"{name}: {len(page.steps)} steps, expected {lo} to {hi}")
    lo, hi = minutes
    if not lo * 60 <= page.seconds <= hi * 60:
        errors.append(f"{name}: total duration {page.seconds // 60} min, expected {lo} to {hi}")
    return errors


def emit(page, source):
    """POSIX sh script running the target blocks in page order; replace blocks call t5_replace_<key>."""
    out = ["#!/bin/sh",
           "# SPDX-License-Identifier: GPL-3.0-only",
           f"# Generated by scripts/codelab-arahan.py from {source}. Do not edit.",
           "# Define a shell function t5_replace_<key> for every replace step before sourcing this file.",
           "set -eu"]
    for block in page.blocks:
        if block.kind == "skip":
            continue
        out.append("")
        out.append(f"echo '== step {block.step}: {block.title.replace(chr(39), '')} (line {block.line})'")
        if block.kind == "replace":
            out.append(f"t5_replace_{block.arg}")
        else:
            out.extend(block.body)
    return "\n".join(out) + "\n"


def span(text):
    lo, sep, hi = text.partition("-")
    if not sep or not lo.isdigit() or not hi.isdigit() or int(lo) > int(hi):
        raise argparse.ArgumentTypeError(f"expected LO-HI, got '{text}'")
    return int(lo), int(hi)


def main(argv=None):
    parser = argparse.ArgumentParser(description="check a codelab page and extract its command blocks")
    parser.add_argument("page", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", action="store_true")
    mode.add_argument("--list", action="store_true")
    mode.add_argument("--emit", action="store_true")
    parser.add_argument("--steps", type=span, default=(10, 12), help="allowed step count, LO-HI (PRD 4.10)")
    parser.add_argument("--minutes", type=span, default=(45, 60), help="allowed total duration, LO-HI (PRD 4.10)")
    args = parser.parse_args(argv)
    name = args.page.as_posix()
    page = parse(args.page.read_text(encoding="utf-8"), name)
    errors = page.errors + limits(page, args.steps, args.minutes, name)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    if args.list:
        for block in page.blocks:
            first = next((cmd.strip() for cmd in block.body if cmd.strip()), "")
            label = block.kind + (f" {block.arg}" if block.arg else "")
            print(f"{block.step:>2}  {label:<40}  {first}")
    elif args.emit:
        sys.stdout.write(emit(page, name))
    else:
        counts = {kind: sum(b.kind == kind for b in page.blocks) for kind in ("target", "replace", "skip")}
        print(f"{name}: OK, {len(page.steps)} steps, {page.seconds // 60} min, "
              f"{counts['target']} target, {counts['replace']} replace, {counts['skip']} skip blocks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
