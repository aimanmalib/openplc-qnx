# Demo video script

The script for the demo video (≤ 170 s, 1080p, English captions burned in, no third-party music).
This is version 4 (135 s, ADR 0057). It opens on the CPU hog run recorded on the target and adds the
Editor, the priorities, the watchdog, the attacks, the advisor, the upstream reports and the second codelab.
The video sources are in [`video/`](../../video/): `skrip.json` (spoken lines), `filem.json` (start of each line, words
on screen, media time of each cut), `index.tmpl` (the scenes), `assets.txt` (takes and stills, put in place by
`scripts/video-assets.sh`). `video/JANA.json` records the sha256 and loudness of the final file; the mp4 is not in git.
Captions are in [`sari-kata.srt`](sari-kata.srt); the spoken lines below are the same text.
Every claim on screen links to a committed log (column "Source").

This is an educational prototype, not for controlling real machinery.

## Takes and data

| Input | What it shows | Made by |
|---|---|---|
| `results/qnx/hog-record.jsonl` | 40 readings of `/dev/openplc` under 4 CPU hogs at priority 12: level, pump, alarm, PLC state; no clock | `scripts/qnx-cpuhog.sh` (`hog_watch.py --record`), drawn by `scripts/video-hog.py` |
| `editor.mp4` | the OpenPLC Editor uploading the tank program to the runtime on the target | `scripts/editor-clip.sh` (ADR 0036) |
| `tank-term.mp4`, `tank-page.webm` | `/dev/openplc`, the stop input, a refused write, `kill -9` of the REST server; the tank page on the same clock | `demo/tank/video/terminal-steps.txt` |
| `advisor-term.mp4`, `tank-page-advisor.webm` | the advisor as user 1101: its sentences, a refused write, `kill -9` of the advisor | `demo/tank/video/advisor-steps.txt` |
| `codelab-*.webm`, `codelab-safe-*.webm` | the two codelabs in English and Malay, scrolled | `scripts/video-page.py` |

The takes stay outside the repository (`OPENPLC_QNX_RAKAMAN`); `results/qnx/video-takes.log` records them.

## Scenes

| Time (s) | Picture | Spoken line (caption) | Source |
|---|---|---|---|
| 0–10.4 | `hog-record.jsonl` drawn as a chart: tank level between the band marks 300 and 800, pump-on stretches below; chips: 4 hogs × priority 12, REST server no answer, PLC RUNNING in 40 of 40 readings, 0 alarms; the late-scan line of the traced run | "Four CPU hogs take every core above the web server. The web server stops answering. The PLC keeps the tank between its marks." | `results/qnx/hog-record.jsonl`, `beban-cpu.log`, `beban-trace.log` |
| 10.4–22 | title card, then the OpenPLC Editor: upload log ending in compilation complete and PLC started, then the program with live values | "This is OpenPLC Runtime v4, an open-source PLC, running on QNX 8.0. The OpenPLC Editor uploads the tank program, and the target compiles it." | the `editor.mp4` take (ADR 0036), `results/qnx/T3.md` |
| 22–34 | layout diagram; each part appears as it is named, with its priority: `/dev/openplc` service 20, 4 CPU hogs 12, REST server 10, `slm` | "Each part is its own process, with its own user. The I/O service runs at priority 20, the hogs at 12, the web server at 10. The slm supervisor starts them." | `results/qnx/beban-cpu.log:21`, `:22` |
| 34–50.4 | `tank-term`: `ls /dev/openplc`, `cat`, `echo 1 > ix/0.3`, a refused write to an output; `tank-page` beside it, pump off | "A QNX resource manager shows the PLC's inputs and outputs as files. A shell can be a sensor: I write 1 to the stop input, and the PLC holds the pump off. A write to an output is refused." | `results/qnx/resmgr-fungsi.log`, `results/qnx/tangki-devfs.log` |
| 50.4–60.6 | `tank-term`: `pidin` before, `kill -9` of the REST server, `pidin` after; the PIDs before and after beside it | "I kill the web server with kill -9. The PLC core keeps its process ID and keeps scanning. slm starts the server again." | the `tank-term` take, `results/qnx/T3-after-kill.md` |
| 60.6–70.2 | 17 of 17 and five of the watchdog's PASS lines | "If the scan itself stops, a watchdog process moves the outputs to a safe state and restarts the core. 17 of 17 checks passed." | `results/qnx/watchdog.log` |
| 70.2–80.2 | three attack rows with their errno (write an output EACCES, kill the core EPERM, read its memory EPERM), then 34 of 34 | "Other users on the target tried 34 attacks: write an output, kill the core, read its memory. QNX refused all 34." | `results/qnx/serangan.md` |
| 80.2–90.6 | `advisor-term`: the advisor's English and Malay sentences, `--probe-write` refused (EACCES), `kill -9` of the advisor, `plc=RUNNING`; the tank page beside it, ending on "advisor not running" | "An advisor explains the tank in English and Malay. It runs as its own user and can't write an output. I kill it, and the PLC keeps the tank without it." | the `advisor-term` take, `results/qnx/video-takes.log` |
| 90.6–103.4 | the nine patch titles with their upstream issue or pull request, the two aports pull requests; then the three QNX ports of OpenPLC side by side | "Nine small patches make OpenPLC build and run on QNX. Each one has an upstream issue or pull request, and two Python packages wait as pull requests to qnx-ports." | `patches/`, README "Upstream" and "Other OpenPLC work on QNX" |
| 103.4–117.4 | one row per suite: 21 of 21, 466 of 489, 8 of 11, each with its file | "OpenPLC's own tests ran on the target: 21 of 21 end-to-end steps, 466 of 489 applicable pytest tests, and 8 of 11 third-party programs." | `results/qnx/T3.md`, `T2.md`, `compat.md` |
| 117.4–127.4 | both codelabs, English then Malay, scrolled | "Two codelabs, in English and Malay: a PLC on a fresh QNX image, and a safe-state output as a resource manager. No hardware needed." | `results/qnx/T5.log`, `results/qnx/codelab-safe.log` |
| 127.4–135 | end card: repository, hackathon and track, codelabs, prototype notice, trademarks | "Educational prototype, not for controlling real machinery." | — |

No timing figures and no comparison with another operating system appear in the video. The late-scan line is a
count from the runtime's own scan counter (forum 45882).
