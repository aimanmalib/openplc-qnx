# Demo video script

The script for the demo video (≤ 170 s, 1080p, English captions burned in, no third-party music).
Slice P22 recorded the raw takes; slice P23 built the first video (102 s). This is version 2 (94 s), built from the same
takes with `python3 -P -E ~/hackathon/pakej video …`.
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
| stills | status table (`docs/gallery/05-status.png`) | slice P21 |

`tank-term` and `tank-page` are one take on one clock: the moment the stop input goes to 1 in the
terminal, the pump on the page goes off.

## Scenes

| Time (s) | Picture | Spoken line (caption) | Source |
|---|---|---|---|
| 0–9.6 | `tank-page` full frame, then `uname -a` from `tank-term` in a lower panel | "This open-source PLC now runs on QNX 8.0. The tank, the PLC program and this page all run on the target." | `results/qnx/video-takes.log`, `results/qnx/g0-inventori.log` |
| 9.6–22.8 | title card, then `tank-page` full frame: the tank is simulated on the same target, in QEMU | "PLC labs need hardware that many students do not have. I wanted a PLC lab that runs in a virtual machine. A PLC must scan its program on time, every time. QNX is built for that." | README "Why QNX for a PLC" |
| 22.8–33.2 | `install.mp4` sped up, then `openplc-ctl status` | "One command installs the port. It builds the PLC core and the user's program on the target with QNX clang. The service starts under the slm supervisor." | `results/qnx/install-bersih.log`, `results/qnx/g1-running.log` |
| 33.2–49.6 | `tank-term`: `ls /dev/openplc`, `cat`, `echo 1 > ix/0.3`; `tank-page` beside it, pump off | "A small QNX resource manager shows the PLC's inputs and outputs as files under /dev/openplc. I write 1 to the stop input. The PLC holds the pump off. Outputs belong to the PLC, so a write to them is refused." | `results/qnx/resmgr-fungsi.log`, `results/qnx/tangki-devfs.log` |
| 49.6–60.6 | `tank-term`: `pidin` before, `kill -9` of the REST server, `openplc-ctl status`, `pidin` after; beside it the two PIDs before and after (plc_main 18141217 both times; REST server 18014240, then 19333152) | "Each service is its own process. I kill the REST server. The PLC core keeps scanning. The supervisor starts the server again." | `results/qnx/tangki-devfs.log`, the `tank-term` take |
| 60.6–78.6 | one row per suite, each figure appears as it is spoken (21 of 21, 6 of 6, 466 of 489) with the file it comes from; then the status table still | "OpenPLC's own tests run on the port. 21 of 21 end-to-end steps, 6 of 6 C++ test programs, and 466 of 489 applicable pytest tests passed. Every failure has a written reason." | `results/status-port.md`, `results/qnx/T1.md`, `T2.md`, `T3.md` |
| 78.6–94 | `codelab-en`, then `codelab-ms`; end card | "The codelab is in English and in Malay. Educational prototype, not for controlling real machinery." | `codelab/`, `docs/codelab/` |

End card text: "OpenPLC Runtime on QNX 8.0 · github.com/aimanmalib/openplc-qnx · Codelab in English and Bahasa Melayu ·
educational prototype, not for controlling real machinery · OpenPLC is a project of Autonomy Logic; QNX is a
trademark of BlackBerry Limited." No timing figures and no comparison with another operating system appear in the video.

## Editor clip

There is no recorded OpenPLC Editor clip, so version 2 shows no Editor scene and the narration does not name the
Editor. The Editor build is documented with its still in the codelab and in `docs/img/editor-tank-build.png`
(ADR 0022).
