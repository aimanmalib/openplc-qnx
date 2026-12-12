#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Gallery images for the submission: python3 scripts/gallery.py [--html-only DIR]

Reads deck/gallery.json (titles, captions, which log lines to show) and renders each card as one
1600 x 900 PNG in docs/gallery/, plus docs/gallery/README.md with the captions. The "devpost" block of
the same file is a second set at 3:2 (1500 x 1000) for the submission form, in docs/gallery/devpost/;
its cards reuse the cards above by id or add their own, and each caption fits the form's limit. The "social" block
is the 1280 x 640 social preview card in docs/gallery/social/; each of its facts that names a log must match a
line of that log. Terminal cards copy
their lines from the named log under results/ (lines picked in order after a marker; a gap between
picked lines is shown as "..."), so every line on an image is in a committed log. The status card
reads results/status-port.md. Palette and display font are the codelab's (codelab/site/codelab.css).

Rendering needs Playwright for Python with Chromium (a host tool, run through the shared browser
queue). --html-only DIR writes the card pages without a browser; the unit tests use it.
"""
import argparse
import base64
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "deck" / "gallery.json"
OUT = ROOT / "docs" / "gallery"
CSS = ROOT / "codelab" / "site" / "codelab.css"
FONT = ROOT / "docs" / "codelab" / "fonts" / "barlow-semi-condensed-700-latin.woff2"


class GalleryError(Exception):
    pass


def esc(text):
    return html.escape(str(text), quote=True)


def data_url(path):
    mime = "font/woff2" if path.suffix == ".woff2" else "image/png"
    return "data:%s;base64,%s" % (mime, base64.b64encode(path.read_bytes()).decode())


def palette():
    """The :root custom properties of the codelab stylesheet (one palette for page, codelab and gallery)."""
    text = CSS.read_text(encoding="utf-8")
    root = re.search(r":root\s*{([^}]*)}", text)
    if not root:
        raise GalleryError("no :root block in %s" % CSS.relative_to(ROOT))
    return root.group(1).strip()


def pick_lines(log_text, after, patterns):
    """Lines matching each pattern in order, starting after the first line matching `after`.
    Returns the lines with None where picked lines were not next to each other."""
    lines = log_text.splitlines()
    start = next((i for i, line in enumerate(lines) if re.search(after, line)), None)
    if start is None:
        raise GalleryError("marker not found: %s" % after)
    out, pos, last = [], start, None
    for pattern in patterns:
        found = next((i for i in range(pos, len(lines)) if re.search(pattern, lines[i])), None)
        if found is None:
            raise GalleryError("line not found after %s: %s" % (after, pattern))
        if last is not None and found != last + 1:
            out.append(None)
        out.append(lines[found])
        pos, last = found + 1, found
    return out


def status_rows(md_text):
    """(feature, state) pairs from the generated port status table."""
    rows = []
    for line in md_text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and line.startswith("|") and cells[0] not in ("Feature", "") and not set(cells[0]) <= set("-"):
            rows.append((cells[0], cells[1]))
    if not rows:
        raise GalleryError("no rows in the status table")
    return rows


def body_image(card):
    src = data_url(ROOT / card["image"])
    return '<div class="shot" style="--crop:%dpx"><img src="%s" alt=""></div>' % (card.get("crop_top", 0), src)


def body_terminal(card):
    """Each step: the command (from the codelab; none for a test log) and its lines picked from the log."""
    log = (ROOT / card["log"]).read_text(encoding="utf-8")
    blocks, after = [], card["after"]
    for step in card["steps"]:
        out = ['<span class="cmd">$ %s</span>' % esc(step["cmd"])] if step["cmd"] else []
        picked = pick_lines(log, after, step["pick"])
        out += ['<span class="gap">...</span>' if line is None else esc(line) for line in picked]
        after = "^%s$" % re.escape(picked[-1])
        blocks.append('<span class="step">%s</span>' % "\n".join(out))
    return '<pre class="term" style="column-count:%d">%s</pre>' % (card.get("columns", 2), "".join(blocks))


def case_rows(log_text, after):
    """(attack, errno, how) for each CASE line of the first block after the marker (it ends at a blank line)."""
    lines = log_text.splitlines()
    start = next((i for i, line in enumerate(lines) if re.search(after, line)), None)
    if start is None:
        raise GalleryError("marker not found: %s" % after)
    rows = []
    for line in lines[start:]:
        if not line.strip():
            break
        cells = line.split("\t")
        if cells[0] != "CASE" or len(cells) != 5 or cells[2] != "refused":
            raise GalleryError("not a refused CASE line: %s" % line)
        rows.append((cells[1], cells[3], cells[4]))
    return rows


def body_cases(card):
    """The attacks of the first block, two columns, each with what it tried and the error it got; then the result line."""
    log = (ROOT / card["log"]).read_text(encoding="utf-8")
    rows = case_rows(log, card["after"])
    result = pick_lines(log, card["after"], [card["result"]])[-1]
    items = "".join('<li><span>%s<i>%s</i></span><b>%s</b></li>' % (esc(what), esc(how), esc(err)) for what, err, how in rows)
    return '<div class="cases"><ul>%s</ul><p>%s</p></div>' % (items, esc(result))


def body_status(card):
    rows = status_rows((ROOT / card["table"]).read_text(encoding="utf-8"))
    cells = "".join('<li class="s-%s"><span>%s</span><b>%s</b></li>' % (
        "on" if state == "enabled" else "off" if state == "disabled" else "mid", esc(feat), esc(state)) for feat, state in rows)
    return '<ul class="status">%s</ul>' % cells


def body_diagram(card):
    """Host on the left; on the target the PLC core in the middle, its clients around it, arrows labelled."""
    b, a = card["boxes"], card["arrows"]

    def box(key, cls=""):
        return '<div class="box %s %s"><b>%s</b><span>%s</span></div>' % (key, cls, esc(b[key]["name"]), esc(b[key]["note"]))

    def arrow(key, glyph, cls):
        return '<div class="arrow %s %s"><i>%s</i><span>%s</span></div>' % (key, cls, glyph, esc(a[key]))
    host = '<div class="box host"><b>%s</b><span>%s</span></div>' % tuple(esc(x) for x in card["host"])
    return ('<div class="diagram"><div class="side">%s<div class="link"><span>%s</span><i>&#8594;</i></div></div>'
            '<div class="target"><p class="where">%s</p><div class="grid">%s%s%s%s%s%s%s%s%s</div>%s</div></div>') % (
        host, esc(card["link"]), esc(card["target"]),
        box("rest"), arrow("rest_core", "&#8594;", "h"), box("core", "dark"), arrow("modbus_core", "&#8592;", "h"), box("modbus"),
        arrow("resmgr_core", "&#8593;", "v"), box("client"), arrow("client_resmgr", "&#8594;", "h"), box("resmgr", "dev"),
        '<div class="band">%s</div>' % box("slm"))


BODIES = {"image": body_image, "terminal": body_terminal, "status": body_status, "diagram": body_diagram, "cases": body_cases}

PAGE_CSS = """
@font-face { font-family: "Barlow Semi Condensed"; font-weight: 700; src: url("%(font)s") format("woff2"); }
:root { %(palette)s }
* { box-sizing: border-box; margin: 0; }
html, body { width: %(w)dpx; height: %(h)dpx; overflow: hidden; background: var(--panel); color: var(--ink); font: 22px/1.45 var(--font); }
.card { display: grid; grid-template-rows: auto 1fr auto; gap: var(--s5); height: 100%%; padding: var(--s7) var(--s7) var(--s6); }
h1 { font: 700 54px/1.05 var(--display); letter-spacing: -.01em; }
header p { margin-top: var(--s3); color: var(--quiet); max-width: 70ch; }
.body { min-height: 0; display: flex; }
.body > * { flex: 1; min-width: 0; }
footer { display: flex; justify-content: space-between; gap: var(--s5); font-size: 17px; color: var(--quiet); border-top: 1px solid var(--rule); padding-top: var(--s3); }
footer code { font-family: var(--mono); }
.shot { overflow: hidden; border: var(--rail) solid var(--ink); background: var(--surface); display: flex; justify-content: center; }
.shot img { height: calc(100%% + var(--crop)); margin-top: calc(-1 * var(--crop)); max-width: none; }
.term { background: var(--code-bg); color: var(--code-ink); font: 21px/1.42 var(--mono); padding: var(--s5) var(--s6); overflow: hidden;
  border-left: 6px solid var(--liquid); white-space: pre-wrap; column-gap: var(--s7); column-fill: auto; }
