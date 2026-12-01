// SPDX-License-Identifier: GPL-3.0-only
/*
 * Lifecycle harness for libqnx_resmgr.so. Mirrors what the runtime does on every PLC start:
 * dlopen, init, start_loop, scan cycles, stop_loop, cleanup, dlclose; 25 times in a row
 * (upstream's "25 rapid start/stop pairs" wedge guard). A thread left running into
 * dlclose() would crash here. Also checks the shadow image rules directly.
 * Usage: tests/lifecycle ./libqnx_resmgr.so
 */
#include <dlfcn.h>
#include <errno.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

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

static int lifecycle(const char *so, plugin_runtime_args_t *a)
{
#if defined(__QNX__)
    int real_attach = geteuid() == 0;
#else
    int real_attach = 0;
#endif
    for (int pair = 0; pair < PAIRS; pair++)
    {
        void *h = dlopen(so, RTLD_NOW | RTLD_LOCAL);
        if (!h)
        {
            printf("dlopen: %s\n", dlerror());
            return -1;
        }
        int (*init)(void *) = (int (*)(void *))dlsym(h, "init");
        int (*start)(void) = (int (*)(void))dlsym(h, "start_loop");
        void (*stop)(void) = (void (*)(void))dlsym(h, "stop_loop");
        void (*clean)(void) = (void (*)(void))dlsym(h, "cleanup");
        void (*cs)(void) = (void (*)(void))dlsym(h, "cycle_start");
        void (*ce)(void) = (void (*)(void))dlsym(h, "cycle_end");
        if (!init || !start || !stop || !clean || !cs || !ce || init(a) != 0)
            return -1;
        starts_ok += start() == 0;
        for (int c = 0; c < 10; c++)
        {
            cs();
            ce();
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
            stop(); /* odd pairs: explicit stop; even pairs: cleanup() must stop the thread */
        clean();
        dlclose(h);
        if (real_attach)
            detach_seen += system("test -e " MOUNT_STATUS) != 0;
    }
    return 0;
}

int main(int argc, char **argv)
{
    if (argc != 2)
    {
        fprintf(stderr, "usage: %s <libqnx_resmgr.so>\n", argv[0]);
        return 2;
    }
    plugin_runtime_args_t a;
    fake_args(&a);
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
    qnx_shadow_from_runtime(&s, &a);
    int bit = -1;
    uint16_t word = 0;
    CHECK(qnx_shadow_get_out_bit(&s, 0, 0, &bit) == 0 && bit == 1, "cycle_end publishes qx/0.0");
    CHECK(qnx_shadow_get_out_word(&s, 2, &word) == 0 && word == 900, "cycle_end publishes qw/2");
    CHECK(qnx_shadow_set_in_bit(&s, 0, 8, 1) == -ENOENT, "bit 8 is ENOENT");
    CHECK(qnx_shadow_set_in_word(&s, QNX_SHADOW_MAX, 1) == -ENOENT, "word past range is ENOENT");
    CHECK(qnx_shadow_set_in_bit(&s, 0, 1, 2) == -EINVAL, "bit value 2 is EINVAL");
    CHECK(qnx_shadow_set_in_word(&s, 0, 65536) == -EINVAL, "word value 65536 is EINVAL");
    CHECK(qnx_shadow_get_in_bit(&s, 0, 3, &bit) == 0 && bit == 1, "ix/0.3 reads back 1");
    CHECK(qnx_shadow_cycles(&s) == 1, "one cycle counted");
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

    printf("%s: %d failure(s)\n", failures ? "FAILED" : "OK", failures);
    return failures ? 1 : 0;
}
