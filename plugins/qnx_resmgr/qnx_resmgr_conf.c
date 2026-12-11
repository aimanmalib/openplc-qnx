// SPDX-License-Identifier: GPL-3.0-only
/* Settings of the qnx_resmgr plugin (see qnx_resmgr_conf.h). */
#include <ctype.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "qnx_resmgr_conf.h"
#include "qnx_resmgr_shadow.h"

void qnx_conf_defaults(qnx_conf_t *c)
{
    memset(c, 0, sizeof(*c));
    snprintf(c->mount_point, sizeof(c->mount_point), "/dev/openplc");
    c->mode = 0660;
    snprintf(c->owner, sizeof(c->owner), "root");
    c->ix_bytes = c->iw_words = c->qx_bytes = c->qw_words = 8;
    c->service_priority = 10;
    snprintf(c->watchdog, sizeof(c->watchdog), "openplc-wd");
}

static const char *skip_ws(const char *p)
{
    while (*p && isspace((unsigned char)*p))
        p++;
    return p;
}

/* Reads a JSON string without escapes into out. Returns the position after it, or NULL. */
static const char *read_string(const char *p, char *out, size_t outlen)
{
    if (*p != '"')
        return NULL;
    size_t n = 0;
    for (p++; *p && *p != '"'; p++)
    {
        if (*p == '\\' || n + 1 >= outlen)
            return NULL;
        out[n++] = *p;
    }
    if (*p != '"')
        return NULL;
    out[n] = '\0';
    return p + 1;
}

static int set_int(int *dst, long v, long lo, long hi)
{
    if (v < lo || v > hi)
        return -1;
    *dst = (int)v;
    return 0;
}

static int apply(qnx_conf_t *c, const char *key, const char *sval, long ival, int is_str)
{
    if (strcmp(key, "mount_point") == 0 && is_str)
        return (sval[0] == '/' && strlen(sval) < sizeof(c->mount_point))
                   ? (snprintf(c->mount_point, sizeof(c->mount_point), "%s", sval), 0)
                   : -1;
    if (strcmp(key, "owner") == 0 && is_str)
        return (sval[0] && strlen(sval) < sizeof(c->owner))
                   ? (snprintf(c->owner, sizeof(c->owner), "%s", sval), 0)
                   : -1;
    if (strcmp(key, "watchdog") == 0 && is_str)
        return (strlen(sval) < sizeof(c->watchdog) && !strchr(sval, '/'))
                   ? (snprintf(c->watchdog, sizeof(c->watchdog), "%s", sval), 0)
                   : -1;
    if (strcmp(key, "mode") == 0 && is_str)
    {
        char *end;
        errno = 0;
        unsigned long m = strtoul(sval, &end, 8);
        if (errno || *end || end == sval || m > 0777)
            return -1;
        c->mode = (unsigned)m;
        return 0;
    }
    if (is_str)
        return -1;
    if (strcmp(key, "ix_bytes") == 0)
        return set_int(&c->ix_bytes, ival, 0, QNX_SHADOW_MAX);
    if (strcmp(key, "iw_words") == 0)
        return set_int(&c->iw_words, ival, 0, QNX_SHADOW_MAX);
    if (strcmp(key, "qx_bytes") == 0)
        return set_int(&c->qx_bytes, ival, 0, QNX_SHADOW_MAX);
    if (strcmp(key, "qw_words") == 0)
        return set_int(&c->qw_words, ival, 0, QNX_SHADOW_MAX);
    if (strcmp(key, "service_priority") == 0)
        return set_int(&c->service_priority, ival, 1, 63);
    return 0; /* unknown keys are ignored, so a newer file still loads */
}

int qnx_conf_parse(const char *text, qnx_conf_t *c, char *err, int errlen)
{
    char key[32], sval[64];
    const char *p = skip_ws(text);
    qnx_conf_defaults(c);
    if (*p++ != '{')
        return snprintf(err, errlen, "not a JSON object"), -1;
    p = skip_ws(p);
    if (*p == '}')
        return 0;
    for (;;)
    {
        long ival = 0;
        int is_str = 0;
        p = read_string(skip_ws(p), key, sizeof(key));
        if (!p)
            return snprintf(err, errlen, "bad key"), -1;
        p = skip_ws(p);
        if (*p++ != ':')
            return snprintf(err, errlen, "missing ':' after %s", key), -1;
        p = skip_ws(p);
        if (*p == '"')
        {
            p = read_string(p, sval, sizeof(sval));
            if (!p)
                return snprintf(err, errlen, "bad string value for %s", key), -1;
            is_str = 1;
        }
        else
        {
            char *end;
            errno = 0;
            ival = strtol(p, &end, 10);
            if (errno || end == p)
                return snprintf(err, errlen, "value of %s is not a string or an integer", key), -1;
            p = end;
        }
        if (apply(c, key, sval, ival, is_str) != 0)
            return snprintf(err, errlen, "value of %s is out of range", key), -1;
        p = skip_ws(p);
        if (*p == '}')
            return *skip_ws(p + 1) ? (snprintf(err, errlen, "text after the object"), -1) : 0;
        if (*p++ != ',')
            return snprintf(err, errlen, "missing ',' after %s", key), -1;
    }
}

int qnx_conf_load(const char *path, qnx_conf_t *c, char *err, int errlen)
{
    char text[2048];
    FILE *f = fopen(path, "r");
    qnx_conf_defaults(c);
    if (!f)
        return snprintf(err, errlen, "%s: %s", path, strerror(errno)), -1;
    size_t n = fread(text, 1, sizeof(text) - 1, f);
    int too_big = !feof(f);
    fclose(f);
    if (too_big)
        return snprintf(err, errlen, "%s: larger than %zu bytes", path, sizeof(text) - 1), -1;
    text[n] = '\0';
    return qnx_conf_parse(text, c, err, errlen);
}
