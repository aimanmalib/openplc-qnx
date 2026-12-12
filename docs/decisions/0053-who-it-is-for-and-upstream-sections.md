# ADR 0053: "Who it is for" and "Upstream" replace "Inspiration" and "Contributions"

Status: accepted (12 Dec 2026). Revises the section list checked by `tests/unit/test_hantar.py`.

## Context

The submission text opened with "Inspiration": the UKM announcement and the cost of PLC lab hardware.
It said who the work might help, but not what a user gets from QNX that a general-purpose OS does not
give them. The upstream reports now exist (openplc-runtime #298 to #305, qnx-ports/aports #983 and
#984), so the text can name them instead of saying the patches are "prepared".

## Decision

- `docs/hantar/HANTAR.md` and `README.md` have a "Who it is for" section: OpenPLC's size (492 stars,
  115 forks, read with `gh api` on 12 Dec 2026), the stuck log reader that patch 0009 fixes, the three
  results on the target (21 of 21 after `kill -9`, 34 of 34 attacks refused, 17 of 17 watchdog
  checks), and students in QNX courses such as UKM's.
- An "Upstream" section lists the issue and pull request numbers that exist. The README heading
  "Contributions" becomes "Upstream", and its table stays.
- The elevator pitch is 137 characters, so it fits the 140 character tagline check as well as
  Devpost's 200 character field.
- To stay within 900 words, the description drops "Accomplishments" (the same results are in "Who it
  is for") and shortens "What it does", "Tested on the target", "Challenges" and the criteria lines.

## Consequences

The test for the description's sections asks for "Who it is for" instead of "Inspiration". Numbers
in both sections come from `results/` and `EVIDENCE.md`; issue and PR numbers come from the patch
`Upstream:` trailers, which `tests/unit/test_upstream_table.py` checks.
