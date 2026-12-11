// SPDX-License-Identifier: GPL-3.0-only
/*
 * Lifecycle harness for libqnx_resmgr.so. Mirrors what the runtime does on every PLC start:
 * dlopen, init, start_loop, scan cycles, stop_loop, cleanup, dlclose; 25 times in a row
 * (upstream's "25 rapid start/stop pairs" wedge guard). A thread left running into
 * dlclose() would crash here. Also checks the shadow image rules directly.
 * Usage: tests/lifecycle ./libqnx_resmgr.so [--hold-open]
 * --hold-open (QNX, root): only the stress run. In each of the 25 pairs a child process holds
 * files open under the test mount point while the plugin stops and is unloaded: on even pairs
 * it sits idle and touches its files afterwards, on odd pairs it keeps reading during the stop.
 * The stop must return, and the stale descriptors must fail with an error instead of hanging.
 */
#include <dlfcn.h>
#include <signal.h>
#include <sys/wait.h>
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <fcntl.h>

#include "qnx_resmgr_conf.h"
#include "qnx_resmgr_shadow.h"

#define N 4
#define PAIRS 25

static IEC_BOOL in_bits[N][8], out_bits[N][8];
static IEC_UINT in_words[N], out_words[N];
static IEC_BOOL *in_bit_ptr[N][8], *out_bit_ptr[N][8];
static IEC_UINT *in_word_ptr[N], *out_word_ptr[N];
static int failures;

#define CHECK(cond, what)                                                                     \
    do                                                                                        \
    {                                                                                         \
        if (cond)                                                                             \
            printf("PASS %s\n", what);                                                        \
        else                                                                                  \
        {                                                                                     \
            printf("FAIL %s\n", what);                                                        \
            failures++;                                                                       \
        }                                                                                     \
    } while (0)

static int log_lines;
/* The runtime's log functions: counted; printed only with LIFECYCLE_VERBOSE=1. */
static void quiet_log(const char *fmt, ...)
{
    log_lines++;
    if (getenv("LIFECYCLE_VERBOSE"))
    {
        va_list ap;
        va_start(ap, fmt);
        vprintf(fmt, ap);
        va_end(ap);
        putchar('\n');
    }
}

static void fake_args(plugin_runtime_args_t *a)
{
    memset(a, 0, sizeof(*a));
    a->log_info = quiet_log;
    a->log_debug = quiet_log;
    a->log_warn = quiet_log;
    a->log_error = quiet_log;
    for (int i = 0; i < N; i++)
    {
        for (int b = 0; b < 8; b++)
        {
            in_bit_ptr[i][b] = &in_bits[i][b];
            out_bit_ptr[i][b] = &out_bits[i][b];
        }
        in_word_ptr[i] = &in_words[i];
        out_word_ptr[i] = &out_words[i];
    }
    a->bool_input = in_bit_ptr;
    a->bool_output = out_bit_ptr;
    a->int_input = in_word_ptr;
    a->int_output = out_word_ptr;
    a->buffer_size = N;
    a->bits_per_buffer = 8;
    snprintf(a->plugin_specific_config_file_path, sizeof(a->plugin_specific_config_file_path),
             "tests/lifecycle.json");
}

/* On QNX as root the plugin really attaches tests/lifecycle.json's mount point. */
#define MOUNT_STATUS "/dev/openplc-lifecycle/status"
static int attach_checked, attach_seen, detach_seen, starts_ok;

struct plugin
{
    void *h;
    int (*init)(void *);
    int (*start)(void);
    void (*stop)(void);
    void (*clean)(void);
    void (*cs)(void);
    void (*ce)(void);
};

static int load(const char *so, plugin_runtime_args_t *a, struct plugin *p)
{
    p->h = dlopen(so, RTLD_NOW | RTLD_LOCAL);
    if (!p->h)
    {
        printf("dlopen: %s\n", dlerror());
        return -1;
    }
    p->init = (int (*)(void *))dlsym(p->h, "init");
    p->start = (int (*)(void))dlsym(p->h, "start_loop");
    p->stop = (void (*)(void))dlsym(p->h, "stop_loop");
    p->clean = (void (*)(void))dlsym(p->h, "cleanup");
    p->cs = (void (*)(void))dlsym(p->h, "cycle_start");
    p->ce = (void (*)(void))dlsym(p->h, "cycle_end");
    if (!p->init || !p->start || !p->stop || !p->clean || !p->cs || !p->ce || p->init(a) != 0)
        return -1;
    return 0;
}

