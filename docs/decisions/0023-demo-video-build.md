# ADR 0023: The demo video is built from committed sources by the hackathon video engine; the mp4 stays out of git

- Status: accepted
- Date: 2026-12-01
- Revised by ADR 0026 (the end card carries no tool label).

## Context

PRD 8 and plan row P23 ask for a demo video of at most 170 s with the owner's voice, English
captions burned in, no third-party music and an end card with a voice label and the prototype notice. The
takes from P22 are outside the repository. PRD 4.12 forbids files over 5 MB in git.

## Decision

- The video is built with the shared engine: `python3 -P -E ~/hackathon/pakej video suara|bina|akhir <repo>`
  (voice = the owner's voice through `vp`, Hyperframes render, two-pass loudness normalisation).
- Committed sources in `video/`: `skrip.json` (spoken lines; `sari` = caption = the line in
  `docs/hantar/SKRIP-VIDEO.md`, `baca` = the same line spelled out for the voice), `filem.json` (length, start of
  each line, every word on screen, media time of each terminal and page cut), `index.tmpl` (scenes; colours and
  faces from the deck tokens), `assets.txt` (takes and stills), `garis.json` (voice id), `JANA.json` (sha256,
  loudness and length of the final file).
- `scripts/video-assets.sh` copies the takes from `OPENPLC_QNX_RAKAMAN` into `video/assets/` as H.264 with a
  keyframe every half second, so a cut can start at any media time. The tank page take is cropped to the page.
- Not in git: `video/assets/`, `video/work/` (voice cache), `video/out/`, `video/index.html` (generated) and
  `video/*.mp4`. The final file is copied to the owner's file drop with the same sha256 as in `JANA.json`.
- The spoken lines took 82 s, not the 168 s of the first script, so the video is 102 s with the same scene order.
  Long pauses would only pad it. The cuts inside the `/dev/openplc` and `kill -9` scenes jump forward in the
  terminal take to keep each spoken sentence on the matching command.
- `docs/hantar/sari-kata.srt` is generated from the built captions (`scripts/video-srt.py`), so the caption file
  for an upload has the times of the real video.

## Consequences

- Changing a word on screen or a cut = edit `filem.json`, then `pakej video bina` and `akhir`. Changing a spoken
  line = edit `skrip.json` and the matching line in `SKRIP-VIDEO.md` (a test checks they match), then `suara`
  (uses voice credits), `bina`, `akhir`.
- `tests/unit/test_video_film.py` checks the sources agree (keys, assets, clip ends, length, end card, banned
  words and timing figures).
- The owner's Editor clip (O5), if it arrives, replaces the Editor still: add it to `assets.txt` and swap the
  `s2b` scene.
