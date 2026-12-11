// SPDX-License-Identifier: GPL-3.0-only
/*
 * The /dev/openplc resource manager of the qnx_resmgr plugin (QNX only; see qnx_resmgr_dev.h).
 *
 * One directory mount (_RESMGR_FLAG_DIR); io_open parses the rest of the path into a node of a
 * fixed table built at start from qnx_resmgr.json:
 *   status   ix/  qx/  iw/  qw/   ix/<byte>.<bit>  qx/<byte>.<bit>  iw/<n>  qw/<n>
 * Unknown path = ENOENT. Output files and status have no write bits, so opening them for
 * writing fails with EACCES in iofunc_open_default(). A written value that is not 0/1 (bits)
 * or 0..65535 (words) = EINVAL. Handlers only touch the shadow image, never runtime buffers.
 *
 * io_notify (select(), poll(), ionotify(); ADR 0043): an ix/qx/iw/qw file is "readable" when its
 * value changed since this open file last read it (or since it was opened). Client writes change
 * inputs here; output changes come from cycle_end as one coalesced pulse, and the service thread
 * compares the outputs with the values it last saw and wakes the armed clients. status and the
 * directories are always readable, like regular files; every file is always writable-ready.
 *
 * Educational prototype, not for controlling real machinery.
 */
#if defined(__QNX__)

#include <errno.h>
#include <pthread.h>
#include <pwd.h>
#include <stdatomic.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
/* iofunc.h first, so RESMGR_OCB_T / RESMGR_HANDLE_T are the iofunc types, not void. */
#include <sys/iofunc.h>
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include <sys/stat.h>
#include <dirent.h>

#include "qnx_resmgr_dev.h"

enum kind { K_ROOT, K_STATUS, K_DIR, K_FILE };
enum area { A_NONE = -1, A_IX, A_QX, A_IW, A_QW, A_COUNT };
static const char *const area_name[A_COUNT] = {"ix", "qx", "iw", "qw"};

typedef struct
{
    enum kind kind;
    enum area area;
    int index; /* byte (bits) or word number */
    int bit;   /* 0..7 for ix/qx, -1 for words */
    unsigned gen; /* value changes seen so far (service thread only) */
    int last;     /* output value the service thread last saw */
} node_t;

/* Extended OCB: the generation of its node when this open file last read it. */
typedef struct
{
    iofunc_ocb_t base;
    unsigned seen;
} ocb_t;

static struct
{
    qnx_conf_t conf;
    qnx_shadow_t *shadow;
    plugin_logger_t *log;
    const char *version;
    int (*plc_state)(void); /* runtime callback, may be NULL */
    int count[A_COUNT]; /* files per area */
    int first[A_COUNT]; /* node index of the first file of each area */
    int nnodes;
    node_t *nodes;
    iofunc_attr_t *attrs;
    iofunc_notify_t (*notify)[3]; /* per node: input, output, out-of-band */
    iofunc_mount_t mount;
    iofunc_funcs_t ocb_funcs;
    resmgr_connect_funcs_t connect;
    resmgr_io_funcs_t io;
    dispatch_t *dpp;
    dispatch_context_t *ctp;
    int chid, coid, rid, pulse, out_pulse;
    pthread_t thread;
    atomic_bool stop;
    atomic_bool out_pending; /* a pulse from cycle_end is queued and not handled yet */
} g;

static int is_bits(enum area a) { return a == A_IX || a == A_QX; }

static int node_name(int i, char *out, size_t len)
{
    const node_t *n = &g.nodes[i];
    if (n->kind == K_STATUS)
        return snprintf(out, len, "status");
    if (n->kind == K_DIR)
        return snprintf(out, len, "%s", area_name[n->area]);
    if (n->bit >= 0)
        return snprintf(out, len, "%d.%d", n->index, n->bit);
    return snprintf(out, len, "%d", n->index);
}