static int lifecycle(const char *so, plugin_runtime_args_t *a)
{
#if defined(__QNX__)
    int real_attach = geteuid() == 0;
#else
    int real_attach = 0;
#endif
    for (int pair = 0; pair < PAIRS; pair++)
    {
        struct plugin p;
        if (load(so, a, &p) != 0)
            return -1;
        starts_ok += p.start() == 0;
        for (int c = 0; c < 10; c++)
        {
            p.cs();
            p.ce();
        }
        if (real_attach)
        {
            attach_checked++;
            /* QNX does not resolve a resource manager's paths for its own process (that
             * takes _RESMGR_FLAG_SELF, which the plugin does not need), so a child looks. */
            if (system("test -e " MOUNT_STATUS) == 0)
                attach_seen++;
        }
        if (pair % 2)
            p.stop(); /* odd pairs: explicit stop; even pairs: cleanup() must stop the thread */
        p.clean();
        dlclose(p.h);
        if (real_attach)
            detach_seen += system("test -e " MOUNT_STATUS) != 0;
    }
    return 0;
}

#if defined(__QNX__) /* the hold-open run attaches for real: QNX and root only */
#define MOUNT_IX "/dev/openplc-lifecycle/ix/0.0"
/* What a holder child reports after the plugin is gone. */
struct held
{
    int opened;   /* both files opened while the plugin ran */
    int busy_n;   /* busy child: reads that succeeded before the stop */
    int read_rc;  /* stale read after the stop: -1 expected */
    int read_err; /* its errno */
    int write_rc; /* stale write after the stop: -1 expected */
    int write_err;
};

/* Read from the start of the file. The plugin answers plain reads only (pread is ENOSYS). */
static ssize_t rd(int fd, char *buf, size_t len)
{
    if (lseek(fd, 0, SEEK_SET) != 0)
        return -1;
    return read(fd, buf, len);
}

/* Child: open both files, report ready, then either wait for "go" (idle) or read until the
 * descriptor fails (busy), and report what the stale descriptors did. alarm() turns a hang into
 * a SIGALRM exit the parent sees. */
static void holder(int busy, int ready_fd, int go_fd)
{
    struct held r = {0};
    char buf[256];
    alarm(15);
    int fs = open(MOUNT_STATUS, O_RDONLY), fx = open(MOUNT_IX, O_WRONLY);
    r.opened = fs >= 0 && fx >= 0 && rd(fs, buf, sizeof(buf)) > 0;
    char one = 1;
    if (write(ready_fd, &one, 1) != 1)
        _exit(3);
    if (busy)
        while (r.opened && rd(fs, buf, sizeof(buf)) > 0)
            r.busy_n++;
    else if (read(go_fd, &one, 1) != 1)
        _exit(3);
    errno = 0;
    r.read_rc = (int)rd(fs, buf, sizeof(buf));
    r.read_err = errno;
    errno = 0;
    r.write_rc = (int)write(fx, "1\n", 2);
    r.write_err = errno;
    close(fs);
    close(fx);
    if (write(ready_fd, &r, sizeof(r)) != (ssize_t)sizeof(r))
        _exit(3);
    _exit(0);
}

