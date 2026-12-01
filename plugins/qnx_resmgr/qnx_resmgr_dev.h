// SPDX-License-Identifier: GPL-3.0-only
/*
 * /dev/openplc resource manager of the qnx_resmgr plugin (QNX only). qnx_dev_start() attaches
 * the path and starts the service thread; qnx_dev_stop() stops and joins it and detaches the
 * path, so nothing of it is left when the runtime dlclose()s the plugin.
 * Educational prototype, not for controlling real machinery.
 */
#ifndef QNX_RESMGR_DEV_H
#define QNX_RESMGR_DEV_H

#include "plugin_logger.h"
#include "qnx_resmgr_conf.h"
#include "qnx_resmgr_shadow.h"

/* plc_state: the runtime's get_plc_state callback (0 STOPPED, 1 RUNNING, 2 ERROR), or NULL. It is
 * only called from the service thread, as plugin_types.h asks. */
int qnx_dev_start(qnx_shadow_t *shadow, const qnx_conf_t *conf, plugin_logger_t *log, const char *version,
                  int (*plc_state)(void));
void qnx_dev_stop(void);

#endif
