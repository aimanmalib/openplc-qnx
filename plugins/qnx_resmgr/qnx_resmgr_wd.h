// SPDX-License-Identifier: GPL-3.0-only
/*
 * Link from the qnx_resmgr plugin to the openplc-wd watchdog process (ADR 0040, QNX only; no-ops
 * elsewhere). qnx_wd_start() starts a thread that finds the watchdog by name and registers this
 * process; qnx_wd_beat() sends one pulse from the scan cycle and never blocks; qnx_wd_stop() tells
 * the watchdog the PLC stops on purpose (DISARM) and joins the thread. An empty name = no link.
 * Educational prototype, not for controlling real machinery.
 */
#ifndef QNX_RESMGR_WD_H
#define QNX_RESMGR_WD_H

#include "plugin_logger.h"

int qnx_wd_start(const char *name, plugin_logger_t *log);
void qnx_wd_beat(void);
void qnx_wd_stop(void);

#endif
