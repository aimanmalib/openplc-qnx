// SPDX-License-Identifier: GPL-3.0-only
/*
 * openplc-wd: heartbeat watchdog for OpenPLC Runtime on QNX 8.0 (ADR 0040). A separate process,
 * so a PLC core that hangs or is stopped (kill -STOP) cannot hold it up the way it holds up its
 * own in-process watchdog thread.
 *
 *   openplc-wd -n <name> -t <tick_ms> -m <misses> -s <state_file> [-p <priority>] [-k]
 *
 * It registers <name> with name_attach(); the qnx_resmgr plugin inside plc_main sends REGISTER,
 * then one pulse per scan cycle (plugins/qnx_resmgr/qnx_wd_proto.h). A timer pulse every tick_ms
 * runs wd_tick() (wd_logic.c). On a trip it first writes <state_file> with "state": "tripped"
 * (the plant, or a board bridge, reads it and holds the outputs safe: tank.toml [watchdog]), then
 * with -k sends SIGKILL to the registered plc_main, so the REST server's runtime manager starts it
 * again. slm (openplc-ctl watchdog) keeps this process itself running.
 *
 * It prints state changes only, never times: no performance figures about QNX are published.
 * Educational prototype, not for controlling real machinery.
 */
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include <sys/dispatch.h>
#include <sys/iomsg.h>
#include <sys/neutrino.h>

#include "qnx_wd_proto.h"
#include "wd_logic.h"

static volatile sig_atomic_t g_quit;

static void on_term(int sig)
{
    (void)sig;
    g_quit = 1;
}

/* The state file, written whole to a temporary file and renamed, so a reader never sees half. */
static void write_state(const char *path, const wd_t *w, const char *state)
{
    char tmp[512], text[256];
    int n = snprintf(text, sizeof(text),
                     "{\"state\": \"%s\", \"safe\": %s, \"pid\": %d, \"trips\": %u, \"reason\": \"%s\"}\n",
                     state, w->state == WD_TRIPPED ? "true" : "false", w->pid, w->trips, w->reason);
    if (snprintf(tmp, sizeof(tmp), "%s.tmp", path) >= (int)sizeof(tmp))
        return;
    int fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    if (fd < 0)
    {
        fprintf(stderr, "openplc-wd: %s: %s\n", tmp, strerror(errno));
        return;
    }
    int ok = write(fd, text, (size_t)n) == n;
    close(fd);
    if (!ok || rename(tmp, path) != 0)
        fprintf(stderr, "openplc-wd: could not write %s\n", path);
}

static void usage(void)
{
    fprintf(stderr, "usage: openplc-wd -n name -t tick_ms -m misses -s state_file [-p priority] [-k]\n");
    exit(2);
}

static long number(const char *s, long lo, long hi)
{
    char *end;
    errno = 0;
    long v = strtol(s, &end, 10);
    if (errno || *end || end == s || v < lo || v > hi)
        usage();
    return v;
}

/* client_allowed: the sender's effective user ID, from the kernel, may control the watchdog
 * (wd_may_control: the watchdog's own user or root). Unknown = refused. */
static int client_allowed(int scoid)
{
    struct _client_info ci;
    if (ConnectClientInfo(scoid, &ci, 0) == -1)
        return 0;
    return wd_may_control((unsigned)ci.cred.euid, (unsigned)geteuid());
}