/* Parses "<digits>" fully into v (no sign, no spaces). */
static int parse_uint(const char *s, size_t len, int *v)
{
    if (len == 0 || len > 5)
        return -1;
    int x = 0;
    for (size_t i = 0; i < len; i++)
    {
        if (s[i] < '0' || s[i] > '9')
            return -1;
        x = x * 10 + (s[i] - '0');
    }
    *v = x;
    return 0;
}

/* Path below the mount point -> node index, or -1. */
static int lookup(const char *path)
{
    size_t len = strlen(path);
    while (len && path[len - 1] == '/')
        len--;
    if (len == 0)
        return 0;
    if (len == 6 && memcmp(path, "status", 6) == 0)
        return 1;
    for (int a = 0; a < A_COUNT; a++)
    {
        size_t an = strlen(area_name[a]);
        if (len < an || memcmp(path, area_name[a], an) != 0)
            continue;
        if (len == an)
            return 2 + a;
        if (path[an] != '/')
            return -1;
        const char *f = path + an + 1;
        size_t fl = len - an - 1;
        int index, bit = 0;
        if (is_bits((enum area)a))
        {
            const char *dot = memchr(f, '.', fl);
            if (!dot || parse_uint(f, (size_t)(dot - f), &index) != 0 ||
                parse_uint(dot + 1, fl - (size_t)(dot - f) - 1, &bit) != 0 || bit > 7)
                return -1;
            if (index >= g.count[a] / 8)
                return -1;
            return g.first[a] + index * 8 + bit;
        }
        if (parse_uint(f, fl, &index) != 0 || index >= g.count[a])
            return -1;
        return g.first[a] + index;
    }
    return -1;
}

static int node_of(const iofunc_ocb_t *ocb)
{
    return (int)(ocb->attr - g.attrs);
}

/* Current value of a file node (-1 for anything else). */
static int node_value(int i)
{
    const node_t *n = &g.nodes[i];
    int v = -1;
    uint16_t w = 0;
    switch (n->kind == K_FILE ? n->area : A_NONE)
    {
    case A_IX: qnx_shadow_get_in_bit(g.shadow, n->index, n->bit, &v); break;
    case A_QX: qnx_shadow_get_out_bit(g.shadow, n->index, n->bit, &v); break;
    case A_IW: qnx_shadow_get_in_word(g.shadow, n->index, &w); v = w; break;
    case A_QW: qnx_shadow_get_out_word(g.shadow, n->index, &w); v = w; break;
    default: break;
    }
    return v;
}

/* A file's value changed: bump its generation and wake the clients armed for input. */
static void changed(int i)
{
    g.nodes[i].gen++;
    if (g.notify[i][IOFUNC_NOTIFY_INPUT].list)
        iofunc_notify_trigger(g.notify[i], 1, IOFUNC_NOTIFY_INPUT);
}

static int io_open(resmgr_context_t *ctp, io_open_t *msg, RESMGR_HANDLE_T *handle, void *extra)
{
    (void)handle;
    int i = lookup(msg->connect.path);
    if (i < 0)
        return ENOENT;
    /* Mode bits do not stop root, and the runtime's clients often are root: refuse writes to
     * outputs and status here as well. */
    const node_t *n = &g.nodes[i];
    int writable = n->kind == K_FILE && (n->area == A_IX || n->area == A_IW);
    if ((msg->connect.ioflag & _IO_FLAG_WR) && !writable && n->kind != K_ROOT && n->kind != K_DIR)
        return EACCES;
    return iofunc_open_default(ctp, msg, &g.attrs[i], extra);
}

/* Text of a file node into buf. Returns its length or -errno. */
static const char *plc_state_name(void)
{
    static const char *const names[] = {"STOPPED", "RUNNING", "ERROR"};
    int st = g.plc_state ? g.plc_state() : -1;
    return (st >= 0 && st <= 2) ? names[st] : "unknown";
}