.term .step { display: block; break-inside: avoid; margin-bottom: var(--s3); }
.term .cmd { color: #ffffff; font-weight: 700; }
.term .gap { color: var(--rule); }
.status { list-style: none; padding: 0; columns: 2; column-gap: var(--s6); font-size: 20px; }
.status li { break-inside: avoid; display: flex; justify-content: space-between; gap: var(--s4); padding: var(--s2) 0; border-bottom: 1px solid var(--rule); }
.status b { white-space: nowrap; font-weight: 700; }
.status .s-on b { color: var(--link); }
.status .s-off b { color: var(--quiet); font-weight: 400; }
.status .s-mid b { color: var(--ink); }
.diagram { display: grid; grid-template-columns: 290px 1fr; gap: var(--s5); }
.side { display: flex; flex-direction: column; justify-content: center; gap: var(--s4); }
.link { display: flex; align-items: center; gap: var(--s3); font-size: 19px; color: var(--quiet); }
.link i, .arrow i { font-style: normal; color: var(--liquid); font-size: 40px; line-height: 1; }
.target { border: var(--rail) solid var(--ink); background: var(--surface); padding: var(--s4) var(--s5) var(--s5); display: flex; flex-direction: column; gap: var(--s3); }
.where { font: 700 24px/1.2 var(--display); color: var(--quiet); }
.grid { flex: 1; display: grid; grid-template-columns: 1fr 120px 1fr 120px 1fr; grid-template-rows: 1fr 80px 1fr; gap: 0 var(--s2); }
.box { background: var(--panel); border: 1px solid var(--rule); padding: var(--s3) var(--s4); display: flex; flex-direction: column; justify-content: center; }
.box b { font: 700 30px/1.1 var(--display); }
.box span { font-size: 18px; color: var(--quiet); }
.box.host { background: var(--surface); border: var(--rail) solid var(--ink); }
.box.dark { background: var(--ink); color: var(--surface); border-color: var(--ink); }
.box.dark span { color: var(--code-ink); }
.box.dev { border: 3px solid var(--liquid); background: var(--see-bg); }
.arrow { display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; font-size: 16px; color: var(--quiet); line-height: 1.25; }
.grid .rest { grid-area: 1 / 1; } .grid .rest_core { grid-area: 1 / 2; } .grid .core { grid-area: 1 / 3; }
.grid .modbus_core { grid-area: 1 / 4; } .grid .modbus { grid-area: 1 / 5; } .grid .resmgr_core { grid-area: 2 / 3; }
.grid .client { grid-area: 3 / 1; } .grid .client_resmgr { grid-area: 3 / 2; } .grid .resmgr { grid-area: 3 / 3; }
.arrow.v { flex-direction: row; gap: var(--s3); justify-content: flex-start; padding-left: var(--s5); }
.band { border-top: 3px dashed var(--rule); padding-top: var(--s3); }
.cases { display: flex; flex-direction: column; gap: var(--s4); }
.cases ul { list-style: none; padding: 0; columns: 2; column-gap: var(--s6); font-size: 19px; line-height: 1.25; }
.cases li { break-inside: avoid; display: flex; justify-content: space-between; align-items: baseline; gap: var(--s4);
  padding: var(--s1) 0; border-bottom: 1px solid var(--rule); }
.cases li i { display: block; font: 15px/1.3 var(--mono); font-style: normal; color: var(--quiet); }
.cases li b { font: 700 16px/1 var(--mono); white-space: nowrap; }
.cases p { font: 700 24px/1.2 var(--display); }
.band .box { background: transparent; border: 0; padding: 0; flex-direction: row; align-items: baseline; gap: var(--s4); }
"""


def card_html(card, cfg, size=None):
    if card["kind"] not in BODIES:
        raise GalleryError("%s: unknown kind %s" % (card["id"], card["kind"]))
    w, h = size or cfg["size"]
    css = PAGE_CSS % {"font": data_url(FONT), "palette": palette(), "w": w, "h": h}
    if card.get("term_px"):
        css += ".term { font-size: %dpx; }" % card["term_px"]
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head><body>'
            '<main class="card"><header><h1>%s</h1><p>%s</p></header><div class="body">%s</div>'
            '<footer><span>%s · <code>%s</code></span><span>%s</span></footer></main></body></html>') % (
        esc(card["title"]), css, esc(card["title"]), esc(card["caption"]), BODIES[card["kind"]](card),
        esc(cfg["mark"]), esc(card["source"]), esc(cfg["footer"]))


def devpost_cards(cfg):
    """The 3:2 set: a card with "use" is the named card with this id and any title or caption given here."""
    dp = cfg["devpost"]
    by_id = {c["id"]: c for c in cfg["cards"]}
    cards = []
    for entry in dp["cards"]:
        if "use" in entry:
            if entry["use"] not in by_id:
                raise GalleryError("%s: no card %s" % (entry["id"], entry["use"]))
            card = dict(by_id[entry["use"]])
            card.update({k: v for k, v in entry.items() if k != "use"})
        else:
            card = dict(entry)
        card.setdefault("term_px", dp.get("term_px"))
        if len(card["caption"]) > dp["caption_max"]:
            raise GalleryError("%s: caption is %d characters, the form keeps %d" % (card["id"], len(card["caption"]), dp["caption_max"]))
        cards.append(card)
    return cards


def readme(cfg, cards=None, intro=None):
    lines = ["# Gallery", "", "_Generated by `scripts/gallery.py` from `deck/gallery.json`; do not edit by hand._", "",
             cfg["footer"], ""] + ([intro, ""] if intro else [])
    for card in cfg["cards"] if cards is None else cards:
        lines += ["## %s" % card["title"], "", "![%s](%s.png)" % (card["caption"], card["id"]), "",
                  card["caption"] + " Source: `%s`." % card["source"], ""]
    return "\n".join(lines)


def load():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def devpost_readme(cfg):
    w, h = cfg["devpost"]["size"]
    intro = ("The submission form's image gallery: %d images at %d x %d (3:2), in this order; the first is also the "
             "thumbnail. Each caption below is the one to paste for its image." % (len(cfg["devpost"]["cards"]), w, h))
    return readme(cfg, devpost_cards(cfg), intro)


SOCIAL_CSS = """
@font-face { font-family: "Barlow Semi Condensed"; font-weight: 700; src: url("%(font)s") format("woff2"); }
:root { %(palette)s }
* { box-sizing: border-box; margin: 0; }
html, body { width: %(w)dpx; height: %(h)dpx; overflow: hidden; background: var(--panel); color: var(--ink); font: 24px/1.35 var(--font); }
.og { display: grid; grid-template-columns: 1fr auto; align-items: center; height: 100%%; padding-right: 56px; }
.words { display: flex; flex-direction: column; height: 100%%; padding: 56px var(--s7) 48px 64px; min-width: 0; }
.mark { display: flex; align-items: center; gap: var(--s5); }
.mark img { width: 88px; height: 88px; }
h1 { font: 700 84px/1 var(--display); letter-spacing: -.015em; }
.line { margin-top: var(--s5); font: 700 34px/1.15 var(--display); color: var(--quiet); max-width: 22ch; }
.facts { list-style: none; padding: 0; margin-top: auto; display: flex; flex-direction: column; gap: var(--s3); }
.facts li { border-left: 6px solid var(--liquid); padding: var(--s1) 0 var(--s1) var(--s4); }
.facts code { font: 22px var(--mono); }
.note { margin-top: var(--s5); font-size: 17px; color: var(--quiet); }
.view { width: %(vw)dpx; height: %(vh)dpx; overflow: hidden; border: var(--rail) solid var(--ink); background: var(--panel); }
.view img { display: block; width: %(iw)dpx; max-width: none; margin: -%(top)dpx 0 0 -%(left)dpx; }
"""


def png_width(path):
    head = path.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n":
        raise GalleryError("%s is not a PNG" % path.relative_to(ROOT))
    return int.from_bytes(head[16:20], "big")


def social_facts(cfg):
    """The social card's facts; a fact that names a log must match a line of it (re.M)."""
    facts = []
    for fact in cfg["social"]["facts"]:
        if "log" in fact:
            log = (ROOT / fact["log"]).read_text(encoding="utf-8")
            if not re.search(fact["match"], log, re.M):
                raise GalleryError("social: %r is not in %s" % (fact["match"], fact["log"]))
        facts.append(fact["text"])
    return facts


def fact_html(text):
    return re.sub(r"(/dev/\S+)", r"<code>\1</code>", esc(text))


def social_html(cfg):
    sc = cfg["social"]
    w, h = sc["size"]
    x, y, cw, ch = sc["crop"]
    scale = sc["view_w"] / cw
    css = SOCIAL_CSS % {"font": data_url(FONT), "palette": palette(), "w": w, "h": h, "vw": sc["view_w"],
                        "vh": round(ch * scale), "iw": round(png_width(ROOT / sc["image"]) * scale),
                        "top": round(y * scale), "left": round(x * scale)}
    items = "".join("<li>%s</li>" % fact_html(t) for t in social_facts(cfg))
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head><body>'
            '<main class="og"><div class="words"><div class="mark"><img src="%s" alt=""><h1>%s</h1></div>'
            '<p class="line">%s</p><ul class="facts">%s</ul><p class="note">%s</p></div>'
            '<div class="view"><img src="%s" alt="%s"></div></main></body></html>') % (
        esc(sc["name"]), css, data_url(ROOT / sc["logo"]), esc(sc["name"]), esc(sc["line"]), items,
        esc(cfg["footer"]), data_url(ROOT / sc["image"]), esc(sc["alt"]))


