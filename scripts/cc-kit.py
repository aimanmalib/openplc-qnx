#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""Write the Community Choice draft kit (slice P-Q, ADR 0064).

    scripts/cc-kit.py --out DIR          three post images, the draft text and the reel assets in DIR
    scripts/cc-kit.py --out DIR --text   the draft text only

Words, colours, sizes and sources: docs/hantar/cc-kit.json. Each {name} in a text is read from a
results file (same shape as the landing page facts); a pattern that no longer matches stops the build.
The reel is cut by ffmpeg from DIR/<prefix>-reel/reel.sh, which this script writes next to its inputs
(frame and subtitle images, the source video): run it on a heavy-work machine, not here.
Nothing is posted: the kit is a draft for the owner.
"""
import argparse
import json
import re
import shlex
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONF = ROOT / "docs" / "hantar" / "cc-kit.json"


class BuildError(Exception):
    pass


def load(path=CONF):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def facts(conf, root=ROOT):
    out = {}
    for f in conf["facts"]:
        text = (root / f["file"]).read_text(encoding="utf-8")
        m = re.search(f["pattern"], text)
        if not m or len(m.groups()) != len(f["names"]):
            raise BuildError(f"{f['file']}: no line matches {f['pattern']!r}")
        out.update(zip(f["names"], m.groups()))
    youtube = json.loads((root / "video" / "TERBIT.json").read_text(encoding="utf-8"))["youtube"]
    out.update(devpost_url=conf["devpost_url"], site_url=conf["site_url"], youtube=youtube)
    return out


def fill(text, values):
    missing = [n for n in re.findall(r"\{(\w+)\}", text) if n not in values]
    if missing:
        raise BuildError(f"no value for {missing}")
    return text.format(**values)


def draft_text(conf, values):
    lines = [f"# {conf['out_prefix']}: Community Choice draft (not posted)", "",
             "Draft for the owner. A machine does not post this. The captions share the project and do not ask",
             "for votes (Devpost terms). Replace the Devpost placeholder after Submit.", "",
             conf["window"], ""]
    for i, p in enumerate(conf["posts"], 1):
        lines += [f"## Instagram post {i}: {conf['out_prefix']}-post{i}.png", "", fill(p["caption"], values), ""]
    lines += [f"## Instagram reel: {conf['out_prefix']}-reel.mp4", "", fill(conf["reel"]["caption"], values), ""]
    lines += ["## LinkedIn", "", fill(conf["linkedin"], values), "", "## Notice for every post", "", conf["trademark"], ""]
    return "\n".join(lines)


def srt_cues(text):
    """[(start, end, words)] in seconds."""
    def sec(t):
        h, m, s = t.replace(",", ".").split(":")
        return int(h) * 3600 + int(m) * 60 + float(s)
    cues = []
    for block in re.split(r"\n\s*\n", text.strip()):
        rows = block.strip().splitlines()
        if len(rows) >= 3 and "-->" in rows[1]:
            a, b = (x.strip() for x in rows[1].split("-->"))
            cues.append((sec(a), sec(b), " ".join(rows[2:]).strip()))
    return cues


def reel_cues(cues, segments):
    """Cues inside the kept segments, moved onto the cut's timeline."""
    out, offset = [], 0.0
    for a, b in segments:
        for s, e, words in cues:
            if s >= a and e <= b:
                out.append((round(s - a + offset, 3), round(e - a + offset, 3), words))
        offset += b - a
    return out


def reel_script(segments, cues, video, size, keep=1.0):
    """ffmpeg command: cut the segments, keep the top share of the picture (the source burns its own
    small subtitles at the bottom), set it in the frame and show each subtitle image in its window."""
    w, h = size
    parts = "".join(f"[0:v]trim={a}:{b},setpts=PTS-STARTPTS[v{i}];[0:a]atrim={a}:{b},asetpts=PTS-STARTPTS[a{i}];"
                    for i, (a, b) in enumerate(segments))
    joined = "".join(f"[v{i}][a{i}]" for i in range(len(segments)))
    graph = parts + f"{joined}concat=n={len(segments)}:v=1:a=1[cv][ca];[cv]crop=iw:trunc(ih*{keep}/2)*2:0:0,scale={w}:-2[sv];[1:v][sv]overlay=0:(H-h)/2[b0]"
    inputs = [f"-i {shlex.quote(video)}", "-loop 1 -i frame.png"]
    for i, (s, e, _) in enumerate(cues):
        inputs.append(f"-i sub-{i:02d}.png")
        graph += f";[b{i}][{i + 2}:v]overlay=0:H*0.70:enable='between(t,{s},{e})'[b{i + 1}]"
    last = f"[b{len(cues)}]"
    total = round(sum(b - a for a, b in segments), 3)
    return ("#!/bin/sh\nset -e\nffmpeg -y -hide_banner -loglevel error " + " ".join(inputs)
            + f" -filter_complex {shlex.quote(graph)} -map {shlex.quote(last)} -map '[ca]' -t {total}"
            + ' -c:v libx264 -preset medium -crf 21 -pix_fmt yuv420p -r 30 -c:a aac -b:a 128k -movflags +faststart "${KELUAR:-.}/reel.mp4"\n')


