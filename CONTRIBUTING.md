# Contributing

Thank you for looking at this port. It is an educational prototype, not for controlling real machinery.

## Before you start

- Open an issue first and say what you want to change and why.
- This repository holds patches, scripts and documentation only. OpenPLC Runtime itself lives
  upstream at [Autonomy-Logic/openplc-runtime](https://github.com/Autonomy-Logic/openplc-runtime).
  A fix that is not QNX specific belongs there.
- Do not add QNX software, headers, images or long quotes from QNX documentation. The QNX licence
  does not allow it.

## Security

Do not report a vulnerability in a public issue. Follow [docs/SECURITY.md](docs/SECURITY.md).

## Patches

- One purpose per patch, with a [Conventional Commits](https://www.conventionalcommits.org/) subject.
- Guard QNX code with `#if defined(__QNX__)` so Linux builds are unchanged.
- Test on a QNX 8.0 target first, then check that `scripts/apply-patches.sh` still applies the series
  to the pinned tag in `UPSTREAM`.
- New source files start with `SPDX-License-Identifier: GPL-3.0-only`.

## Checks

```sh
bash -n scripts/*.sh
python3 -m unittest discover -s tests/unit -t .
bash scripts/apply-patches.sh
```

Logs under `results/qnx/` come from the scripts in `scripts/`. Do not edit them by hand; run the
script again.

## Licence

By contributing you agree that your work is licensed under GPL-3.0-only, like the rest of the code.
