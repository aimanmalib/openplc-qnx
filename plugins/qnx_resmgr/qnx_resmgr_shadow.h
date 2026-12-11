// SPDX-License-Identifier: GPL-3.0-only
/*
 * Shadow image of the qnx_resmgr plugin. Clients (through /dev/openplc) only ever read and
 * write this copy; the scan cycle hooks move data between it and the runtime buffers.
 * Fixed size, no allocation after init. Educational prototype, not for real machinery.
 */
#ifndef QNX_RESMGR_SHADOW_H
#define QNX_RESMGR_SHADOW_H

#include <pthread.h>
#include <stdint.h>

#include "plugin_types.h"

/* Upper bound of the address range the plugin can serve. The active range is set in
 * qnx_resmgr.json and is clamped to this bound and to the runtime buffer_size. */
#define QNX_SHADOW_MAX 64

typedef struct
{
    pthread_mutex_t lock; /* PTHREAD_PRIO_INHERIT; held only for fixed-size copies */
    int size;             /* active entries, <= QNX_SHADOW_MAX */
    uint8_t in_bits[QNX_SHADOW_MAX][8];
    uint8_t in_bits_owned[QNX_SHADOW_MAX]; /* bit mask: written by a client at least once */
    uint16_t in_words[QNX_SHADOW_MAX];
    uint8_t in_words_owned[QNX_SHADOW_MAX];
    uint8_t out_bits[QNX_SHADOW_MAX][8];
    uint16_t out_words[QNX_SHADOW_MAX];
    unsigned long long cycles;
} qnx_shadow_t;

int qnx_shadow_init(qnx_shadow_t *s);
void qnx_shadow_destroy(qnx_shadow_t *s);

/* Scan cycle side. The runtime holds its buffer mutex around both calls. */
void qnx_shadow_to_runtime(qnx_shadow_t *s, const plugin_runtime_args_t *a);
/* qnx_shadow_from_runtime returns 1 when an output value differs from the previous cycle, else 0
 * (io_notify, ADR 0043). */
int qnx_shadow_from_runtime(qnx_shadow_t *s, const plugin_runtime_args_t *a);

/* Client side (service thread). Return 0, or -ENOENT for an address out of range,
 * -EINVAL for a bad value. */
int qnx_shadow_set_in_bit(qnx_shadow_t *s, int byte, int bit, int value);
int qnx_shadow_set_in_word(qnx_shadow_t *s, int index, long value);
int qnx_shadow_get_out_bit(qnx_shadow_t *s, int byte, int bit, int *value);
int qnx_shadow_get_out_word(qnx_shadow_t *s, int index, uint16_t *value);
/* Input values as a client last wrote them (0 before any write). */
int qnx_shadow_get_in_bit(qnx_shadow_t *s, int byte, int bit, int *value);
int qnx_shadow_get_in_word(qnx_shadow_t *s, int index, uint16_t *value);
unsigned long long qnx_shadow_cycles(qnx_shadow_t *s);

#endif
