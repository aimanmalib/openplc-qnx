## What this changes

## Why

## How I tested it

- [ ] On a QNX 8.0 target (paste `uname -a` and the command output)
- [ ] `python3 -m unittest discover -s tests/unit -t .`
- [ ] `bash scripts/apply-patches.sh` applies cleanly to the pinned tag
- [ ] QNX code guarded with `#if defined(__QNX__)`; no QNX files added
