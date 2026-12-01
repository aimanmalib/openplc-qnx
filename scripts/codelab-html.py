#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Turn the codelab pages (Markdown in the qnx/codelabs format) into static HTML for GitHub Pages.

    codelab-html.py                 write every page listed in codelab/site/site.json + docs/index.html
    codelab-html.py --check         exit 1 when a written page differs from what the sources give

Words, links and page paths live in codelab/site/site.json, the look in codelab/site/codelab.css.
Only the Markdown the codelab pages use is understood: a metadata header, # title, ## steps with a
Duration: line, ### headings, paragraphs, - and 1. lists, fenced code, images on their own line,
`code`, **bold** and [links](url). HTML comments (the T5 markers, ADR 0008) are dropped. A source
that is missing (the Malay page before slice P19) is skipped with a note. Standard library only.
"""
import argparse
import html
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "codelab" / "site" / "site.json"
CSS = ROOT / "codelab" / "site" / "codelab.css"
FONTS = ROOT / "docs" / "codelab" / "fonts"

META = re.compile(r"^([a-z_]+):\s*(.*)$")
FENCE = re.compile(r"^```(\S*)\s*$")
DURATION = re.compile(r"^Duration:\s*(\d+):(\d{2})\s*$")
IMAGE = re.compile(r"^!\[([^\]]*)\]\(([^)\s]+)\)\s*$")
ITEM = re.compile(r"^(\s*)(-|\d+\.)\s+(.*)$")
INLINE = re.compile(r"`([^`]+)`|\*\*(.+?)\*\*|\[([^\]]+)\]\(([^)\s]+)\)|\*([^*\s][^*]*?)\*")
SAFE_URL = re.compile(r"^(https://|http://|#|[A-Za-z0-9_./-]+$)")


class PageError(ValueError):
    pass


def inline(text):
    """Escape text and render `code`, **bold**, *italic* (foreign terms in the Malay page) and [links](url)."""
    out, pos = [], 0
    for m in INLINE.finditer(text):
        out.append(html.escape(text[pos:m.start()], quote=False))
        if m.group(1) is not None:
            out.append(f"<code>{html.escape(m.group(1), quote=False)}</code>")
        elif m.group(2) is not None:
            out.append(f"<strong>{inline(m.group(2))}</strong>")
        elif m.group(5) is not None:
            out.append(f"<em>{inline(m.group(5))}</em>")
        else:
            url = m.group(4)
            if not SAFE_URL.match(url):
                raise PageError(f"link target not allowed: {url}")
            out.append(f'<a href="{html.escape(url)}">{inline(m.group(3))}</a>')
        pos = m.end()
    out.append(html.escape(text[pos:], quote=False))
    return "".join(out)


def strip_comments(lines):
    """Drop HTML comment lines and multi-line comment blocks outside code fences."""
    out, in_comment, in_code = [], False, False
    for line in lines:
        if FENCE.match(line.strip()) and not in_comment:
            in_code = not in_code
        if not in_code:
            if in_comment:
                in_comment = "-->" not in line
                continue
            if line.strip().startswith("<!--"):
                in_comment = "-->" not in line
                continue
        out.append(line)
    return out


def parse(text):
    """Return (meta, title, steps); a step is {title, seconds, blocks}; a block is a (kind, value) tuple."""
    lines = text.splitlines()
    meta, i = {}, 0
    while i < len(lines) and lines[i].strip():
        m = META.match(lines[i])
        if not m:
            raise PageError(f"line {i + 1}: metadata header lines are 'key: value'")
        meta[m.group(1)] = m.group(2)
        i += 1
    title, steps, blocks = None, [], None
    para, items = [], []
    body = strip_comments(lines[i:])

    def flush():
        if para:
            blocks.append(("p", " ".join(s.strip() for s in para)))
            para.clear()
        if items:
            blocks.append(("ol" if items[0][0] else "ul", [t for _, t in items]))
            items.clear()

    j = 0
    while j < len(body):
        line = body[j]
        stripped = line.strip()
        fence = FENCE.match(stripped)
        if line.startswith("# "):
            title = line[2:].strip()
        elif line.startswith("## "):
            if blocks is not None:
                flush()
            blocks = []
            steps.append({"title": line[3:].strip(), "seconds": 0, "blocks": blocks})
        elif blocks is None:
            if stripped:
                raise PageError(f"text before the first step: {stripped[:40]}")
        elif fence:
            flush()
            code, j = [], j + 1
            while j < len(body) and not FENCE.match(body[j].strip()):
                code.append(body[j])
                j += 1
            if j == len(body):
                raise PageError(f"unclosed code fence in step '{steps[-1]['title']}'")
            blocks.append(("code", (fence.group(1), "\n".join(code))))
        elif DURATION.match(stripped) and not blocks and not para:
            m = DURATION.match(stripped)
            steps[-1]["seconds"] = int(m.group(1)) * 60 + int(m.group(2))
        elif line.startswith("### "):
            flush()
            blocks.append(("h3", line[4:].strip()))
        elif IMAGE.match(stripped):
            flush()
            m = IMAGE.match(stripped)
            blocks.append(("img", (m.group(1), m.group(2))))
        elif ITEM.match(line) and not para:
            m = ITEM.match(line)
            items.append((m.group(2) != "-", m.group(3)))
        elif items and stripped and line.startswith(" "):
            num, prev = items[-1]
            items[-1] = (num, prev + " " + stripped)
        elif not stripped:
            flush()
        else:
            if items:
                flush()
            para.append(line)
        j += 1
    if blocks is not None:
        flush()
    if not title or not steps:
        raise PageError("a page needs a # title and at least one ## step")
    return meta, title, steps


def render_blocks(blocks, labels, out_dir):
    out, see = [], False
    for kind, value in blocks:
        if kind == "h3":
            if see:
                out.append("</section>")
            see = value == labels["see_heading"]
            out.append('<section class="see">' if see else "")
            out.append(f"<h3>{inline(value)}</h3>")
        elif kind == "p":
            out.append(f"<p>{inline(value)}</p>")
        elif kind in ("ul", "ol"):
            out.append(f"<{kind}>" + "".join(f"<li>{inline(t)}</li>" for t in value) + f"</{kind}>")
        elif kind == "code":
            lang, code = value
            attr = f' data-lang="{html.escape(lang)}"' if lang else ""
            shell = " has-copy" if lang in ("sh", "bash") else ""
            out.append(f'<div class="code{shell}"><pre{attr}><code>{html.escape(code, quote=False)}</code></pre></div>')
        elif kind == "img":
            alt, src = value
            if not SAFE_URL.match(src) or src.startswith("http"):
                raise PageError(f"images must be files next to the page: {src}")
            target = Path(os.path.normpath(out_dir / src))
            if not target.is_file():
                raise PageError(f"image not found: {target}")
            out.append(f'<figure><img src="{html.escape(src)}" alt="{html.escape(alt)}" loading="lazy">'
                       f"<figcaption>{inline(alt)}</figcaption></figure>")
    if see:
        out.append("</section>")
    return "\n".join(x for x in out if x)


def minutes(seconds, unit):
    """3:00 -> '3 min'; 2:30 -> '2:30 min'."""
    text = f"{seconds // 60}" if seconds % 60 == 0 else f"{seconds // 60}:{seconds % 60:02d}"
    return f"{text} {unit}"


def css_for(out_path):
    fonts = os.path.relpath(FONTS, out_path.parent).replace(os.sep, "/")
    return CSS.read_text().replace("{fonts}", fonts)


SCRIPT = """<script>
(() => {
  const L = JSON.parse(document.getElementById('labels').textContent);
  document.querySelectorAll('.has-copy').forEach((box) => {
    if (!navigator.clipboard) return;
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'copy'; b.textContent = L.copy;
    b.addEventListener('click', () => navigator.clipboard.writeText(box.querySelector('code').textContent)
      .then(() => { b.textContent = L.copied; setTimeout(() => { b.textContent = L.copy; }, 1500); }));
    box.prepend(b);
  });
  const toc = document.querySelector('.toc');
  const narrow = window.matchMedia('(max-width: 860px)');
  const fold = () => { toc.open = !narrow.matches; };
  fold(); narrow.addEventListener('change', fold);
  const links = new Map([...toc.querySelectorAll('a')].map((a) => [a.hash.slice(1), a]));
  const seen = new IntersectionObserver((entries) => entries.forEach((e) => {
    if (!e.isIntersecting) return;
    links.forEach((a) => a.removeAttribute('aria-current'));
    const a = links.get(e.target.id); if (a) a.setAttribute('aria-current', 'step');
  }), { rootMargin: '0px 0px -70% 0px' });
  document.querySelectorAll('.step').forEach((s) => seen.observe(s));
})();
</script>"""


def head(lang, title, description, css):
    return (f'<!doctype html>\n<!-- SPDX-License-Identifier: GPL-3.0-only -->\n<!-- Generated by scripts/codelab-html.py; '
            f'edit the Markdown source or codelab/site/, not this file. -->\n<html lang="{lang}">\n<head>\n'
            f'<meta charset="utf-8">\n<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            f'<meta name="color-scheme" content="light">\n<title>{html.escape(title)}</title>\n'
            f'<meta name="description" content="{html.escape(description)}">\n<style>\n{css}</style>\n</head>\n')


def render_page(page, site, out_path, other_exists):
    lang = page["lang"]
    labels = site["labels"][lang]
    meta, title, steps = parse((ROOT / page["source"]).read_text())
    rel = lambda p: os.path.relpath(ROOT / p, out_path.parent).replace(os.sep, "/")  # noqa: E731
    nav = [f'<a href="{rel("docs/index.html")}">{html.escape(labels["home"])}</a>']
    if other_exists:
        other_lang = next(p["lang"] for p in site["pages"] if p["output"] == page["other"])
        nav.append(f'<a href="{rel(page["other"])}" hreflang="{other_lang}" lang="{other_lang}">'
                   f'{html.escape(labels["other_lang"])}</a>')
    nav.append(f'<a href="{html.escape(site["repo_url"])}">{html.escape(labels["source"])}</a>')
    total = sum(s["seconds"] for s in steps)
    toc = "".join(f'<li><a href="#step-{n}"><span>{inline(s["title"])}</span>'
                  f'<span class="d">{minutes(s["seconds"], labels["minutes"])}</span></a></li>' for n, s in enumerate(steps, 1))
    sections = []
    for n, s in enumerate(steps, 1):
        sections.append(
            f'<section class="step" id="step-{n}" aria-labelledby="step-{n}-t">\n<div class="step-head">'
            f'<span class="n" aria-hidden="true">{n}</span><h2 id="step-{n}-t">{inline(s["title"])}</h2>'
            f'<span class="d">{html.escape(minutes(s["seconds"], labels["minutes"]))}</span></div>\n'
            f'<div class="prose">\n{render_blocks(s["blocks"], labels, out_path.parent)}\n</div>\n</section>')
    status = meta.get("status", "")
    note = f' <span lang="en">({html.escape(status)})</span>' if status and status != "published" else ""
    return (head(lang, title, meta.get("summary", title), css_for(out_path)) +
            f'<body>\n<header class="top"><a class="mark" href="{rel("docs/index.html")}">{html.escape(site["project"])}</a>'
            f'<nav>{"".join(nav)}</nav></header>\n'
            f'<div class="page single"><div class="title"><h1>{inline(title)}</h1>\n'
            f'<p class="summary">{inline(meta.get("summary", ""))}</p>\n<ul class="facts">'
            f'<li>{labels["total"].format(minutes=round(total / 60))}</li>'
            f'<li>{labels["step_count"].format(count=len(steps))}{note}</li></ul>\n'
            f'<p class="warn">{html.escape(site["disclaimer"][lang])}</p></div></div>\n'
            f'<div class="page"><details class="toc" open><summary>{html.escape(labels["steps"])}</summary>'
            f'<ol>{toc}</ol></details>\n<main>\n' + "\n".join(sections) + "\n</main></div>\n"
            f'<footer class="foot"><div class="foot-in"><p>{html.escape(site["disclaimer"][lang])}</p>'
            f'<p>{html.escape(labels["built_for"])}</p></div></footer>\n'
            f'<script type="application/json" id="labels">{json.dumps({"copy": labels["copy"], "copied": labels["copied"]})}</script>\n'
            f"{SCRIPT}\n</body>\n</html>\n")


def render_index(site, written):
    out_path = ROOT / "docs" / "index.html"
    idx = site["index"]
    items = []
    for page in site["pages"]:
        if page["output"] not in written:
            continue
        meta, title, _ = parse((ROOT / page["source"]).read_text())
        href = os.path.relpath(ROOT / page["output"], out_path.parent).replace(os.sep, "/")
        items.append(f'<li lang="{page["lang"]}"><a href="{href}">{inline(title)}</a>'
                     f'<p>{inline(meta.get("summary", ""))}</p></li>')
    return (head("en", idx["title"], idx["intro"], css_for(out_path)) +
            f'<body>\n<header class="top"><span class="mark">{html.escape(site["project"])}</span>'
            f'<nav><a href="{html.escape(site["repo_url"])}">{html.escape(site["labels"]["en"]["source"])}</a></nav></header>\n'
            f'<div class="page single"><div class="title"><h1>{html.escape(idx["title"])}</h1>\n'
            f'<p class="summary">{html.escape(idx["intro"])}</p>\n'
            f'<p class="warn">{html.escape(site["disclaimer"]["en"])}</p></div>\n'
            f'<main><h2>{html.escape(idx["codelabs_heading"])}</h2>\n<ul class="labs">{"".join(items)}</ul></main></div>\n'
            f'<footer class="foot"><div class="foot-in"><p>{html.escape(site["labels"]["en"]["built_for"])}</p></div></footer>\n</body>\n</html>\n')


def build(site):
    """Return {output path relative to ROOT: html} for every page whose source exists, plus docs/index.html."""
    present = {p["output"] for p in site["pages"] if (ROOT / p["source"]).is_file()}
    pages = {}
    for page in site["pages"]:
        if page["output"] not in present:
            print(f"skip {page['source']}: not written yet", file=sys.stderr)
            continue
        pages[page["output"]] = render_page(page, site, ROOT / page["output"], page["other"] in present)
    pages["docs/index.html"] = render_index(site, present)
    return pages


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="compare instead of writing")
    args = ap.parse_args(argv)
    try:
        pages = build(json.loads(SITE.read_text()))
    except PageError as err:
        print(f"codelab-html: {err}", file=sys.stderr)
        return 1
    stale = []
    for rel, text in pages.items():
        path = ROOT / rel
        if args.check:
            if not path.is_file() or path.read_text() != text:
                stale.append(rel)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text)
            print(f"wrote {rel}")
    if stale:
        print("codelab-html: out of date, run scripts/codelab-html.py: " + ", ".join(stale), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