static int render(int i, char *buf, size_t len)
{
    const node_t *n = &g.nodes[i];
    int v = 0, rc;
    uint16_t w = 0;
    if (n->kind == K_STATUS)
        return snprintf(buf, len,
                        "plugin=running\nplc=%s\ncycles=%llu\nversion=%s\nix_bytes=%d\nqx_bytes=%d\n"
                        "iw_words=%d\nqw_words=%d\n",
                        plc_state_name(), qnx_shadow_cycles(g.shadow), g.version, g.conf.ix_bytes, g.conf.qx_bytes,
                        g.conf.iw_words, g.conf.qw_words);
    switch (n->area)
    {
    case A_IX: rc = qnx_shadow_get_in_bit(g.shadow, n->index, n->bit, &v); break;
    case A_QX: rc = qnx_shadow_get_out_bit(g.shadow, n->index, n->bit, &v); break;
    case A_IW: rc = qnx_shadow_get_in_word(g.shadow, n->index, &w); v = w; break;
    case A_QW: rc = qnx_shadow_get_out_word(g.shadow, n->index, &w); v = w; break;
    default: return -EINVAL;
    }
    return rc < 0 ? rc : snprintf(buf, len, "%d\n", v);
}

/* Children of a directory node, in listing order. */
static int children(int i, int *out, int max)
{
    const node_t *n = &g.nodes[i];
    int k = 0;
    if (n->kind == K_ROOT)
    {
        out[k++] = 1;
        for (int a = 0; a < A_COUNT && k < max; a++)
            out[k++] = 2 + a;
        return k;
    }
    for (int j = 0; j < g.count[n->area] && k < max; j++)
        out[k++] = g.first[n->area] + j;
    return k;
}

static int read_dir(resmgr_context_t *ctp, io_read_t *msg, iofunc_ocb_t *ocb, int i)
{
    static char buf[4096];
    int kids[QNX_SHADOW_MAX * 8 + 8];
    int nk = children(i, kids, (int)(sizeof(kids) / sizeof(kids[0])));
    size_t room = msg->i.nbytes < sizeof(buf) ? msg->i.nbytes : sizeof(buf);
    size_t used = 0;
    while (ocb->offset < nk)
    {
        char name[16];
        int nl = node_name(kids[ocb->offset], name, sizeof(name));
        size_t rec = (offsetof(struct dirent, d_name) + (size_t)nl + 1 + 7) & ~(size_t)7;
        if (used + rec > room)
            break;
        struct dirent *d = (struct dirent *)(buf + used);
        memset(d, 0, rec);
        d->d_ino = (ino_t)(kids[ocb->offset] + 1);
        d->d_offset = ocb->offset;
        d->d_reclen = (_Int16t)rec;
        d->d_namelen = (_Int16t)nl;
        memcpy(d->d_name, name, (size_t)nl + 1);
        used += rec;
        ocb->offset++;
    }
    if (used == 0 && ocb->offset < nk)
        return EMSGSIZE;
    _IO_SET_READ_NBYTES(ctp, used);
    return _RESMGR_PTR(ctp, buf, used);
}

static int io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb)
{
    int rc = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (rc != EOK)
        return rc;
    int i = node_of(ocb);
    int xtype = msg->i.xtype & _IO_XTYPE_MASK;
    if (g.nodes[i].kind == K_ROOT || g.nodes[i].kind == K_DIR)
        return (xtype == _IO_XTYPE_NONE || xtype == _IO_XTYPE_READDIR) ? read_dir(ctp, msg, ocb, i) : ENOSYS;
    if (xtype != _IO_XTYPE_NONE)
        return ENOSYS;
    static char text[256];
    int n = render(i, text, sizeof(text));
    if (n < 0)
        return -n;
    ((ocb_t *)ocb)->seen = g.nodes[i].gen;
    size_t off = (size_t)ocb->offset < (size_t)n ? (size_t)ocb->offset : (size_t)n;
    size_t out = (size_t)n - off;
    if (out > msg->i.nbytes)
        out = msg->i.nbytes;
    ocb->offset += (off_t)out;
    _IO_SET_READ_NBYTES(ctp, out);
    return _RESMGR_PTR(ctp, text + off, out);
}

