// SPDX-License-Identifier: GPL-3.0-only
/*
 * Example client of io_notify on /dev/openplc (QNX only; ADR 0043). It waits for a file's value to
 * change instead of reading it in a loop.
 *
 *   notify select <file> <timeout_s>   select() on the file
 *   notify pulse  <file> <timeout_s>   ionotify() arms a pulse on a private channel
 *
 * Prints "start <value>" after the first read, then "ready <value>" (exit 0) when the value
 * changed, or "timeout" (exit 3) when it did not change within timeout_s. A file is readable
 * when its value changed since this open file last read it.
 * Educational prototype, not for controlling real machinery.
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/select.h>
#include <unistd.h>
#if defined(__QNX__)
#include <sys/iomgr.h>
#include <sys/neutrino.h>
#include <time.h>
#endif

#define EXIT_TIMEOUT 3

/* First line of the file, newline cut. lseek + read: the device answers plain reads only. */
static int value(int fd, char *out, size_t len)
{
    if (lseek(fd, 0, SEEK_SET) != 0)
        return -1;
    ssize_t n = read(fd, out, len - 1);
    if (n < 0)
        return -1;
    out[n] = '\0';
    out[strcspn(out, "\n")] = '\0';
    return 0;
}

static int wait_select(int fd, long timeout_s)
{
    fd_set r;
    FD_ZERO(&r);
    FD_SET(fd, &r);
    struct timeval tv = {.tv_sec = timeout_s, .tv_usec = 0};
    int n = select(fd + 1, &r, NULL, NULL, &tv);
    return n < 0 ? -1 : n > 0;
}

#if defined(__QNX__)
static int wait_pulse(int fd, long timeout_s)
{
    int chid = ChannelCreate(_NTO_CHF_PRIVATE);
    if (chid < 0)
        return -1;
    int coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    if (coid < 0)
        return -1;
    struct sigevent ev;
    SIGEV_PULSE_INIT(&ev, coid, SIGEV_PULSE_PRIO_INHERIT, _PULSE_CODE_MINAVAIL, 0);
    /* The server may only deliver events the client registered for it (fd = its connection). */
    if (MsgRegisterEvent(&ev, fd) == -1)
        return -1;
    int rc = ionotify(fd, _NOTIFY_ACTION_POLLARM, _NOTIFY_COND_INPUT, &ev);
    if (rc == -1)
        return -1;
    if (rc & _NOTIFY_COND_INPUT)
        return 1; /* already changed: nothing was armed */
    struct _pulse p;
    uint64_t ns = (uint64_t)timeout_s * 1000000000ULL;
    TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_RECEIVE, NULL, &ns, NULL);
    if (MsgReceivePulse(chid, &p, sizeof(p), NULL) == -1)
        return errno == ETIMEDOUT ? 0 : -1;
    return p.code == _PULSE_CODE_MINAVAIL;
}
#endif

int main(int argc, char **argv)
{
    if (argc != 4 || (strcmp(argv[1], "select") != 0 && strcmp(argv[1], "pulse") != 0))
    {
        fprintf(stderr, "usage: %s select|pulse <file> <timeout_s>\n", argv[0]);
        return 2;
    }
    long timeout_s = strtol(argv[3], NULL, 10);
    int fd = open(argv[2], O_RDONLY);
    char v[64];
    if (fd < 0 || value(fd, v, sizeof(v)) != 0)
    {
        perror(argv[2]);
        return 1;
    }
    printf("start %s\n", v);
    fflush(stdout);
    int rc;
#if defined(__QNX__)
    rc = strcmp(argv[1], "select") == 0 ? wait_select(fd, timeout_s) : wait_pulse(fd, timeout_s);
#else
    rc = strcmp(argv[1], "select") == 0 ? wait_select(fd, timeout_s) : -1;
#endif
    if (rc < 0)
    {
        perror(argv[1]);
        return 1;
    }
    if (rc == 0)
    {
        printf("timeout\n");
        return EXIT_TIMEOUT;
    }
    if (value(fd, v, sizeof(v)) != 0)
    {
        perror(argv[2]);
        return 1;
    }
    printf("ready %s\n", v);
    close(fd);
    return 0;
}
