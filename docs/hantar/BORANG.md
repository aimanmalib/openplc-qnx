# Submission form: every field, its limit and its answer

This sheet follows the QNX Global Hackathon form on Devpost, step by step. The questions, limits and choices were
copied from the saved draft on 9 Dec 2026. Long answers point to a section of [`HANTAR.md`](HANTAR.md), so there is
one source for each text. Short answers are written here. `tests/unit/test_borang.py` checks each answer against its
limit and against `HANTAR.md`.

"Owner answers" marks a field only I can fill in: my opinion, my circumstances, or the final consent.

## Step 1: Project overview

| # | Field | Limit or choices | Answer |
|---|---|---|---|
| 1.1 | Project name (required) | 60 characters | OpenPLC Runtime on QNX 8.0 |
| 1.2 | Elevator pitch (required) | 200 characters | An open-source PLC that builds and runs on QNX 8.0, with its inputs and outputs served as files by a QNX resource manager. |
| 1.3 | Thumbnail | image file | `docs/gallery/02-tank.png` |

## Step 2: Project details

| # | Field | Limit or choices | Answer |
|---|---|---|---|
| 2.1 | About the project (required) | Markdown, no limit shown | `HANTAR.md`, the text between the two comment markers in "About the project" |
| 2.2 | Built with (required) | 25 tags | qnx, qnx-sdp-8.0, qemu, c, c++, python, openplc, modbus |
| 2.3 | "Try it out" links | URLs | https://github.com/aimanmalib/openplc-qnx · https://aimanmalib.github.io/openplc-qnx/codelab/en/ · https://aimanmalib.github.io/openplc-qnx/codelab/ms/ |
| 2.4 | Image gallery | JPG, PNG or GIF, 5 MB, 3:2, 15 images | The 8 PNG files in `docs/gallery/`, captions below |
| 2.5 | Demo video URL (required) | YouTube only, public | The video link in `HANTAR.md` "Links". The form refuses an unlisted video, so this field is filled when the video is public. |

Gallery captions. Captions over 119 characters did not fit on the draft. Five are the captions from `deck/gallery.json`;
04, 07 and 08 are shortened here.

| Image | Caption |
|---|---|
| 01-editor.png | The tank program in OpenPLC Editor. Its build is the upload that the QNX target compiles with its own clang. |
| 02-tank.png | The demo page from the QNX guest: a simulated tank, and the PLC program switching the pump between 300 and 800. |
| 03-dev-openplc.png | The qnx_resmgr plugin is a resource manager inside the runtime. A shell can read the PLC's outputs and set its inputs. |
| 04-kill-rest.png | After kill -9 of the REST server, the supervisor starts it again and the same PLC core keeps running. |
| 05-status.png | Generated from OpenPLC's own tests on the port. Three plugins are off by choice: they are outside this port's scope. |
| 06-architecture.png | Everything on the right runs on the QNX target, built there from the pinned upstream tag and nine patches. |
| 07-upstream-e2e.png | OpenPLC's own end-to-end steps on the QNX target: upload, compile, run, Modbus, stop. 21 of 21 steps passed. |
| 08-codelab.png | Twelve steps, in English and in Bahasa Melayu. Step 7 follows one write through the resource manager's handlers. |

## Step 3: Additional info

| # | Field | Limit or choices | Answer |
|---|---|---|---|
| 3.0 | Submitter type (required) | Individual / Team / Organization | Individual |
| 3.1 | Country of residence (required) | list | Malaysia |
| 3.2 | Organization name, if submitting for one | text | (empty) |
| 3.3 | New, or did it exist before November 2, 2026? (required) | New / Existing | New. The first commit is dated 29 Nov 2026. |
| 3.4 | If it existed before, explain; if new, N/A (required) | text | N/A |
| 3.5 | Category (required) | Robotics & Medical / Automotive & Mobility / Low-level Software / Developer Tooling & Host Tools / Open-Source Contribution & Ports | Open-Source Contribution & Ports |
| 3.6 | Public code repository URL, license visible in About (required) | URL | https://github.com/aimanmalib/openplc-qnx |
| 3.7 | Build and run instructions: QNX version, target, toolchain (required) | text | Text A below |
| 3.8 | How the project meets the main technology requirement, with files (required) | text | Text B below |
| 3.9 | Upstream project URL (ports only) | URL | https://github.com/Autonomy-Logic/openplc-runtime |
| 3.10 | Pull request URL, if opened | URL | (empty: no pull request is open, see `HANTAR.md` "Prepared for upstream") |
| 3.11 | Codelab link (Best Codelab only) | URL | https://aimanmalib.github.io/openplc-qnx/codelab/en/ |
| 3.12 | How likely are you to use QNX again? (required) | Very likely to Very unlikely | Owner answers |
| 3.13 | How much did this hackathon help you learn? (required) | Not at all to Significantly | Owner answers |
| 3.14 | Tools question (required) | text | Owner answers, in one sentence on the form |
| 3.15 | Age of majority where I live (required) | checkbox | Owner answers |
| 3.16 | From an eligible jurisdiction (required) | checkbox | Owner answers |
| 3.17 | Not an employee or agent of the Promotion Entities (required) | checkbox | Owner answers |

### Text A (3.7)

```text
QNX SDP 8.0. Target: the QNX Quick Start Target Image (QSTI) for QEMU, x86_64, from the QNX Software Center
(package com.qnx.qnx800.quickstart.qemu). Toolchain: QNX clang on the target itself, no cross-compile; Python 3.14
and apk-tools from the image's package repository. Steps: start the QSTI in QEMU with network access, log in over
SSH, sudo -i, apk add git, clone https://github.com/aimanmalib/openplc-qnx, run sh port/qnx/install-qnx.sh, then
openplc-ctl start. The README section "Reproduce: install and run" and the codelab list every command.
```

### Text B (3.8)

```text
It runs on QNX SDP 8.0, on the QSTI for QEMU, and is built on the guest with QNX clang. QNX-specific parts:
plugins/qnx_resmgr/qnx_resmgr_dev.c (a resource manager that serves the PLC's inputs and outputs as /dev/openplc),
patches/0008-*.patch (ThreadCtl), port/qnx/openplc-ctl.sh (slm starts and restarts each service) and
scripts/qnx-nonroot.sh (on -u). Every log in results/qnx/ starts with the target's uname -a.
```

## Step 4: Finalization

| # | Field | Limit or choices | Answer |
|---|---|---|---|
| 4.1 | I have read and agree to the Official Rules and the Devpost Terms of Service (required) | checkbox | Owner answers, at Submit |

The draft had no "Financial or Preferential Support" field in any of the four steps. If the form shows one at Submit,
it is an owner answer.
