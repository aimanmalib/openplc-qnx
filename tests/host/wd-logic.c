// SPDX-License-Identifier: GPL-3.0-only
/* Host test of the openplc-wd counting logic (port/qnx/watchdog/wd_logic.c, ADR 0040).
 * Built and run by tests/unit/test_watchdog.py. Prints one PASS/FAIL line per case. */
#include <stdio.h>
#include <string.h>

#include "wd_logic.h"

static int failures;
#define CHECK(cond, what)                                                                          \
    do                                                                                             \
    {                                                                                              \
        int ok_ = (cond);                                                                          \
        printf("%s %s\n", ok_ ? "PASS" : "FAIL", what);                                            \
        failures += !ok_;                                                                          \
    } while (0)

int main(void)
{
    wd_t w;
    int trips = 0;

    wd_init(&w, 3);
    for (int i = 0; i < 10; i++)
        trips += wd_tick(&w) == WD_TRIP;
    CHECK(trips == 0 && w.state == WD_IDLE, "idle: ticks without a PLC never trip");

    wd_register(&w, 42);
    for (int i = 0; i < 10; i++)
        trips += wd_tick(&w) == WD_TRIP;
    CHECK(trips == 0 && w.state == WD_WAITING, "registered PLC that has not beaten yet is not armed");

    wd_beat(&w);
    CHECK(w.state == WD_ARMED, "first beat arms");
    for (int i = 0; i < 20; i++)
    {
        wd_beat(&w);
        trips += wd_tick(&w) == WD_TRIP;
    }
    CHECK(trips == 0, "a beat between every two ticks never trips");

    CHECK(wd_tick(&w) == WD_NONE && wd_tick(&w) == WD_NONE, "misses below the limit do not trip");
    wd_beat(&w);
    CHECK(wd_tick(&w) == WD_NONE && wd_tick(&w) == WD_NONE && wd_tick(&w) == WD_NONE,
          "a beat resets the count of misses");
    CHECK(wd_tick(&w) == WD_TRIP && w.state == WD_TRIPPED && w.pid == 42 && w.trips == 1 &&
              strcmp(w.reason, "no-beat") == 0,
          "the limit of misses in a row trips, naming the PLC to stop");
    CHECK(wd_tick(&w) == WD_NONE && w.trips == 1, "a trip is reported once");

    CHECK(wd_lost(&w) == WD_NONE && w.state == WD_TRIPPED && w.pid == 0,
          "the killed PLC's connection closing keeps the outputs safe");
    wd_register(&w, 43);
    CHECK(w.state == WD_TRIPPED && w.pid == 43, "a new PLC registering does not clear the trip");
    wd_beat(&w);
    CHECK(w.state == WD_ARMED && w.trips == 1, "the new PLC's first beat clears the trip");

    wd_disarm(&w);
    for (int i = 0; i < 10; i++)
        trips += wd_tick(&w) == WD_TRIP;
    CHECK(trips == 0 && w.state == WD_IDLE && w.pid == 0, "a PLC stopped on purpose (DISARM) is not a fault");
    wd_beat(&w);
    CHECK(w.state == WD_IDLE, "a late beat after DISARM is ignored");

    wd_register(&w, 44);
    wd_beat(&w);
    CHECK(wd_lost(&w) == WD_TRIP && w.state == WD_TRIPPED && strcmp(w.reason, "exited") == 0 && w.trips == 2,
          "an armed PLC that exits without DISARM trips");

    wd_init(&w, 0);
    wd_register(&w, 1);
    wd_beat(&w);
    wd_tick(&w);
    CHECK(wd_tick(&w) == WD_TRIP, "a limit of 0 is taken as 1");

    CHECK(strcmp(wd_state_name(WD_TRIPPED), "tripped") == 0 && strcmp(wd_state_name(WD_ARMED), "armed") == 0,
          "state names for the state file");

    CHECK(wd_may_control(1100, 1100) && wd_may_control(0, 1100),
          "the watchdog's own user and root may register or disarm");
    CHECK(!wd_may_control(1102, 1100) && !wd_may_control(1101, 1100),
          "any other user may not register or disarm");

    printf("%s: %d failure(s)\n", failures ? "FAILED" : "OK", failures);
    return failures ? 1 : 0;
}