static int io_write(resmgr_context_t *ctp, io_write_t *msg, RESMGR_OCB_T *ocb)
{
    int rc = iofunc_write_verify(ctp, msg, ocb, NULL);
    if (rc != EOK)
        return rc;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE)
        return ENOSYS;
    const node_t *n = &g.nodes[node_of(ocb)];
    if (n->kind != K_FILE || (n->area != A_IX && n->area != A_IW))
        return EACCES;
    char text[16];
    size_t nbytes = _IO_WRITE_GET_NBYTES(msg);
    if (nbytes == 0 || nbytes >= sizeof(text))
        return EINVAL;
    if (resmgr_msgget(ctp, text, nbytes, sizeof(msg->i)) != (ssize_t)nbytes)
        return EIO;
    while (nbytes && (text[nbytes - 1] == '\n' || text[nbytes - 1] == '\r' || text[nbytes - 1] == ' '))
        nbytes--;
    int v, before = node_value(node_of(ocb));
    if (parse_uint(text, nbytes, &v) != 0)
        return EINVAL;
    rc = n->area == A_IX ? qnx_shadow_set_in_bit(g.shadow, n->index, n->bit, v)
                         : qnx_shadow_set_in_word(g.shadow, n->index, v);
    if (rc < 0)
        return -rc;
    if (v != before)
        changed(node_of(ocb));
    _IO_SET_WRITE_NBYTES(ctp, _IO_WRITE_GET_NBYTES(msg));
    return EOK;
}

static int io_notify(resmgr_context_t *ctp, io_notify_t *msg, RESMGR_OCB_T *ocb)
{
    int i = node_of(ocb);
    int trig = _NOTIFY_COND_OUTPUT;
    if (g.nodes[i].kind != K_FILE || ((ocb_t *)ocb)->seen != g.nodes[i].gen)
        trig |= _NOTIFY_COND_INPUT;
    return iofunc_notify(ctp, msg, g.notify[i], trig, NULL, NULL);
}

static int io_close_ocb(resmgr_context_t *ctp, void *reserved, RESMGR_OCB_T *ocb)
{
    iofunc_notify_remove(ctp, g.notify[node_of(ocb)]);
    return iofunc_close_ocb_default(ctp, reserved, ocb);
}

static IOFUNC_OCB_T *ocb_calloc(resmgr_context_t *ctp, IOFUNC_ATTR_T *attr)
{
    (void)ctp;
    ocb_t *o = calloc(1, sizeof(*o));
    if (!o)
        return NULL;
    o->seen = g.nodes[attr - g.attrs].gen; /* a fresh open waits for the next change */
    return &o->base;
}

static void ocb_free(IOFUNC_OCB_T *ocb)
{
    free(ocb);
}

/* cycle_end saw an output change: compare every output file with the value last seen. */
static int on_out_pulse(message_context_t *ctp, int code, unsigned flags, void *handle)
{
    (void)ctp; (void)code; (void)flags; (void)handle;
    atomic_store(&g.out_pending, false); /* before reading: a later change queues a new pulse */
    static const enum area outs[] = {A_QX, A_QW};
    for (size_t k = 0; k < sizeof(outs) / sizeof(outs[0]); k++)
        for (int i = g.first[outs[k]]; i < g.first[outs[k]] + g.count[outs[k]]; i++)
        {
            int v = node_value(i);
            if (v != g.nodes[i].last)
            {
                g.nodes[i].last = v;
                changed(i);
            }
        }
    return 0;
}

static int on_stop_pulse(message_context_t *ctp, int code, unsigned flags, void *handle)
{
    (void)ctp; (void)code; (void)flags; (void)handle;
    atomic_store(&g.stop, true);
    return 0;
}

static void *service_thread(void *unused)
{
    (void)unused;
    while (!atomic_load(&g.stop))
    {
        dispatch_context_t *c = dispatch_block(g.ctp);
        if (!c)
            continue; /* EINTR; the stop pulse ends the loop */
        g.ctp = c;
        dispatch_handler(g.ctp);
    }
    return NULL;
}

