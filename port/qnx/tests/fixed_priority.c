// SPDX-License-Identifier: GPL-3.0-only
/* What _NTO_CHF_FIXED_PRIORITY changes on the receiving thread, checked on the QNX target.
 *
 *   cc -Wall -Wextra -Werror -o fixed_priority fixed_priority.c -lpthread
 *   ./fixed_priority [server-priority [high-client [low-client]]]     defaults 10 30 5
 *
 * The /dev/openplc service channel is created with _NTO_CHF_FIXED_PRIORITY (ADR 0014,
 * plugins/qnx_resmgr/qnx_resmgr_dev.c). This program makes two channels in one process, one with
 * that flag and one without, and serves each from a SCHED_RR thread at the server priority. A
 * client thread at a higher and then a lower priority sends one message to each channel; the
 * server reads its own current priority (SchedGet, sched_curpriority) as it receives the message
 * and replies with it. Without the flag the server takes the client's priority (the control:
 * it shows the test can see inheritance); with the flag it stays at its own.
 * Prints one PASS/FAIL line per check and "result: N of M checks passed". Priorities only, no
 * times. Educational prototype, not for controlling real machinery. */
#if !defined(__QNX__)
#error "fixed_priority.c needs QNX: build it on the target"
#endif
#include <errno.h>
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/neutrino.h>

#define QUIT (-1)

static int passed, checked;

static void check(int ok, const char *fmt, int a, int b)
{
    char what[160];
    snprintf(what, sizeof what, fmt, a, b);
    printf("%s %s\n", ok ? "PASS" : "FAIL", what);
    checked++;
    if (ok) passed++;
}

static int current_priority(void)
{
    struct sched_param p;
    memset(&p, 0, sizeof p);
    if (SchedGet(0, 0, &p) == -1)
        return -1;
    return p.sched_curpriority;
}

/* Server: receive, reply with the priority this thread runs at while it holds the message. */
static void *serve(void *arg)
{
    int chid = *(int *)arg;
    for (;;) {
        int msg = 0;
        int rcvid = MsgReceive(chid, &msg, sizeof msg, NULL);
        if (rcvid <= 0)
            continue; /* a pulse or an error: nothing to reply to */
        int cur = current_priority();
        MsgReply(rcvid, 0, &cur, sizeof cur);
        if (msg == QUIT)
            return NULL;
    }
}

struct send_job {
    int coid, msg, reply, rc;
};

static void *send_one(void *arg)
{
    struct send_job *j = arg;
    j->rc = MsgSend(j->coid, &j->msg, sizeof j->msg, &j->reply, sizeof j->reply);
    return NULL;
}

static int start_thread(pthread_t *t, int prio, void *(*fn)(void *), void *arg)
{
    pthread_attr_t a;
    struct sched_param p;
    memset(&p, 0, sizeof p);
    p.sched_priority = prio;
    pthread_attr_init(&a);
    pthread_attr_setinheritsched(&a, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&a, SCHED_RR);
    pthread_attr_setschedparam(&a, &p);
    int rc = pthread_create(t, &a, fn, arg);
    pthread_attr_destroy(&a);
    return rc;
}

/* One message from a client thread at prio; returns the server's priority as it received it. */
static int ask(int coid, int prio, int msg)
{
    pthread_t t;
    struct send_job j = { coid, msg, -1, -1 };
    if (start_thread(&t, prio, send_one, &j) != 0)
        return -1;
    pthread_join(t, NULL);
    return j.rc == -1 ? -1 : j.reply;
}

int main(int argc, char **argv)
{
    int server = argc > 1 ? atoi(argv[1]) : 10;
    int high = argc > 2 ? atoi(argv[2]) : 30;
    int low = argc > 3 ? atoi(argv[3]) : 5;
    int flags[2] = { 0, _NTO_CHF_FIXED_PRIORITY };
    const char *name[2] = { "plain channel", "_NTO_CHF_FIXED_PRIORITY channel" };

    if (!(low < server && server < high)) {
        fprintf(stderr, "need low < server < high, got %d %d %d\n", low, server, high);
        return 2;
    }
    printf("INFO server thread SCHED_RR at %d, clients at %d and %d\n", server, high, low);
    for (int i = 0; i < 2; i++) {
        int chid = ChannelCreate(flags[i]);
        if (chid == -1) {
            printf("FAIL %s: ChannelCreate: %s\n", name[i], strerror(errno));
            checked++;
            continue;
        }
        int coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
        pthread_t srv;
        if (coid == -1 || start_thread(&srv, server, serve, &chid) != 0) {
            printf("FAIL %s: could not connect or start the server thread\n", name[i]);
            checked++;
            continue;
        }
        int up = ask(coid, high, 0);
        int down = ask(coid, low, 0);
        ask(coid, server, QUIT);
        pthread_join(srv, NULL);
        ConnectDetach(coid);
        ChannelDestroy(chid);
        char fmt[160];
        if (flags[i]) {
            snprintf(fmt, sizeof fmt, "%s: a priority-%%d client leaves the server at %%d", name[i]);
            check(up == server, fmt, high, up);
            check(down == server, fmt, low, down);
        } else {
            snprintf(fmt, sizeof fmt, "%s (control): a priority-%%d client moves the server to %%d", name[i]);
            check(up == high, fmt, high, up);
            check(down == low, fmt, low, down);
        }
    }
    printf("result: %d of %d checks passed\n", passed, checked);
    return passed == checked && checked == 4 ? 0 : 1;
}
