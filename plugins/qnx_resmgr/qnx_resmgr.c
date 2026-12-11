// SPDX-License-Identifier: GPL-3.0-only
/*
 * qnx_resmgr: native OpenPLC Runtime v4 plugin that will expose the PLC I/O image as files
 * under /dev/openplc on QNX 8.0 (resource manager + message passing).
 *
 * Lifecycle (resource manager itself: qnx_resmgr_dev.c, QNX only):
 *   - init() copies plugin_runtime_args_t and starts nothing.
 *   - start_loop() starts the service thread; stop_loop() stops and joins it; cleanup()
 *     calls stop_loop() again, so no thread is alive when the runtime dlclose()s the .so
 *     (upstream calls cleanup() + dlclose() + dlopen() + init() on every PLC start).
 *   - start_loop() also starts the link to the openplc-wd watchdog process (qnx_resmgr_wd.c,
 *     ADR 0040); cycle_end() sends it one pulse per scan cycle; stop_loop() disarms it first.
 *   - cycle_start()/cycle_end() copy between the runtime buffers and a shadow image. The
 *     runtime holds its buffer mutex around these hooks (core/src/drivers/README.md), so
 *     the only lock taken here is the shadow lock, a priority-inheritance mutex whose
 *     critical sections are fixed-size memory copies.
 * The service thread only touches the shadow image, never the runtime buffers. On QNX it
 * runs the resource manager dispatch loop; on other systems (the Linux lifecycle harness) it
 * only waits for stop.
 *
 * Educational prototype, not for controlling real machinery.
 */
#include <errno.h>
#include <pthread.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include "plugin_logger.h"
#include "plugin_types.h"

#include "qnx_resmgr_conf.h"
#include "qnx_resmgr_dev.h"
#include "qnx_resmgr_shadow.h"
#include "qnx_resmgr_wd.h"

#define QNX_RESMGR_VERSION "0.1.0"

static plugin_logger_t g_log;
static plugin_runtime_args_t g_args;
static bool g_have_args;

static bool g_thread_alive;
static qnx_shadow_t g_shadow;
static qnx_conf_t g_conf;

#if defined(__QNX__)
static int service_start(void)
{
    return qnx_dev_start(&g_shadow, &g_conf, &g_log, QNX_RESMGR_VERSION, g_args.get_plc_state);
}

static void service_stop(void)
{
    qnx_dev_stop();
}

static void outputs_changed(void)
{
    qnx_dev_outputs_changed();
}
#else
/* Other systems (the Linux lifecycle harness): a thread that only waits for stop. */
static pthread_t g_thread;
static pthread_mutex_t g_stop_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_stop_cond = PTHREAD_COND_INITIALIZER;
static bool g_stop;

static void *service_thread(void *unused)
{
    (void)unused;
    pthread_mutex_lock(&g_stop_lock);
    while (!g_stop)
        pthread_cond_wait(&g_stop_cond, &g_stop_lock);
    pthread_mutex_unlock(&g_stop_lock);
    return NULL;
}

static int service_start(void)
{
    pthread_mutex_lock(&g_stop_lock);
    g_stop = false;
    pthread_mutex_unlock(&g_stop_lock);
    int rc = pthread_create(&g_thread, NULL, service_thread, NULL);
    if (rc != 0)
        plugin_logger_error(&g_log, "service thread not started: %s", strerror(rc));
    return rc == 0 ? 0 : -1;
}

static void service_stop(void)
{
    pthread_mutex_lock(&g_stop_lock);
    g_stop = true;
    pthread_cond_broadcast(&g_stop_cond);
    pthread_mutex_unlock(&g_stop_lock);
    pthread_join(g_thread, NULL);
}

static void outputs_changed(void)
{
}
#endif

int init(void *args)
{
    plugin_logger_init(&g_log, "QNX_RESMGR", args);
    if (!args)
    {
        plugin_logger_error(&g_log, "init args is NULL");
        return -1;
    }
    memcpy(&g_args, args, sizeof(g_args));
    g_have_args = true;
    char err[160];
    if (qnx_conf_load(g_args.plugin_specific_config_file_path, &g_conf, err, sizeof(err)) != 0)
    {
        plugin_logger_error(&g_log, "config not used, defaults apply: %s", err);
        qnx_conf_defaults(&g_conf);
    }
    if (qnx_shadow_init(&g_shadow) != 0)
    {
        plugin_logger_error(&g_log, "shadow image lock could not be created");
        g_have_args = false;
        return -1;
    }
    plugin_logger_info(&g_log, "initialised (config %s)", g_args.plugin_specific_config_file_path);
    return 0;
}

/* The runtime's plugin_start_loop_func_t returns int: 0 = started; anything else marks the
 * plugin as not running and its cycle hooks are never called. */
int start_loop(void)
{
    if (!g_have_args)
        return -1;
    if (g_thread_alive)
        return 0;
    if (service_start() != 0)
        return -1;
    g_thread_alive = true;
    plugin_logger_info(&g_log, "service thread started");
    /* The watchdog link is best effort: the PLC runs without it (ADR 0040). */
    qnx_wd_start(g_conf.watchdog, &g_log);
    return 0;
}

void stop_loop(void)
{
    if (!g_thread_alive)
        return;
    qnx_wd_stop(); /* DISARM first: a PLC stopped on purpose is not a fault */
    service_stop();
    g_thread_alive = false;
    plugin_logger_info(&g_log, "service thread stopped");
}

void cleanup(void)
{
    stop_loop();
    if (g_have_args)
        qnx_shadow_destroy(&g_shadow);
    g_have_args = false;
}

void cycle_start(void)
{
    if (g_have_args)
        qnx_shadow_to_runtime(&g_shadow, &g_args);
}

void cycle_end(void)
{
    if (g_have_args)
    {
        if (qnx_shadow_from_runtime(&g_shadow, &g_args))
            outputs_changed(); /* at most one pending pulse to the service thread (io_notify) */
        qnx_wd_beat(); /* one pulse per scan cycle; never blocks */
    }
}