int main(int argc, char **argv)
{
    const char *name = NULL, *state_file = NULL;
    long tick_ms = 0, misses = 0, prio = 0;
    int do_kill = 0, opt;
    while ((opt = getopt(argc, argv, "n:t:m:s:p:k")) != -1)
    {
        switch (opt)
        {
        case 'n': name = optarg; break;
        case 't': tick_ms = number(optarg, 1, 60000); break;
        case 'm': misses = number(optarg, 1, 10000); break;
        case 's': state_file = optarg; break;
        case 'p': prio = number(optarg, 1, 255); break;
        case 'k': do_kill = 1; break;
        default: usage();
        }
    }
    if (!name || !state_file || !tick_ms || !misses || optind != argc)
        usage();

    struct sigaction sa;
    memset(&sa, 0, sizeof(sa));
    sa.sa_handler = on_term;
    sigaction(SIGTERM, &sa, NULL);
    sigaction(SIGINT, &sa, NULL);

    if (prio)
    {
        struct sched_param sp = {.sched_priority = (int)prio};
        int rc = pthread_setschedparam(pthread_self(), SCHED_FIFO, &sp);
        if (rc != 0)
            fprintf(stderr, "openplc-wd: priority %ld not set: %s\n", prio, strerror(rc));
    }

    name_attach_t *att = name_attach(NULL, name, 0);
    if (!att)
    {
        fprintf(stderr, "openplc-wd: name_attach %s: %s\n", name, strerror(errno));
        return 1;
    }
    int self = ConnectAttach(0, 0, att->chid, _NTO_SIDE_CHANNEL, 0);
    if (self == -1)
    {
        fprintf(stderr, "openplc-wd: ConnectAttach: %s\n", strerror(errno));
        return 1;
    }
    struct sigevent ev;
    SIGEV_PULSE_INIT(&ev, self, prio ? (int)prio : SIGEV_PULSE_PRIO_INHERIT, QNX_WD_PULSE_TICK, 0);
    timer_t tid;
    struct itimerspec its;
    memset(&its, 0, sizeof(its));
    its.it_value.tv_sec = its.it_interval.tv_sec = tick_ms / 1000;
    its.it_value.tv_nsec = its.it_interval.tv_nsec = (tick_ms % 1000) * 1000000L;
    if (timer_create(CLOCK_MONOTONIC, &ev, &tid) != 0 || timer_settime(tid, 0, &its, NULL) != 0)
    {
        fprintf(stderr, "openplc-wd: timer: %s\n", strerror(errno));
        return 1;
    }

    wd_t w;
    wd_init(&w, (unsigned)misses);
    int client = 0; /* scoid of the registered plugin connection */
    wd_state_t shown = WD_IDLE;
    int shown_pid = 0;
    write_state(state_file, &w, wd_state_name(w.state));
    fprintf(stderr, "openplc-wd: listening as %s, kill on trip: %s\n", name, do_kill ? "yes" : "no");

    while (!g_quit)
    {
        union
        {
            uint16_t type;
            struct _pulse pulse;
            qnx_wd_msg_t wd;
            char room[256];
        } msg;
        struct _msg_info info;
        rcvid_t rcvid = MsgReceive(att->chid, &msg, sizeof(msg), &info);
        if (rcvid == -1)
            continue; /* EINTR on SIGTERM: the loop test ends it */
        wd_action_t act = WD_NONE;
        if (rcvid == 0)
        {
            switch (msg.pulse.code)
            {
            case _PULSE_CODE_DISCONNECT:
                if (client && msg.pulse.scoid == client)
                {
                    act = wd_lost(&w);
                    client = 0;
                }
                ConnectDetach(msg.pulse.scoid);
                break;
            case QNX_WD_PULSE_BEAT:
                if (client && msg.pulse.scoid == client)
                    wd_beat(&w);
                break;
            case QNX_WD_PULSE_TICK:
                act = wd_tick(&w);
                break;
            default:
                break;
            }
        }
        else if (msg.type == _IO_CONNECT)
        {
            MsgReply(rcvid, EOK, NULL, 0); /* name_open() */
        }
        else if ((msg.type == QNX_WD_MSG_REGISTER || msg.type == QNX_WD_MSG_DISARM) &&
                 !client_allowed(info.scoid))
        {
            fprintf(stderr, "openplc-wd: control message from another user refused\n");
            MsgError(rcvid, EPERM);
        }
        else if (msg.type == QNX_WD_MSG_REGISTER)
        {
            /* The pid comes from the kernel (info.pid), not from the message. */
            client = info.scoid;
            wd_register(&w, info.pid);
            MsgReply(rcvid, EOK, NULL, 0);
        }
        else if (msg.type == QNX_WD_MSG_DISARM)
        {
            if (info.scoid == client)
            {
                wd_disarm(&w);
                client = 0;
            }
            MsgReply(rcvid, EOK, NULL, 0);
        }
        else
        {
            MsgError(rcvid, ENOSYS);
        }

        if (act == WD_TRIP)
        {
            int pid = w.pid;
            write_state(state_file, &w, wd_state_name(w.state)); /* safe outputs first */
            fprintf(stderr, "openplc-wd: TRIP (%s), outputs held safe\n", w.reason);
            if (do_kill && pid > 0)
            {
                if (kill(pid, SIGKILL) == 0)
                    fprintf(stderr, "openplc-wd: plc_main %d stopped with SIGKILL\n", pid);
                else
                    fprintf(stderr, "openplc-wd: kill %d: %s\n", pid, strerror(errno));
            }
            shown = w.state;
            shown_pid = w.pid;
        }
        else if (w.state != shown || w.pid != shown_pid)
        {
            write_state(state_file, &w, wd_state_name(w.state));
            fprintf(stderr, "openplc-wd: %s\n", wd_state_name(w.state));
            shown = w.state;
            shown_pid = w.pid;
        }
    }
    w.state = WD_IDLE;
    w.pid = 0;
    write_state(state_file, &w, "off");
    name_detach(att, 0);
    return 0;
}
