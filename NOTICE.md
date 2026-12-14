# Notice

## Licence

The code in this repository (patches, scripts, plugins, demo, tests) is licensed under the
GNU General Public License v3.0 only (`GPL-3.0-only`). The full text is in [LICENSE](LICENSE).
The patches are derivative works of OpenPLC Runtime, which is also GPL-3.0.

The codelab text under `codelab/` and the HTML built from it under `docs/codelab/` are also offered
under the Creative Commons Attribution 4.0 International licence (CC BY 4.0). Code blocks inside the
codelab stay under GPL-3.0-only.

## Font

`docs/codelab/fonts/barlow-semi-condensed-700-latin.woff2` is Barlow Semi Condensed Bold, Copyright 2017
The Barlow Project Authors (https://github.com/jpt/barlow), licensed under the SIL Open Font License 1.1.
The licence text is in `docs/codelab/fonts/OFL.txt`.

`docs/fonts/figtree-latin-wght.woff2` is Figtree, Copyright 2022 The Figtree Project Authors
(https://github.com/erikdkennedy/figtree), and `docs/fonts/geist-mono-latin-500.woff2` is Geist Mono,
Copyright 2024 The Geist Project Authors (https://github.com/vercel/geist-font). Both are licensed under the
SIL Open Font License 1.1; the licence texts are `docs/fonts/OFL-figtree.txt` and `docs/fonts/OFL-geist-mono.txt`.

## three.js

`demo/tank/vendor/three-hmi.min.js` is a minified build of the parts of three.js 0.187.0 that the tank
page's 3D view uses, Copyright 2010-2026 three.js authors (https://threejs.org), licensed under the MIT
License. The licence text is in `demo/tank/vendor/LICENSE`. `scripts/vendor-three.sh` rebuilds
the file from the npm package and checks the package's integrity value; `demo/tank/vendor/THREE.txt`
records the version, that value and the file's sha256.

## Upstream

- OpenPLC Runtime v4, https://github.com/Autonomy-Logic/openplc-runtime (GPL-3.0). This repository
  does not contain its source code or history. `scripts/fetch-upstream.sh` downloads it at the tag
  pinned in the `UPSTREAM` file.
- OpenPLC Editor, https://github.com/Autonomy-Logic/openplc-editor (GPL-3.0). Used as a tool to build
  the demo program. `demo/tank/payload/program.zip` is the Editor's build output, unchanged: it
  contains code generated from the tank program and the STruC++ runtime headers, which carry their own
  licence line (`GPL-3.0-only WITH STruCpp-runtime-exception`, Copyright Autonomy).

## Package recipes (`aports/`)

- `aports/extra/python3-pyserial` is adapted from the Alpine Linux aport `community/py3-pyserial`,
  https://gitlab.alpinelinux.org/alpine/aports; the Alpine contributor and maintainer lines are kept
  in the `APKBUILD`. (My `python3-dotenv` recipe, adapted from Alpine `main/py3-dotenv`, was removed
  once the package landed in `qnx-ports/aports`.)
  `0001-Replace-deprecated-unittest.findTestCases-function.patch` is the Alpine copy of pyserial
  upstream commit `0a611ea` (BSD-3-Clause, author named in the patch).
- The packaged projects keep their own licences: pyserial and pymodbus are
  BSD-3-Clause. The recipes download their sources from the upstream URLs; no source is stored here.
- `tests/fixtures/psutil/_psqnx.py.r1` is `psutil/_psqnx.py` from qnx-ports/psutil tag
  `qnx-release-7.2.2-r1`, and `r1-to-alpha3.diff` the upstream change to tag `qnx-7.2.2_alpha3`, kept
  as test data for `port/qnx/psutil-patch.sh`. psutil is BSD-3-Clause; its licence is
  `tests/fixtures/psutil/LICENSE`. `port/qnx/psutil-qnx*.patch` change that file under the same licence.

## QNX

QNX software is not part of this repository. No QNX binaries, headers, libraries, images or
documentation are stored here. Building and running the port needs the QNX Software Development
Platform 8.0 and the QNX Quick Start Target Image, obtained by each user from QNX under their own
licence.

## Trademarks

QNX is a trademark of BlackBerry Limited. OpenPLC and Autonomy are names of their respective owners.
This project is independent. It is not affiliated with, sponsored by or endorsed by BlackBerry,
QNX or Autonomy Logic.

## Status

Educational prototype, not for controlling real machinery.
