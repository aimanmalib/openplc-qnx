// SPDX-License-Identifier: GPL-3.0-only
/* Link to the openplc-wd watchdog (see qnx_resmgr_wd.h and qnx_wd_proto.h). */
#include "qnx_resmgr_wd.h"

#if defined(__QNX__)
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include <sys/dispatch.h>
#include <sys/neutrino.h>

#include "qnx_wd_proto.h"

/* How often the link thread looks for a watchdog that is not there yet (or was restarted). */
#define QNX_WD_RETRY_MS 500

static plugin_logger_t *g_log;
static char g_name[48];
static pthread_t g_thread;
static bool g_running;
static pthread_mutex_t g_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t g_cond;
static bool g_stop;
static atomic_int g_coid = -1;   /* read by qnx_wd_beat() in the scan cycle */
static atomic_bool g_lost;       /* set by qnx_wd_beat() when a pulse fails */

static int send_msg(int coid, uint16_t type)
{
    qnx_wd_msg_t m = {.type = type, .zero = 0, .pid = (int32_t)getpid()};
    return MsgSend(coid, &m, sizeof(m), NULL, 0) == -1 ? -1 : 0;
}

/* Drop a connection: the scan cycle stops using it before it is closed. */
static void drop(int coid)
{
    atomic_store(&g_coid, -1);
    name_close(coid);
}

static void *link_thread(void *unused)
{
    (void)unused;
    int coid = -1;
    bool told = false;
    pthread_mutex_lock(&g_lock);
    while (!g_stop)
    {
        pthread_mutex_unlock(&g_lock);
        if (coid != -1 && atomic_exchange(&g_lost, false))
        {
            plugin_logger_warn(g_log, "watchdog %s lost; looking for it again", g_name);
            drop(coid);
            coid = -1;
        }
        if (coid == -1)
        {
            coid = name_open(g_name, 0);
            if (coid != -1 && send_msg(coid, QNX_WD_MSG_REGISTER) != 0)
            {
                name_close(coid);
                coid = -1;
            }
            if (coid != -1)
            {
                atomic_store(&g_lost, false);
                atomic_store(&g_coid, coid);
                plugin_logger_info(g_log, "registered with watchdog %s", g_name);
                told = false;
            }
            else if (!told)
            {
                plugin_logger_warn(g_log, "watchdog %s not found yet: %s", g_name, strerror(errno));
                told = true;
            }
        }
        struct timespec until;
        clock_gettime(CLOCK_MONOTONIC, &until);
        until.tv_nsec += QNX_WD_RETRY_MS * 1000000L;
        until.tv_sec += until.tv_nsec / 1000000000L;
        until.tv_nsec %= 1000000000L;
        pthread_mutex_lock(&g_lock);
        while (!g_stop && pthread_cond_timedwait(&g_cond, &g_lock, &until) == 0)
            ;
    }
    pthread_mutex_unlock(&g_lock);
    if (coid != -1)
    {
        atomic_store(&g_coid, -1);
        send_msg(coid, QNX_WD_MSG_DISARM);
        name_close(coid);
    }
    return NULL;
}

int qnx_wd_start(const char *name, plugin_logger_t *log)
{
    if (!name || !name[0] || g_running)
        return 0;
    g_log = log;
    snprintf(g_name, sizeof(g_name), "%s", name);
    pthread_condattr_t ca;
    pthread_condattr_init(&ca);
    pthread_condattr_setclock(&ca, CLOCK_MONOTONIC);
    pthread_cond_init(&g_cond, &ca);
    pthread_condattr_destroy(&ca);
    g_stop = false;
    int rc = pthread_create(&g_thread, NULL, link_thread, NULL);
    if (rc != 0)
    {
        plugin_logger_error(log, "watchdog link thread not started: %s", strerror(rc));
        pthread_cond_destroy(&g_cond);
        return -1;
    }
    g_running = true;
    return 0;
}

void qnx_wd_beat(void)
{
    int coid = atomic_load(&g_coid);
    if (coid != -1 && MsgSendPulse(coid, -1, QNX_WD_PULSE_BEAT, 0) == -1)
        atomic_store(&g_lost, true);
}

void qnx_wd_stop(void)
{
    if (!g_running)
        return;
    pthread_mutex_lock(&g_lock);
    g_stop = true;
    pthread_cond_broadcast(&g_cond);
    pthread_mutex_unlock(&g_lock);
    pthread_join(g_thread, NULL);
    pthread_cond_destroy(&g_cond);
    g_running = false;
}

#else
/* Other systems (the Linux lifecycle harness): no watchdog process to talk to. */
int qnx_wd_start(const char *name, plugin_logger_t *log)
{
    (void)name;
    (void)log;
    return 0;
}

void qnx_wd_beat(void) {}

void qnx_wd_stop(void) {}
#endif
