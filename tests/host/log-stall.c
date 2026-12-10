// SPDX-License-Identifier: GPL-3.0-only
/* Regression test for patches/0009 (ADR 0032), built on the host against the patched
 * upstream core/src/plc_app/utils/log.c with -D__QNX__ (the patch is guarded).
 *
 * The log server here accepts the runtime's log connection and never reads it, as the
 * end that QNX io-sock kept after kill -9 of the REST server did. Then 3,000 log lines
 * of about 1.5 KB are written, far beyond any socket buffer. Before the patch the first
 * full buffer blocks write() for good and the alarm fails the test. With the patch every
 * call returns and the logger reconnects: a second connection is accepted.
 * Educational prototype, not for controlling real machinery. */
#include "log.h"

#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

volatile sig_atomic_t keep_running = 1;

#define LINES 3000
#define LIMIT_S 60

static void on_alarm(int sig)
{
    (void)sig;
    static const char msg[] = "FAIL a log call still blocks on a connection nobody reads\n";
    (void)!write(STDOUT_FILENO, msg, sizeof(msg) - 1);
    _exit(1);
}

static int accept_within(int listener, int ms)
{
    struct pollfd p = {.fd = listener, .events = POLLIN};
    if (poll(&p, 1, ms) <= 0)
        return -1;
    return accept(listener, NULL, NULL);
}

int main(int argc, char **argv)
{
    if (argc != 2)
    {
        fprintf(stderr, "usage: %s SOCKET-PATH\n", argv[0]);
        return 2;
    }
    struct sockaddr_un addr = {.sun_family = AF_UNIX};
    strncpy(addr.sun_path, argv[1], sizeof(addr.sun_path) - 1);
    unlink(argv[1]);
    int listener = socket(AF_UNIX, SOCK_STREAM, 0);
    if (listener < 0 || bind(listener, (struct sockaddr *)&addr, sizeof(addr)) != 0 ||
        listen(listener, 4) != 0)
    {
        perror("listener");
        return 2;
    }
    if (log_init(argv[1]) != 0)
        return 2;
    int first = accept_within(listener, 5000);
    if (first < 0)
    {
        printf("FAIL the logger did not connect\n");
        return 1;
    }
    printf("PASS the logger connected; this end never reads it\n");

    signal(SIGALRM, on_alarm);
    alarm(LIMIT_S);
    char line[1500];
    memset(line, 'x', sizeof(line) - 1);
    line[sizeof(line) - 1] = '\0';
    for (int i = 0; i < LINES; i++)
        log_info("%d %s", i, line);
    alarm(0);
    printf("PASS %d log calls of about 1.5 KB returned\n", LINES);

    int second = accept_within(listener, 5000);
    if (second < 0)
    {
        printf("FAIL the logger did not reconnect after dropping the stalled connection\n");
        return 1;
    }
    printf("PASS the logger dropped the stalled connection and connected again\n");
    keep_running = 0;
    unlink(argv[1]);
    return 0;
}