static int build_nodes(void)
{
    g.count[A_IX] = g.conf.ix_bytes * 8;
    g.count[A_QX] = g.conf.qx_bytes * 8;
    g.count[A_IW] = g.conf.iw_words;
    g.count[A_QW] = g.conf.qw_words;
    g.nnodes = 2 + A_COUNT;
    for (int a = 0; a < A_COUNT; a++)
    {
        g.first[a] = g.nnodes;
        g.nnodes += g.count[a];
    }
    g.nodes = calloc((size_t)g.nnodes, sizeof(*g.nodes));
    g.attrs = calloc((size_t)g.nnodes, sizeof(*g.attrs));
    g.notify = calloc((size_t)g.nnodes, sizeof(*g.notify));
    if (!g.nodes || !g.attrs || !g.notify)
        return -1;
    g.ocb_funcs.nfuncs = _IOFUNC_NFUNCS;
    g.ocb_funcs.ocb_calloc = ocb_calloc;
    g.ocb_funcs.ocb_free = ocb_free;
    g.mount.funcs = &g.ocb_funcs;
    uid_t uid = 0;
    gid_t gid = 0;
    struct passwd *pw = getpwnam(g.conf.owner);
    if (pw)
    {
        uid = pw->pw_uid;
        gid = pw->pw_gid;
    }
    else
        uid = (uid_t)strtoul(g.conf.owner, NULL, 10);
    mode_t rw = g.conf.mode & 0666, ro = g.conf.mode & 0444;
    mode_t dir = ro | ((ro & 0444) >> 2); /* x where r */
    for (int i = 0; i < g.nnodes; i++)
    {
        node_t *n = &g.nodes[i];
        mode_t m;
        n->area = A_NONE;
        n->bit = -1;
        if (i == 0)
            n->kind = K_ROOT, m = S_IFDIR | dir;
        else if (i == 1)
            n->kind = K_STATUS, m = S_IFREG | ro;
        else if (i < 2 + A_COUNT)
            n->kind = K_DIR, n->area = (enum area)(i - 2), m = S_IFDIR | dir;
        else
        {
            int a = A_COUNT - 1;
            while (i < g.first[a])
                a--;
            int k = i - g.first[a];
            n->kind = K_FILE;
            n->area = (enum area)a;
            n->index = is_bits(n->area) ? k / 8 : k;
            n->bit = is_bits(n->area) ? k % 8 : -1;
            m = S_IFREG | ((n->area == A_IX || n->area == A_IW) ? rw : ro);
        }
        iofunc_attr_init(&g.attrs[i], m, NULL, NULL);
        g.attrs[i].uid = uid;
        g.attrs[i].gid = gid;
        g.attrs[i].inode = (ino_t)(i + 1);
        g.attrs[i].mount = &g.mount;
    }
    return 0;
}

static void release(void)
{
    if (g.ctp)
        dispatch_context_free(g.ctp);
    if (g.rid >= 0)
        resmgr_detach(g.dpp, g.rid, _RESMGR_DETACH_ALL);
    if (g.pulse >= 0)
        pulse_detach(g.dpp, g.pulse, 0);
    if (g.out_pulse >= 0)
        pulse_detach(g.dpp, g.out_pulse, 0);
    if (g.coid >= 0)
        ConnectDetach(g.coid);
    if (g.dpp)
        dispatch_destroy(g.dpp);
    if (g.chid >= 0)
        ChannelDestroy(g.chid);
    free(g.nodes);
    free(g.attrs);
    free(g.notify);
    g.notify = NULL;
    g.ctp = NULL;
    g.dpp = NULL;
    g.nodes = NULL;
    g.attrs = NULL;
    g.rid = g.pulse = g.out_pulse = g.coid = g.chid = -1;
}

#define FAIL(what)                                                                                \
    do                                                                                            \
    {                                                                                             \
        plugin_logger_error(log, "%s: %s", what, strerror(errno));                              \
        release();                                                                                \
        return -1;                                                                                \
    } while (0)