def social_readme(cfg):
    sc = cfg["social"]
    w, h = sc["size"]
    return "\n".join(["# Social preview", "", "_Generated by `scripts/gallery.py` from `deck/gallery.json`; do not edit by hand._", "",
                      "One image at %d x %d for the repository's social preview (Settings, General, Social preview) and "
                      "link previews." % (w, h), "", "![%s](%s.png)" % (esc(sc["alt"]), sc["id"]), "",
                      "Source: `%s`." % sc["source"], ""])


def render(size, pages, out):
    from playwright.sync_api import sync_playwright
    w, h = size
    problems = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": w, "height": h})
        for card_id, text in pages.items():
            page.set_content(text, wait_until="load")
            page.evaluate("document.fonts.ready")
            over = page.evaluate("""() => [...document.querySelectorAll('.body, .term, .status, .target, header, footer, .words, .facts')]
                .filter(e => e.scrollHeight > e.clientHeight + 1 || e.scrollWidth > e.clientWidth + 1).map(e => e.className || e.tagName)""")
            over += page.evaluate("""() => [...document.querySelectorAll('.cases ul')]
                .filter(e => e.getBoundingClientRect().bottom > e.parentElement.getBoundingClientRect().bottom + 1).map(() => 'cases')""")
            if over:
                problems.append("%s: content cut off in %s" % (card_id, ", ".join(over)))
            page.screenshot(path=str(out / ("%s.png" % card_id)))
        browser.close()
    return problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--html-only", metavar="DIR", help="write the card pages to DIR (3:2 set in DIR/devpost), no browser")
    ap.add_argument("--set", choices=("all", "main", "devpost", "social"), default="all", help="which set to render (default all)")
    a = ap.parse_args(argv)
    cfg = load()
    sets = []
    try:
        if a.set in ("all", "main"):
            sets.append((OUT, cfg["size"], {c["id"]: card_html(c, cfg) for c in cfg["cards"]}, readme(cfg)))
        if a.set in ("all", "devpost"):
            size = cfg["devpost"]["size"]
            sets.append((ROOT / cfg["devpost"]["out"], size,
                         {c["id"]: card_html(c, cfg, size) for c in devpost_cards(cfg)}, devpost_readme(cfg)))
        if a.set in ("all", "social"):
            sc = cfg["social"]
            sets.append((ROOT / sc["out"], sc["size"], {sc["id"]: social_html(cfg)}, social_readme(cfg)))
    except (GalleryError, KeyError, OSError) as e:
        print("gallery: %s" % e, file=sys.stderr)
        return 1
    problems = []
    for out, size, pages, text in sets:
        if a.html_only:
            out = Path(a.html_only) / out.relative_to(OUT)
            out.mkdir(parents=True, exist_ok=True)
            for card_id, page in pages.items():
                (out / ("%s.html" % card_id)).write_text(page, encoding="utf-8")
            continue
        out.mkdir(parents=True, exist_ok=True)
        problems += render(size, pages, out)
        (out / "README.md").write_text(text, encoding="utf-8")
        print("gallery: %d images in %s" % (len(pages), out.relative_to(ROOT)))
    for p in problems:
        print("gallery: %s" % p, file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
