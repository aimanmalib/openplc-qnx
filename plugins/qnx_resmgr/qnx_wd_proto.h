// SPDX-License-Identifier: GPL-3.0-only
/*
 * Messages between the qnx_resmgr plugin (inside plc_main) and the openplc-wd watchdog process
 * (port/qnx/watchdog, ADR 0040). The plugin finds the watchdog with name_open(<name>), sends one
 * REGISTER message with its pid, then one pulse per scan cycle (cycle_end). DISARM tells the
 * watchdog that the PLC stops on purpose (stop_loop), so a stopped program is not a fault.
 * Educational prototype, not for controlling real machinery.
 */
#ifndef QNX_WD_PROTO_H
#define QNX_WD_PROTO_H

#include <stdint.h>

/* Message types: above the resource manager range (_IO_MAX is 0x1FF). */
#define QNX_WD_MSG_REGISTER 0x5701
#define QNX_WD_MSG_DISARM 0x5702

/* Pulse codes: _PULSE_CODE_MINAVAIL (0) and up belong to applications. */
#define QNX_WD_PULSE_BEAT 1
#define QNX_WD_PULSE_TICK 2

typedef struct
{
    uint16_t type; /* QNX_WD_MSG_* */
    uint16_t zero;
    int32_t pid;   /* the plc_main that will beat */
} qnx_wd_msg_t;

#endif
