// SPDX-License-Identifier: GPL-3.0-only
/*
 * qnx_resmgr: native OpenPLC Runtime v4 plugin that will expose the PLC I/O image as files
 * under /dev/openplc on QNX 8.0 (resource manager + message passing).
 *
 * Status: lifecycle skeleton. This file already has the final shape of the plugin:
 *   - init() copies plugin_runtime_args_t and starts nothing.
 *   - start_loop() starts the service thread; stop_loop() stops and joins it; cleanup()
 *     calls stop_loop() again, so no thread is alive when the runtime dlclose()s the .so
 *     (upstream calls cleanup() + dlclose() + dlopen() + init() on every PLC start).
 *   - cycle_start()/cycle_end() copy between the runtime buffers and a shadow image. The
 *     runtime holds its buffer mutex around these hooks (core/src/drivers/README.md), so
 *     the only lock taken here is the shadow lock, a priority-inheritance mutex whose
 *     critical sections are fixed-size memory copies.
 * The service thread only touches the shadow image, never the runtime buffers. On QNX it
 * will run the resource manager dispatch loop; until then it waits for stop.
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

#include "qnx_resmgr_shadow.h"

static plugin_logger_t g_log;
static plugin_runtime_args_t g_args;
static bool g_have_args;

static pthread_t g_thread;
static bool g_thread_alive;

static pthread_mutex_t g_stop_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_stop_cond = PTHREAD_COND_INITIALIZER;
static bool g_stop;

static qnx_shadow_t g_shadow;

static void *service_thread(void *unused)
{
    (void)unused;
    pthread_mutex_lock(&g_stop_lock);
    while (!g_stop)
        pthread_cond_wait(&g_stop_cond, &g_stop_lock);
    pthread_mutex_unlock(&g_stop_lock);
    return NULL;
}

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
    if (qnx_shadow_init(&g_shadow) != 0)
    {
        plugin_logger_error(&g_log, "shadow image lock could not be created");
        g_have_args = false;
        return -1;
    }
    plugin_logger_info(&g_log, "initialised (config %s)", g_args.plugin_specific_config_file_path);
    return 0;
}

void start_loop(void)
{
    if (!g_have_args || g_thread_alive)
        return;
    pthread_mutex_lock(&g_stop_lock);
    g_stop = false;
    pthread_mutex_unlock(&g_stop_lock);
    int rc = pthread_create(&g_thread, NULL, service_thread, NULL);
    if (rc != 0)
    {
        plugin_logger_error(&g_log, "service thread not started: %s", strerror(rc));
        return;
    }
    g_thread_alive = true;
    plugin_logger_info(&g_log, "service thread started");
}

void stop_loop(void)
{
    if (!g_thread_alive)
        return;
    pthread_mutex_lock(&g_stop_lock);
    g_stop = true;
    pthread_cond_broadcast(&g_stop_cond);
    pthread_mutex_unlock(&g_stop_lock);
    pthread_join(g_thread, NULL);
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
        qnx_shadow_from_runtime(&g_shadow, &g_args);
}