static int hold_open(const char *so, plugin_runtime_args_t *a)
{
    int stopped = 0, opened = 0, stale_read = 0, stale_write = 0, busy_read = 0, reported = 0, gone = 0;
    int first_read_err = 0, first_write_err = 0, same_err = 1;
    signal(SIGPIPE, SIG_IGN); /* a busy holder may be gone before the "go" byte is written */
    setvbuf(stdout, NULL, _IOLBF, 0);
    for (int pair = 0; pair < PAIRS; pair++)
    {
        int busy = pair % 2, up[2], go[2];
        struct plugin p;
        if (load(so, a, &p) != 0 || p.start() != 0 || pipe(up) != 0 || pipe(go) != 0)
            return -1;
        pid_t pid = fork();
        if (pid == 0)
        {
            close(up[0]);
            close(go[1]);
            holder(busy, up[1], go[0]);
        }
        close(up[1]);
        close(go[0]);
        char one;
        if (read(up[0], &one, 1) != 1)
            return -1;
        if (busy)
            nanosleep(&(struct timespec){0, 50000000}, NULL); /* let the busy child read a while */
        alarm(15);         /* a stop that never returns ends the harness with SIGALRM */
        if (busy)
            p.stop();
        p.clean();
        dlclose(p.h);
        alarm(0);
        stopped++;
        gone += system("test -e " MOUNT_STATUS) != 0;
        if (!busy && write(go[1], &one, 1) != 1)
            return -1;
        struct held r;
        int status = 0;
        if (read(up[0], &r, sizeof(r)) == (ssize_t)sizeof(r))
        {
            reported++;
            opened += r.opened;
            busy_read += busy && r.busy_n > 0;
            stale_read += r.read_rc < 0;
            stale_write += r.write_rc < 0;
            if (pair == 0)
            {
                first_read_err = r.read_err;
                first_write_err = r.write_err;
            }
            same_err &= r.read_err == first_read_err && r.write_err == first_write_err;
            if (r.read_rc >= 0 || r.write_rc >= 0 || (busy && r.busy_n == 0))
                printf("pair %d (%s): read before stop %s, stale read %d (%s), stale write %d (%s)\n", pair,
                       busy ? "busy" : "idle", r.busy_n ? "yes" : "no", r.read_rc, strerror(r.read_err), r.write_rc,
                       strerror(r.write_err));
        }
        waitpid(pid, &status, 0);
        close(up[0]);
        close(go[1]);
    }
    CHECK(stopped == PAIRS, "25 stops returned while a client held files open");
    CHECK(gone == PAIRS, "mount point gone after every stop");
    CHECK(reported == PAIRS && opened == PAIRS, "every holder opened status and ix/0.0, read status, and reported back");
    CHECK(busy_read == PAIRS / 2, "busy holders read status until the stop");
    CHECK(stale_read == PAIRS, "read on a held descriptor after the stop fails");
    CHECK(stale_write == PAIRS, "write on a held descriptor after the stop fails");
    printf("%s stale descriptor errors: read %s, write %s\n", same_err ? "PASS" : "FAIL", strerror(first_read_err),
           strerror(first_write_err));
    failures += !same_err;
    return 0;
}
#endif

