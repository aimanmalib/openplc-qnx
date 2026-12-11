# ADR 0038: The advisor's trend agrees with the pump, and the page shows the look's age

- Status: accepted
- Date: 2026-12-11
- Extends: ADR 0031 (the advisor) and ADR 0037 (the advisor on the tank page)

## Context

The first advisor takes showed it contradicting itself: "the pump is off and the tank is draining.
Level 779, rising". The trend compared two looks `interval_s` (5 s) apart, while one pump cycle of the
simulated tank is only about 20 s (inflow 110, outflow 40). Two looks often straddled a pump switch: the
level had risen while the pump ran, and the second look already saw the pump off. The page also showed a
look up to `stale_s` old with no sign of its age, so a sentence could disagree with the live level next to it.

## Decision

- `trend()` takes the pump state of both looks. When the pump switched between them, or the level moved
  against the pump (rising with the pump off, falling with it on), the key is `trend_switched`
  ("the pump just switched" / "pam baru bertukar", in `demo/advisor/teks.json`), never a direction.
- `look()` returns the whole snapshot, so the next look knows the previous pump state.
- `advisor.toml` `interval_s` goes from 5 to 2 (config, not code): fewer looks straddle a switch and the
  panel lags the live values less. `stale_s` stays 12 so a slow model-mode look still reads as running.
- `web.advisor_state()` returns `age_s` (whole seconds since the look; clock skew reads as 0) and the panel
  adds "Look taken N s ago." from `demo/tank/teks.json` (`advisor_age`, EN and MS).

## Consequences

- A regression test feeds look 493 with the pump on, then 779 with it off, and checks that neither
  language says "rising".
- The advisor-term and tank-page-advisor takes are recorded again with `scripts/qnx-video-takes.sh`.
- Way back: set `interval_s` back in `advisor.toml`; the trend rule is one function.
