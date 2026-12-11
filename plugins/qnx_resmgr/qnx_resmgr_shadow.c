// SPDX-License-Identifier: GPL-3.0-only
/* Shadow image of the qnx_resmgr plugin (see qnx_resmgr_shadow.h). */
#include <errno.h>
#include <string.h>

#include "qnx_resmgr_shadow.h"

int qnx_shadow_init(qnx_shadow_t *s)
{
    pthread_mutexattr_t attr;
    memset(s, 0, sizeof(*s));
    s->size = QNX_SHADOW_MAX;
    if (pthread_mutexattr_init(&attr) != 0)
        return -1;
    int rc = pthread_mutexattr_setprotocol(&attr, PTHREAD_PRIO_INHERIT);
    if (rc == 0)
        rc = pthread_mutex_init(&s->lock, &attr);
    pthread_mutexattr_destroy(&attr);
    return rc == 0 ? 0 : -1;
}

void qnx_shadow_destroy(qnx_shadow_t *s)
{
    pthread_mutex_destroy(&s->lock);
}

static int active(const qnx_shadow_t *s, const plugin_runtime_args_t *a)
{
    return (a->buffer_size < s->size) ? a->buffer_size : s->size;
}

void qnx_shadow_to_runtime(qnx_shadow_t *s, const plugin_runtime_args_t *a)
{
    int n = active(s, a);
    pthread_mutex_lock(&s->lock);
    for (int i = 0; i < n; i++)
    {
        for (int b = 0; b < 8; b++)
            if ((s->in_bits_owned[i] >> b) & 1u && a->bool_input && a->bool_input[i][b])
                *a->bool_input[i][b] = s->in_bits[i][b];
        if (s->in_words_owned[i] && a->int_input && a->int_input[i])
            *a->int_input[i] = s->in_words[i];
    }
    pthread_mutex_unlock(&s->lock);
}

int qnx_shadow_from_runtime(qnx_shadow_t *s, const plugin_runtime_args_t *a)
{
    int n = active(s, a), changed = 0;
    pthread_mutex_lock(&s->lock);
    for (int i = 0; i < n; i++)
    {
        for (int b = 0; b < 8; b++)
            if (a->bool_output && a->bool_output[i][b])
            {
                uint8_t v = *a->bool_output[i][b] ? 1 : 0;
                changed |= v != s->out_bits[i][b];
                s->out_bits[i][b] = v;
            }
        if (a->int_output && a->int_output[i])
        {
            changed |= *a->int_output[i] != s->out_words[i];
            s->out_words[i] = *a->int_output[i];
        }
    }
    s->cycles++;
    pthread_mutex_unlock(&s->lock);
    return changed;
}

int qnx_shadow_set_in_bit(qnx_shadow_t *s, int byte, int bit, int value)
{
    if (byte < 0 || byte >= s->size || bit < 0 || bit > 7)
        return -ENOENT;
    if (value != 0 && value != 1)
        return -EINVAL;
    pthread_mutex_lock(&s->lock);
    s->in_bits[byte][bit] = (uint8_t)value;
    s->in_bits_owned[byte] |= (uint8_t)(1u << bit);
    pthread_mutex_unlock(&s->lock);
    return 0;
}

int qnx_shadow_set_in_word(qnx_shadow_t *s, int index, long value)
{
    if (index < 0 || index >= s->size)
        return -ENOENT;
    if (value < 0 || value > 65535)
        return -EINVAL;
    pthread_mutex_lock(&s->lock);
    s->in_words[index] = (uint16_t)value;
    s->in_words_owned[index] = 1;
    pthread_mutex_unlock(&s->lock);
    return 0;
}

int qnx_shadow_get_out_bit(qnx_shadow_t *s, int byte, int bit, int *value)
{
    if (byte < 0 || byte >= s->size || bit < 0 || bit > 7)
        return -ENOENT;
    pthread_mutex_lock(&s->lock);
    *value = s->out_bits[byte][bit];
    pthread_mutex_unlock(&s->lock);
    return 0;
}

int qnx_shadow_get_out_word(qnx_shadow_t *s, int index, uint16_t *value)
{
    if (index < 0 || index >= s->size)
        return -ENOENT;
    pthread_mutex_lock(&s->lock);
    *value = s->out_words[index];
    pthread_mutex_unlock(&s->lock);
    return 0;
}

int qnx_shadow_get_in_bit(qnx_shadow_t *s, int byte, int bit, int *value)
{
    if (byte < 0 || byte >= s->size || bit < 0 || bit > 7)
        return -ENOENT;
    pthread_mutex_lock(&s->lock);
    *value = s->in_bits[byte][bit];
    pthread_mutex_unlock(&s->lock);
    return 0;
}

int qnx_shadow_get_in_word(qnx_shadow_t *s, int index, uint16_t *value)
{
    if (index < 0 || index >= s->size)
        return -ENOENT;
    pthread_mutex_lock(&s->lock);
    *value = s->in_words[index];
    pthread_mutex_unlock(&s->lock);
    return 0;
}

unsigned long long qnx_shadow_cycles(qnx_shadow_t *s)
{
    pthread_mutex_lock(&s->lock);
    unsigned long long n = s->cycles;
    pthread_mutex_unlock(&s->lock);
    return n;
}
