# ADR 0064: The Community Choice kit is generated from the results, and it is a draft

Status: accepted (14 Dec 2026).

## Context

Community Choice voting on Devpost runs 15-29 Jan 2027. The judges' round 6 asks for posts ready before then:
Instagram first (three posts and one reel under 30 s, no music), then one LinkedIn post. Posts in the owner's
name are the owner's to send. The numbers in them must match the logs, as everywhere else (ADR 0061), and
the Devpost terms forbid asking for or trading votes.

## Decision

- `scripts/cc-kit.py` writes the kit from `docs/hantar/cc-kit.json`: three 1080x1350 images (a headline,
  one counted result, a real screenshot from `docs/img/`), one 1080x1920 reel and one draft text with the
  captions and the LinkedIn post. Every number is read from its results file with a pattern ("facts", the
  same shape as the landing page); a pattern that stops matching stops the build.
- Words, colours, fonts (Figtree and Geist Mono, OFL, `docs/fonts/`), sizes, reel cut points and the
  schedule live in the JSON; the script holds none of them.
- The reel is two cuts of `video/demo.mp4` (the hog run and the `/dev/openplc` write) with the project
  video's own voice, no music. The script writes the ffmpeg command and its inputs; the render runs on a
  heavy-work machine, not on the build host. Subtitles are drawn as images, larger than the video's own,
  and the bottom strip with the video's own subtitles is cropped.
- The captions share the project and link to it. They do not ask for votes. The Devpost link is a
  placeholder until Submit.
- The output goes to the owner's drop folder, never to a social account. A machine does not post.

## Consequences

`tests/unit/test_cc_kit.py` checks that each placeholder has a value, that the numbers come from the
results files, that the draft does not ask for votes and that the reel stays under 30 s. Undo: delete the
script, the JSON and the test; the drafts in the drop folder are not used by anything else.
