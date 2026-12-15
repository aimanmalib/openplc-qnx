#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Turn docs/hantar/HANTAR.md into one HTML sheet the owner copies into the hackathon form.

    hantar-html.py OUT.html            write the sheet
    hantar-html.py --check OUT.html    exit 1 when OUT.html differs from what HANTAR.md gives

Each "## Field" of HANTAR.md becomes a box with its raw text and a Copy button. The description is
everything between the markers <!-- huraian mula --> and <!-- huraian akhir -->; it is copied as one
Markdown block, since the form takes Markdown. Fields named in NOTE_FIELDS are notes, shown without a
Copy button. The sheet also prints the description's word count and the tagline's length, so the
owner sees the form limits before pasting. Standard library only.
"""
import argparse
import html
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "docs" / "hantar" / "HANTAR.md"
START, END = "<!-- huraian mula -->", "<!-- huraian akhir -->"
DESCRIPTION = "About the project"
NOTE_FIELDS = ("How to use this file", "Questions on the form that only I answer")
WORD = re.compile(r"\S+")
MARKUP = re.compile(r"[#*`]")

CSS = """
:root { --ink: #12261f; --paper: #f7f4ec; --line: #d8d2c2; --accent: #e8a23a; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink);
  font: 16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 860px; margin: 0 auto; padding: 24px 16px 64px; }
h1 { font-size: 1.6rem; line-height: 1.2; margin: 0 0 4px; }
.sub { margin: 0 0 24px; opacity: .8; }
section { border: 1px solid var(--line); border-left: 4px solid var(--accent); background: #fff;
  border-radius: 6px; padding: 12px 14px; margin: 0 0 16px; }
section.note { border-left-color: var(--line); background: transparent; }
header { display: flex; gap: 12px; align-items: baseline; justify-content: space-between; flex-wrap: wrap; }
h2 { font-size: 1.05rem; margin: 0; }
.meta { font-size: .85rem; opacity: .75; }
pre { margin: 8px 0 0; white-space: pre-wrap; overflow-wrap: anywhere; font: 14px/1.45 ui-monospace, Menlo, Consolas, monospace; }
button { font: inherit; font-size: .9rem; padding: 4px 12px; border: 1px solid var(--ink); border-radius: 4px;
  background: var(--ink); color: #fff; cursor: pointer; }
button:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
"""

SCRIPT = """<script>
document.querySelectorAll('button[data-copy]').forEach((b) => {
  if (!navigator.clipboard) { b.hidden = true; return; }
  b.addEventListener('click', () => {
    const text = document.getElementById(b.dataset.copy).textContent;
    navigator.clipboard.writeText(text).then(() => { b.textContent = 'Copied'; setTimeout(() => { b.textContent = 'Copy'; }, 1500); });
  });
});
</script>"""


class SheetError(ValueError):
    pass


def fields(text):
    """Return (title, [(name, body)]); the description field's body is the text between the markers."""
    lines = text.splitlines()
    if not lines or not lines[0].startswith("# "):
        raise SheetError("HANTAR.md starts with a '# ' title")
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        raise SheetError(f"HANTAR.md needs one '{START}' before one '{END}'")
    title, out, name, body, inside = lines[0][2:].strip(), [], None, [], False
    for line in lines[1:]:
        if line.strip() == START:
            inside = True
            body = []
            continue
        if line.strip() == END:
            inside = False
            continue
        if not inside and line.startswith("## "):
            if name is not None:
                out.append((name, "\n".join(body).strip()))
            name, body = line[3:].strip(), []
            continue
        if name is None:
            if line.strip():
                raise SheetError(f"text before the first field: {line.strip()[:40]}")
            continue
        body.append(line)
    if name is not None:
        out.append((name, "\n".join(body).strip()))
    names = [n for n, _ in out]
    if DESCRIPTION not in names:
        raise SheetError(f"no '## {DESCRIPTION}' field")
    if len(set(names)) != len(names):
        raise SheetError("a field name appears twice")
    return title, out


def words(text):
    # Same count as the submission gate: markup characters # * ` are dropped before splitting.
    return len(WORD.findall(MARKUP.sub("", text)))


def render(text):
    title, items = fields(text)
    parts = []
    for i, (name, body) in enumerate(items):
        note = name in NOTE_FIELDS
        meta = ""
        if name == DESCRIPTION:
            meta = f"{words(body)} words"
        elif name == "Tagline":
            meta = f"{len(body)} characters"
        button = "" if note else f'<button type="button" data-copy="f{i}">Copy</button>'
        parts.append(
            f'<section class="{"note" if note else "field"}"><header><h2>{html.escape(name)}</h2>'
            f'<span class="meta">{meta}</span>{button}</header>'
            f'<pre id="f{i}">{html.escape(body, quote=False)}</pre></section>')
    return ("<!doctype html>\n<!-- Generated by scripts/hantar-html.py from docs/hantar/HANTAR.md; edit that file. -->\n"
            '<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f"<title>{html.escape(title)}</title>\n<style>{CSS}</style>\n</head>\n<body>\n<main>\n"
            f"<h1>{html.escape(title)}</h1>\n<p class=\"sub\">One box per form field. Copy, paste, check.</p>\n"
            + "\n".join(parts) + f"\n</main>\n{SCRIPT}\n</body>\n</html>\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out", type=Path)
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--source", type=Path, default=SOURCE)
    a = ap.parse_args(argv)
    try:
        page = render(a.source.read_text())
    except SheetError as e:
        print(f"hantar-html: {e}", file=sys.stderr)
        return 2
    if a.check:
        if not a.out.is_file() or a.out.read_text() != page:
            print(f"hantar-html: {a.out} is stale; run scripts/hantar-html.py {a.out}", file=sys.stderr)
            return 1
        return 0
    tmp = a.out.with_name(a.out.name + ".tmp")
    tmp.write_text(page)
    tmp.replace(a.out)
    print(f"hantar-html: wrote {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
