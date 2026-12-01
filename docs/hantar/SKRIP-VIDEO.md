# Demo video script

The script for the demo video (≤ 170 s, 1080p, English captions burned in, no third-party music).
Slice P22 recorded the raw takes; slice P23 built the video (102 s) with `python3 -P -E ~/hackathon/pakej video …`.
The video sources are in [`video/`](../../video/): `skrip.json` (spoken lines), `filem.json` (start of each line, words
on screen, media time of each cut), `index.tmpl` (the scenes), `assets.txt` (takes and stills, put in place by
`scripts/video-assets.sh`). `video/JANA.json` records the sha256 and loudness of the final file; the mp4 is not in git.
The spoken lines came out shorter than the first plan, so the scenes are shorter; their order is the same.
Captions are in [`sari-kata.srt`](sari-kata.srt); the spoken lines below are the same text.
Every claim on screen links to a committed log (column "Source").

This is an educational prototype, not for controlling real machinery.

## Takes

`scripts/qnx-video-takes.sh` records them from the QNX target and writes the record of the run to
[`results/qnx/video-takes.log`](../../results/qnx/video-takes.log) (names, lengths, sha256). The files stay
outside the repository (`OPENPLC_QNX_RAKAMAN`); the video embeds them.

| Take | What it shows | Made by |
|---|---|---|
| `install.mp4` | `sh port/qnx/install-qnx.sh` on the target, then `openplc-ctl status` (second run on the lab image) | `demo/tank/video/install-steps.txt` |
| `tank-term.mp4` | `uname -a`, `ls /dev/openplc`, reading the I/O files, the stop input (simulated), a refused write to an output, `kill -9` of the REST server | `demo/tank/video/terminal-steps.txt` |
| `tank-page.webm` | the tank page served by `web.py --io devfs` on the target, recorded during `tank-term` | `scripts/video-page.py` |
| `codelab-en.webm`, `codelab-ms.webm` | the English and Malay codelab pages, scrolled | `scripts/video-page.py` |
| stills | Editor building the tank project (`docs/img/editor-tank-build.png`), status table, architecture (`docs/gallery/`) | slice P21 |

`tank-term` and `tank-page` are one take on one clock: the moment the stop input goes to 1 in the
terminal, the pump on the page goes off.

## Scenes

| Time (s) | Picture | Spoken line (caption) | Source |
|---|---|---|---|
| 0–9.6 | `tank-page` full frame, then `uname -a` from `tank-term` in a lower panel | "This open-source PLC now runs on QNX 8.0. The tank, the PLC program and this page all run on the target." | `results/qnx/video-takes.log`, `results/qnx/g0-inventori.log` |
| 9.6–23.2 | title card, then the Editor still | "PLC labs need hardware that many students do not have. I wanted a PLC lab that runs in a virtual machine. A PLC must scan its program on time, every time. QNX is built for that." | README "Why QNX for a PLC" |
| 23.2–37.2 | `install.mp4` sped up, then the Editor still with the upload path named | "One command installs the port. It builds the PLC core and the user's program on the target with QNX clang. The service starts. The program is built in the official OpenPLC Editor and uploaded over the REST API." | `results/qnx/install-bersih.log`, `results/qnx/g1-running.log` |
| 37.2–53.6 | `tank-term`: `ls /dev/openplc`, `cat`, `echo 1 > ix/0.3`; `tank-page` beside it, pump off | "A small QNX resource manager shows the PLC's inputs and outputs as files under /dev/openplc. I write 1 to the stop input. The PLC holds the pump off. Outputs belong to the PLC, so a write to them is refused." | `results/qnx/resmgr-fungsi.log`, `results/qnx/tangki-devfs.log` |
| 53.6–63.2 | `tank-term`: `kill -9` of the REST server, `pidin` before and after, `plc=RUNNING` | "Each service is its own process. I kill the REST server. The PLC core keeps scanning. The supervisor starts the server again." | `results/qnx/tangki-devfs.log` |
| 63.2–82.4 | status table still, then `EVIDENCE.md` | "OpenPLC's own tests run on the port. 21 of 21 end-to-end steps, 6 of 6 C++ test programs, and 466 of 489 applicable pytest tests passed. Every failure has a written reason." | `results/status-port.md`, `results/qnx/T1.md`, `T2.md`, `T3.md` |
| 82.4–102 | `codelab-en`, then `codelab-ms`; end card | "A codelab in English and in Malay teaches the resource manager. I built this with Claude Code and the QNX agent skills. I chose the scope and approved each public step. Educational prototype, not for controlling real machinery." | `codelab/`, `AI_USAGE.md` |

End card text: "OpenPLC Runtime on QNX 8.0 · educational prototype, not for controlling real machinery ·
Voice: AI clone of the author's own voice · OpenPLC is a project of Autonomy Logic; QNX is a trademark of
BlackBerry Limited." No timing figures and no comparison with another operating system appear in the video.

## Editor clip

The plan made a recorded OpenPLC Editor clip the core of the 35–70 s scene. P22 did not record one: the
Editor drive used for the payload (`scripts/editor-build.mjs`) only builds, it does not connect to a
runtime. The scene uses the Editor still from the real build (P2b) and names the REST upload, which the
`install`/`tank` takes and `results/qnx/g1-running.log` show. When the owner's Windows clip
(`docs/hantar/RAKAM-EDITOR.md`) arrives before P23, it replaces the still. See ADR 0022.
