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
#include <stdio.h>
#include <string.h>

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
static void quiet_log(const char *fmt, ...)
{
    (void)fmt;
    log_lines++; /* the runtime's log functions; the harness only counts calls */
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
             "qnx_resmgr.json");
}

static int lifecycle(const char *so, plugin_runtime_args_t *a)
{
    for (int pair = 0; pair < PAIRS; pair++)
    {
        void *h = dlopen(so, RTLD_NOW | RTLD_LOCAL);
        if (!h)
        {
            printf("dlopen: %s\n", dlerror());
            return -1;
        }
        int (*init)(void *) = (int (*)(void *))dlsym(h, "init");
        void (*start)(void) = (void (*)(void))dlsym(h, "start_loop");
        void (*stop)(void) = (void (*)(void))dlsym(h, "stop_loop");
        void (*clean)(void) = (void (*)(void))dlsym(h, "cleanup");
        void (*cs)(void) = (void (*)(void))dlsym(h, "cycle_start");
        void (*ce)(void) = (void (*)(void))dlsym(h, "cycle_end");
        if (!init || !start || !stop || !clean || !cs || !ce || init(a) != 0)
            return -1;
        start();
        for (int c = 0; c < 10; c++)
        {
            cs();
            ce();
        }
        if (pair % 2)
            stop(); /* odd pairs: explicit stop; even pairs: cleanup() must stop the thread */
        clean();
        dlclose(h);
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
    CHECK(log_lines > 0, "plugin logs through the runtime log functions");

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
    qnx_shadow_destroy(&s);

    printf("%s: %d failure(s)\n", failures ? "FAILED" : "OK", failures);
    return failures ? 1 : 0;
}
