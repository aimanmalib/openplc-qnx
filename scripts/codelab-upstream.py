#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Write the English codelabs in the layout the qnx/codelabs repository takes.

    codelab-upstream.py --out <codelabs checkout> --published YYYY-MM-DD [--id <id>]

writes <out>/markdown/<id>/<id>.md and the images it shows, next to it, for every page in the
"upstream" block of codelab/site/site.json (or only the page with --id). Nothing else in <out> is
touched: the qnx/codelabs guide accepts changes under markdown/<id>/ only.

What changes against codelab/en: `id` (the folder and URL name in qnx/codelabs), `title` and the
page heading when the block gives one, `published` (the day the copy is first proposed),
`feedback_link` (the qnx/codelabs issues page), HTML comments dropped (the T5 markers are for this
repository's tests, ADR 0008), image paths flattened to the file name (the layout every qnx/codelabs
folder uses), and one line in the Overview step pointing to the Malay page. Standard library only.
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "codelab" / "site" / "site.json"

META = re.compile(r"^([a-z_]+):\s*(.*)$")
COMMENT = re.compile(r"<!--.*?-->\n?", re.S)
IMAGE = re.compile(r"^(!\[[^\]]*\]\()([^)\s]+)(\)\s*)$", re.M)
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class UpstreamError(ValueError):
    pass


def convert(text, published, conf):
    """Return (markdown, [image paths as written in the source])."""
    if not DATE.match(published):
        raise UpstreamError(f"published must be YYYY-MM-DD, got {published!r}")
    head, sep, body = text.partition("\n\n")
    if not sep:
        raise UpstreamError("no blank line after the metadata block")
    meta, seen = [], set()
    for line in head.splitlines():
        m = META.match(line)
        if not m:
            raise UpstreamError(f"not a metadata line: {line!r}")
        key = m.group(1)
        seen.add(key)
        if key == "id" and conf.get("id"):
            line = f"id: {conf['id']}"
        elif key == "title" and conf.get("title"):
            line = f"title: {conf['title']}"
        elif key == "published":
            line = f"published: {published}"
        elif key == "feedback_link":
            line = f"feedback_link: {conf['feedback_link']}"
        meta.append(line)
    for key in ("id", "published", "feedback_link", "status"):
        if key not in seen:
            raise UpstreamError(f"metadata has no {key}")
    body = COMMENT.sub("", body).lstrip("\n")
    body = re.sub(r"\n{3,}", "\n\n", body)
    if conf.get("title"):
        body, n = re.subn(r"^# .*$", lambda _: f"# {conf['title']}", body, count=1, flags=re.M)
        if not n:
            raise UpstreamError("no page heading to retitle")

    images = [m.group(2) for m in IMAGE.finditer(body)]
    for src in images:
        if "://" in src or src.startswith("/") or ".." in Path(src).parts:
            raise UpstreamError(f"image path must be relative to the page: {src}")
    names = [Path(s).name for s in images]
    if len(set(names)) != len(names):
        raise UpstreamError("two images share a file name")
    body = IMAGE.sub(lambda m: m.group(1) + Path(m.group(2)).name + m.group(3), body)

    steps = list(re.finditer(r"^## ", body, re.M))
    if len(steps) < 2:
        raise UpstreamError("need an Overview step followed by at least one more step")
    line = conf["other_language"].format(url=conf["other_language_url"])
    cut = steps[1].start()
    body = body[:cut].rstrip("\n") + "\n\n" + line + "\n\n" + body[cut:]
    return "\n".join(meta) + "\n\n" + body, images


def page_id(text):
    for line in text.split("\n\n", 1)[0].splitlines():
        m = META.match(line)
        if m and m.group(1) == "id":
            return m.group(2).strip()
    raise UpstreamError("metadata has no id")


def pages(block, only=None):
    """One conf per page: the shared keys of the block plus the page's own."""
    shared = {k: v for k, v in block.items() if k != "pages"}
    out = [{**shared, **page} for page in block["pages"]]
    if only is not None:
        out = [c for c in out if c.get("id") == only]
        if not out:
            raise UpstreamError(f"no page with id {only}")
    return out


def write(out, published, conf, root=ROOT):
    src = root / conf["page"]
    text = src.read_text()
    pid = conf.get("id") or page_id(text)
    md, images = convert(text, published, conf)
    folder = Path(out) / "markdown" / pid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{pid}.md").write_text(md)
    written = [folder / f"{pid}.md"]
    for rel in images:
        image = root / conf["images"] / rel
        if not image.is_file():
            raise UpstreamError(f"image not found: {image}")
        shutil.copyfile(image, folder / Path(rel).name)
        written.append(folder / Path(rel).name)
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True, help="a qnx/codelabs checkout")
    ap.add_argument("--published", required=True, help="YYYY-MM-DD")
    ap.add_argument("--id", help="only the page with this id")
    args = ap.parse_args(argv)
    if not (Path(args.out) / "markdown").is_dir():
        print(f"{args.out}: no markdown/ folder; is this a qnx/codelabs checkout?", file=sys.stderr)
        return 2
    try:
        for conf in pages(json.loads(SITE.read_text())["upstream"], args.id):
            for path in write(args.out, args.published, conf):
                print(path)
    except UpstreamError as err:
        print(f"codelab-upstream: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