int qnx_dev_start(qnx_shadow_t *shadow, const qnx_conf_t *conf, plugin_logger_t *log, const char *version,
                  int (*plc_state)(void))
{
    memset(&g, 0, sizeof(g));
    g.rid = g.pulse = g.out_pulse = g.coid = g.chid = -1;
    g.conf = *conf;
    g.shadow = shadow;
    g.log = log;
    g.version = version;
    g.plc_state = plc_state;
    atomic_store(&g.stop, false);
    atomic_store(&g.out_pending, false);
    if (build_nodes() != 0)
        FAIL("node table");
    /* Fixed priority: a message from a high-priority client does not raise this thread. */
    g.chid = ChannelCreate(_NTO_CHF_DISCONNECT | _NTO_CHF_UNBLOCK | _NTO_CHF_FIXED_PRIORITY);
    if (g.chid < 0)
        FAIL("ChannelCreate");
    g.dpp = dispatch_create_channel(g.chid, 0);
    if (!g.dpp)
        FAIL("dispatch_create_channel");
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &g.connect, _RESMGR_IO_NFUNCS, &g.io);
    g.connect.open = io_open;
    g.io.read = io_read;
    g.io.write = io_write;
    g.io.notify = io_notify;
    g.io.close_ocb = io_close_ocb;
    resmgr_attr_t rattr;
    memset(&rattr, 0, sizeof(rattr));
    rattr.nparts_max = 1;
    rattr.msg_max_size = 4096;
    g.rid = resmgr_attach(g.dpp, &rattr, g.conf.mount_point, _FTYPE_ANY, _RESMGR_FLAG_DIR, &g.connect,
                          &g.io, &g.attrs[0]);
    if (g.rid < 0)
        FAIL("resmgr_attach");
    g.pulse = pulse_attach(g.dpp, MSG_FLAG_ALLOC_PULSE, 0, on_stop_pulse, NULL);
    if (g.pulse < 0)
        FAIL("pulse_attach");
    g.out_pulse = pulse_attach(g.dpp, MSG_FLAG_ALLOC_PULSE, 0, on_out_pulse, NULL);
    if (g.out_pulse < 0)
        FAIL("pulse_attach (outputs)");
    g.coid = ConnectAttach(0, 0, g.chid, _NTO_SIDE_CHANNEL, 0);
    if (g.coid < 0)
        FAIL("ConnectAttach");
    g.ctp = dispatch_context_alloc(g.dpp);
    if (!g.ctp)
        FAIL("dispatch_context_alloc");

    pthread_attr_t ta;
    struct sched_param sp = {.sched_priority = g.conf.service_priority};
    pthread_attr_init(&ta);
    pthread_attr_setinheritsched(&ta, PTHREAD_EXPLICIT_SCHED);
    pthread_attr_setschedpolicy(&ta, SCHED_RR);
    pthread_attr_setschedparam(&ta, &sp);
    int rc = pthread_create(&g.thread, &ta, service_thread, NULL);
    pthread_attr_destroy(&ta);
    if (rc != 0)
    {
        errno = rc;
        FAIL("service thread");
    }
    plugin_logger_info(log, "%s attached (SCHED_RR %d, fixed-priority channel)", g.conf.mount_point,
                       g.conf.service_priority);
    return 0;
}

void qnx_dev_stop(void)
{
    if (g.coid < 0)
        return;
    atomic_store(&g.stop, true);
    MsgSendPulse(g.coid, -1, g.pulse, 0);
    pthread_join(g.thread, NULL);
    release();
    plugin_logger_info(g.log, "%s detached", g.conf.mount_point);
}

void qnx_dev_outputs_changed(void)
{
    if (g.coid < 0 || g.out_pulse < 0 || atomic_exchange(&g.out_pending, true))
        return;
    if (MsgSendPulse(g.coid, -1, g.out_pulse, 0) == -1)
        atomic_store(&g.out_pending, false);
}

#else
typedef int qnx_resmgr_dev_not_on_this_platform;
#endif
