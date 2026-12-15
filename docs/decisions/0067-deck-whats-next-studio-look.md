# ADR 0067: the deck ends with "What's next", in the studio look

Date: 2026-12-15. Status: accepted.

## Context

The deck ended with "Limitations" and said nothing about what follows. The deck tool now asks for a last
slide with at least three next steps. The classic look has no layout for that slide: it printed as small
unstyled text.

## Decision

- The last slide is "What's next": finish the open reviews, delete patches that upstream takes, test a second
  target. Each step restates README "Upstream" or "Limitations". It promises no new feature and no date.
- The limitations move onto the same slide, next to what works today. The deck stays at 11 slides.
- The deck uses the studio look with the project's own colours and display face. Every slide uses the light
  surface, because the blue accent is hard to read on the dark one.
- Text on slides 1, 3, 5, 7, 9 and 10 is shorter where the larger type overlapped. Counts are unchanged.

## Checks

`tests/unit/test_gallery.py` checks that the last slide is "What's next", has three or more steps, and names
only pull requests that the README lists. Every slide was checked as an image.
