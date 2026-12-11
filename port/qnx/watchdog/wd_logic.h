// SPDX-License-Identifier: GPL-3.0-only
/*
 * Counting logic of the openplc-wd watchdog (ADR 0040). No QNX calls here, so the host unit test
 * (tests/host/wd-logic.c) runs it on Linux. The watchdog's timer calls wd_tick() at a fixed period;
 * each scan cycle of the PLC sends a beat. A tick that saw no beat since the last tick is a miss;
 * `limit` misses in a row trip the watchdog. The limit is a setting (openplc-qnx.conf), not a
 * measured figure.
 * Educational prototype, not for controlling real machinery.
 */
#ifndef WD_LOGIC_H
#define WD_LOGIC_H

typedef enum
{
    WD_IDLE,    /* no PLC registered, or the PLC stopped on purpose */
    WD_WAITING, /* a PLC registered; armed at its first beat */
    WD_ARMED,   /* beats arrive */
    WD_TRIPPED  /* outputs held safe until a registered PLC beats again */
} wd_state_t;

typedef enum
{
    WD_NONE,
    WD_TRIP /* force the safe outputs, then stop the PLC (SIGKILL) so it is started again */
} wd_action_t;

typedef struct
{
    wd_state_t state;
    int pid;            /* the registered plc_main, 0 when none */
    unsigned limit;     /* misses in a row that trip */
    unsigned misses;
    int beat_seen;      /* a beat arrived since the last tick */
    unsigned trips;     /* trips since the watchdog started */
    const char *reason; /* why the last trip happened: "no-beat" or "exited" */
} wd_t;

void wd_init(wd_t *w, unsigned limit);
void wd_register(wd_t *w, int pid);
void wd_beat(wd_t *w);
void wd_disarm(wd_t *w);
/* The registered PLC's connection closed without DISARM (it exited or was killed). */
wd_action_t wd_lost(wd_t *w);
wd_action_t wd_tick(wd_t *w);
const char *wd_state_name(wd_state_t s);
/* Who may send REGISTER or DISARM: a client whose effective user ID is the watchdog's own (the
 * service user, ADR 0035) or root. Any other user that opens the name is refused (EPERM): it could
 * otherwise take the PLC's place and leave the watchdog counting beats nobody sends, or disarm it. */
int wd_may_control(unsigned client_euid, unsigned own_euid);

#endif