# ---- images (Pillow) ----

def _font(conf, kind, size, weight=None):
    from PIL import ImageFont
    f = ImageFont.truetype(str(ROOT / conf["fonts"][kind]), size)
    if weight:
        f.set_variation_by_name(weight)
    return f


def _wrap(draw, text, font, width):
    lines, line = [], ""
    for word in text.split():
        test = f"{line} {word}".strip()
        if draw.textlength(test, font=font) <= width or not line:
            line = test
        else:
            lines.append(line)
            line = word
    return lines + [line]


def _header(img, draw, conf, pad):
    from PIL import Image
    logo = Image.open(ROOT / conf["logo"]).convert("RGBA").resize((64, 64), Image.LANCZOS)
    img.paste(logo, (pad, pad), logo)
    draw.text((pad + 84, pad + 32), conf["kicker"], font=_font(conf, "mono", 26), fill=conf["colours"]["muted"], anchor="lm")


def post_image(conf, post, values):
    from PIL import Image, ImageDraw
    c, (w, h), pad = conf["colours"], conf["size"], 72
    img = Image.new("RGB", (w, h), c["bg"])
    draw = ImageDraw.Draw(img)
    _header(img, draw, conf, pad)
    y = pad + 120
    head = _font(conf, "display", 64, "Bold")
    for line in _wrap(draw, fill(post["headline"], values), head, w - 2 * pad):
        draw.text((pad, y), line, font=head, fill=c["text"])
        y += 76
    y += 24
    draw.text((pad, y), fill(post["stat"], values), font=_font(conf, "mono", 92), fill=c["accent"])
    y += 112
    draw.text((pad, y), post["stat_label"], font=_font(conf, "display", 34, "Medium"), fill=c["text"])
    y += 76
    shot = Image.open(ROOT / post["image"]).convert("RGB")
    room = h - pad - 72 - y
    scale = min((w - 2 * pad) / shot.width, room / shot.height)
    shot = shot.resize((round(shot.width * scale), round(shot.height * scale)), Image.LANCZOS)
    x = (w - shot.width) // 2
    draw.rectangle((x - 1, y - 1, x + shot.width, y + shot.height), outline=c["line"], width=1)
    img.paste(shot, (x, y))
    draw.text((pad, h - pad + 8), conf["footer"], font=_font(conf, "display", 24, "Regular"), fill=c["muted"], anchor="ls")
    return img


def reel_frame(conf, values):
    from PIL import Image, ImageDraw
    c, (w, h), pad = conf["colours"], conf["reel_size"], 72
    img = Image.new("RGB", (w, h), c["bg"])
    draw = ImageDraw.Draw(img)
    _header(img, draw, conf, pad + 80)
    y, head = pad + 250, _font(conf, "display", 72, "Bold")
    for line in _wrap(draw, fill(conf["reel"]["headline"], values), head, w - 2 * pad):
        draw.text((pad, y), line, font=head, fill=c["text"])
        y += 86
    draw.text((pad, h - pad - 120), conf["footer"], font=_font(conf, "display", 26, "Regular"), fill=c["muted"], anchor="ls")
    return img


def subtitle_image(conf, words):
    from PIL import Image, ImageDraw
    c, w = conf["colours"], conf["reel_size"][0]
    font = _font(conf, "display", 52, "SemiBold")
    probe = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    lines = _wrap(probe, words, font, w - 160)
    img = Image.new("RGBA", (w, 70 * len(lines) + 20), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        draw.text((w / 2, 10 + i * 70), line, font=font, fill=c["text"], anchor="mt")
    return img


def build(out, text_only=False, conf=None, root=ROOT):
    conf = conf or load()
    values = facts(conf, root)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    pre = conf["out_prefix"]
    written = [out / f"{pre}.md"]
    written[0].write_text(draft_text(conf, values), encoding="utf-8")
    if text_only:
        return written
    for i, post in enumerate(conf["posts"], 1):
        path = out / f"{pre}-post{i}.png"
        post_image(conf, post, values).save(path, optimize=True)
        written.append(path)
    reel = out / f"{pre}-reel"
    reel.mkdir(exist_ok=True)
    r = conf["reel"]
    cues = reel_cues(srt_cues((root / r["subtitles"]).read_text(encoding="utf-8")), r["segments"])
    reel_frame(conf, values).save(reel / "frame.png")
    for i, (_, _, words) in enumerate(cues):
        subtitle_image(conf, words).save(reel / f"sub-{i:02d}.png")
    shutil.copyfile(root / r["source"], reel / "source.mp4")
    (reel / "reel.sh").write_text(reel_script(r["segments"], cues, "source.mp4", conf["reel_size"], r["keep_top"]))
    written.append(reel / "reel.sh")
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--text", action="store_true", help="the draft text only")
    a = ap.parse_args(argv)
    try:
        for p in build(a.out, a.text):
            print(p)
    except BuildError as exc:
        print(f"cc-kit: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
