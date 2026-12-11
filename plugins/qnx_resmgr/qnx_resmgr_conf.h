// SPDX-License-Identifier: GPL-3.0-only
/*
 * Settings of the qnx_resmgr plugin, read from qnx_resmgr.json (the plugin's config_path in
 * plugins.conf). Flat JSON object, string and integer values only. Missing keys keep the
 * defaults below; values out of range make the whole file invalid.
 * Educational prototype, not for controlling real machinery.
 */
#ifndef QNX_RESMGR_CONF_H
#define QNX_RESMGR_CONF_H

typedef struct
{
    char mount_point[64]; /* "/dev/openplc" */
    unsigned mode;        /* permission bits of the files, 0660 */
    char owner[32];       /* user name or numeric uid, "root" */
    int ix_bytes;         /* /dev/openplc/ix/0.0 .. ix/<ix_bytes-1>.7 */
    int iw_words;
    int qx_bytes;
    int qw_words;
    int service_priority; /* SCHED_RR priority of the resource manager thread */
    char watchdog[48];    /* name of the openplc-wd watchdog (ADR 0040), "" = no heartbeat */
} qnx_conf_t;

void qnx_conf_defaults(qnx_conf_t *c);

/* Parse JSON text into c (starting from the defaults). Returns 0, or -1 with a reason in err. */
int qnx_conf_parse(const char *text, qnx_conf_t *c, char *err, int errlen);

/* Read and parse a file. Returns 0, or -1 with a reason in err. */
int qnx_conf_load(const char *path, qnx_conf_t *c, char *err, int errlen);

#endif