int main(int argc, char **argv)
{
    int hold = argc == 3 && strcmp(argv[2], "--hold-open") == 0;
    if (argc != 2 && !hold)
    {
        fprintf(stderr, "usage: %s <libqnx_resmgr.so> [--hold-open]\n", argv[0]);
        return 2;
    }
    plugin_runtime_args_t a;
    fake_args(&a);
    if (hold)
    {
#if defined(__QNX__)
        if (geteuid() == 0)
        {
            CHECK(hold_open(argv[1], &a) == 0, "hold-open run set up");
            printf("%s: %d failure(s)\n", failures ? "FAILED" : "OK", failures);
            return failures ? 1 : 0;
        }
#endif
        printf("SKIP --hold-open needs QNX and root\n");
        return 0;
    }
    CHECK(lifecycle(argv[1], &a) == 0, "25 dlopen/init/start/stop/cleanup/dlclose pairs");
    CHECK(starts_ok == PAIRS, "start_loop returns 0 (the runtime marks the plugin running only then)");
    CHECK(log_lines > 0, "plugin logs through the runtime log functions");
    if (attach_checked)
    {
        CHECK(attach_seen == PAIRS, "QNX: " MOUNT_STATUS " exists after every start_loop");
        CHECK(detach_seen == PAIRS, "QNX: " MOUNT_STATUS " is gone after every cleanup");
    }
    else
        printf("SKIP resource manager attach (needs QNX and root)\n");

    qnx_shadow_t s;
    CHECK(qnx_shadow_init(&s) == 0, "shadow lock with priority inheritance");
    CHECK(qnx_shadow_set_in_word(&s, 0, 512) == 0, "set iw/0 = 512");
    CHECK(qnx_shadow_set_in_bit(&s, 0, 3, 1) == 0, "set ix/0.3 = 1");
    in_words[1] = 77;
    qnx_shadow_to_runtime(&s, &a);
    CHECK(in_words[0] == 512 && in_bits[0][3] == 1, "cycle_start copies client inputs");
    CHECK(in_words[1] == 77, "inputs never written by a client are left alone");
    out_bits[0][0] = 1;
    out_words[2] = 900;
    CHECK(qnx_shadow_from_runtime(&s, &a) == 1, "cycle_end reports changed outputs");
    CHECK(qnx_shadow_from_runtime(&s, &a) == 0, "cycle_end reports no change when outputs hold");
    int bit = -1;
    uint16_t word = 0;
    CHECK(qnx_shadow_get_out_bit(&s, 0, 0, &bit) == 0 && bit == 1, "cycle_end publishes qx/0.0");
    CHECK(qnx_shadow_get_out_word(&s, 2, &word) == 0 && word == 900, "cycle_end publishes qw/2");
    CHECK(qnx_shadow_set_in_bit(&s, 0, 8, 1) == -ENOENT, "bit 8 is ENOENT");
    CHECK(qnx_shadow_set_in_word(&s, QNX_SHADOW_MAX, 1) == -ENOENT, "word past range is ENOENT");
    CHECK(qnx_shadow_set_in_bit(&s, 0, 1, 2) == -EINVAL, "bit value 2 is EINVAL");
    CHECK(qnx_shadow_set_in_word(&s, 0, 65536) == -EINVAL, "word value 65536 is EINVAL");
    CHECK(qnx_shadow_get_in_bit(&s, 0, 3, &bit) == 0 && bit == 1, "ix/0.3 reads back 1");
    CHECK(qnx_shadow_cycles(&s) == 2, "two cycles counted");
    qnx_shadow_destroy(&s);

    qnx_conf_t c;
    char err[160];
    CHECK(qnx_conf_load("qnx_resmgr.json", &c, err, sizeof(err)) == 0 && strcmp(c.mount_point, "/dev/openplc") == 0,
          "shipped qnx_resmgr.json loads");
    CHECK(qnx_conf_parse("{\"mode\": \"0640\", \"ix_bytes\": 2, \"new_key\": 1}", &c, err, sizeof(err)) == 0 &&
              c.mode == 0640 && c.ix_bytes == 2 && c.qw_words == 8,
          "keys override defaults, unknown keys are ignored");
    CHECK(qnx_conf_parse("{\"ix_bytes\": 65}", &c, err, sizeof(err)) == -1, "range above QNX_SHADOW_MAX refused");
    CHECK(qnx_conf_parse("{\"mode\": \"999\"}", &c, err, sizeof(err)) == -1, "mode that is not octal refused");
    CHECK(qnx_conf_parse("{\"mount_point\": \"dev\"}", &c, err, sizeof(err)) == -1, "relative mount point refused");
    CHECK(qnx_conf_parse("[1]", &c, err, sizeof(err)) == -1, "not an object refused");
    CHECK(qnx_conf_parse("{}", &c, err, sizeof(err)) == 0 && strcmp(c.watchdog, "openplc-wd") == 0,
          "watchdog link on by default (openplc-wd)");
    CHECK(qnx_conf_parse("{\"watchdog\": \"\"}", &c, err, sizeof(err)) == 0 && c.watchdog[0] == '\0',
          "empty watchdog name turns the heartbeat off");
    CHECK(qnx_conf_parse("{\"watchdog\": \"a/b\"}", &c, err, sizeof(err)) == -1, "watchdog name with '/' refused");

    printf("%s: %d failure(s)\n", failures ? "FAILED" : "OK", failures);
    return failures ? 1 : 0;
}
