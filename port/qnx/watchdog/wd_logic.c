// SPDX-License-Identifier: GPL-3.0-only
/* Counting logic of the openplc-wd watchdog (see wd_logic.h). */
#include "wd_logic.h"

#include <string.h>

void wd_init(wd_t *w, unsigned limit)
{
    memset(w, 0, sizeof(*w));
    w->state = WD_IDLE;
    w->limit = limit ? limit : 1;
    w->reason = "";
}

/* A new PLC registers. A trip stays in force (outputs held safe) until that PLC beats. */
void wd_register(wd_t *w, int pid)
{
    w->pid = pid;
    w->misses = 0;
    w->beat_seen = 0;
    if (w->state != WD_TRIPPED)
        w->state = WD_WAITING;
}

void wd_beat(wd_t *w)
{
    if (w->pid == 0)
        return; /* a beat from nobody registered (a late pulse): ignored */
    w->beat_seen = 1;
    w->misses = 0;
    w->state = WD_ARMED;
}

void wd_disarm(wd_t *w)
{
    w->pid = 0;
    w->misses = 0;
    w->beat_seen = 0;
    if (w->state != WD_TRIPPED)
        w->state = WD_IDLE;
}

static wd_action_t trip(wd_t *w, const char *reason)
{
    w->state = WD_TRIPPED;
    w->reason = reason;
    w->trips++;
    w->misses = 0;
    w->beat_seen = 0;
    return WD_TRIP;
}

wd_action_t wd_lost(wd_t *w)
{
    int was_armed = (w->state == WD_ARMED);
    w->pid = 0;
    if (was_armed)
        return trip(w, "exited");
    if (w->state == WD_WAITING)
        w->state = WD_IDLE;
    return WD_NONE;
}

wd_action_t wd_tick(wd_t *w)
{
    if (w->state != WD_ARMED)
        return WD_NONE;
    if (w->beat_seen)
    {
        w->beat_seen = 0;
        return WD_NONE;
    }
    if (++w->misses < w->limit)
        return WD_NONE;
    return trip(w, "no-beat");
}

const char *wd_state_name(wd_state_t s)
{
    switch (s)
    {
    case WD_IDLE: return "idle";
    case WD_WAITING: return "waiting";
    case WD_ARMED: return "armed";
    case WD_TRIPPED: return "tripped";
    }
    return "unknown";
}

int wd_may_control(unsigned client_euid, unsigned own_euid)
{
    return client_euid == own_euid || client_euid == 0;
}
