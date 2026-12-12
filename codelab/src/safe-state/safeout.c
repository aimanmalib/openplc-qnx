/* SPDX-License-Identifier: GPL-3.0-only
 * safeout: one output as a file, written only by its owner, forced off when its heartbeat stops.
 * Codelab "A safe-state output as a QNX resource manager" (codelab/en/resmgr-safe-state.md).
 * Educational prototype, not for controlling real machinery. */
#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
struct _iofunc_ocb;
#define RESMGR_OCB_T struct _iofunc_ocb /* handlers get the iofunc OCB, with its offset */
#include <sys/dispatch.h>
#include <sys/iofunc.h>
#include <sys/neutrino.h>

static int value;                /* the output: 0 = off, the safe state; 1 = on */
static int tripped;              /* 1 after a missed heartbeat, until the owner writes "reset" */
static uid_t owner = (uid_t)-1;  /* -u: the only user who may open it for writing */
static int timeout_s;            /* -t: seconds between writes before the output is forced off */
static timer_t deadline;         /* fires a pulse when no write came in time */
static iofunc_attr_t attr;       /* owner, mode and times of /dev/safeout */

static int io_open(resmgr_context_t *ctp, io_open_t *msg, RESMGR_HANDLE_T *handle, void *extra);
static int io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb);
static int io_write(resmgr_context_t *ctp, io_write_t *msg, RESMGR_OCB_T *ocb);
static int on_deadline(message_context_t *ctp, int code, unsigned flags, void *handle);
static void arm(void);

int main(int argc, char **argv)
{
    const char *path = "/dev/safeout";
    int opt;
    while ((opt = getopt(argc, argv, "u:t:p:")) != -1)
    {
        if (opt == 'u')
            owner = (uid_t)atoi(optarg);
        else if (opt == 't')
            timeout_s = atoi(optarg);
        else if (opt == 'p')
            path = optarg;
        else
        {
            fprintf(stderr, "usage: safeout [-u owner-uid] [-t heartbeat-seconds] [-p path]\n");
            return 2;
        }
    }

    dispatch_t *dpp = dispatch_create();
    resmgr_connect_funcs_t connect_funcs;
    resmgr_io_funcs_t io_funcs;
    iofunc_func_init(_RESMGR_CONNECT_NFUNCS, &connect_funcs, _RESMGR_IO_NFUNCS, &io_funcs);
    connect_funcs.open = io_open;
    io_funcs.read = io_read;
    io_funcs.write = io_write;

    iofunc_attr_init(&attr, S_IFNAM | 0644, NULL, NULL);
    if (owner != (uid_t)-1)
        attr.uid = owner;
    if (!dpp || resmgr_attach(dpp, NULL, path, _FTYPE_ANY, 0, &connect_funcs, &io_funcs, &attr) == -1)
    {
        perror("safeout: resmgr_attach");
        return 1;
    }

    if (timeout_s > 0)
    {
        int code = pulse_attach(dpp, MSG_FLAG_ALLOC_PULSE, 0, on_deadline, NULL);
        int coid = message_connect(dpp, MSG_FLAG_SIDE_CHANNEL);
        struct sigevent ev;
        SIGEV_PULSE_INIT(&ev, coid, SIGEV_PULSE_PRIO_INHERIT, code, 0);
        if (code == -1 || coid == -1 || timer_create(CLOCK_MONOTONIC, &ev, &deadline) == -1)
        {
            perror("safeout: heartbeat timer");
            return 1;
        }
        arm();
    }

    printf("safeout: %s ready\n", path);
    fflush(stdout);
    dispatch_context_t *ctp = dispatch_context_alloc(dpp);
    for (;;)
    {
        if (dispatch_block(ctp) != NULL)
            dispatch_handler(ctp);
    }
}

static int io_read(resmgr_context_t *ctp, io_read_t *msg, RESMGR_OCB_T *ocb)
{
    int status = iofunc_read_verify(ctp, msg, ocb, NULL);
    if (status != EOK)
        return status;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE)
        return ENOSYS;

    static char text[32];
    int len = snprintf(text, sizeof text, "%d%s\n", value, tripped ? " tripped" : "");
    size_t off = (size_t)ocb->offset < (size_t)len ? (size_t)ocb->offset : (size_t)len;
    size_t n = (size_t)len - off;
    if (n > msg->i.nbytes)
        n = msg->i.nbytes;
    ocb->offset += (off_t)n;
    _IO_SET_READ_NBYTES(ctp, n);
    return _RESMGR_PTR(ctp, text + off, n);
}

static int io_write(resmgr_context_t *ctp, io_write_t *msg, RESMGR_OCB_T *ocb)
{
    int status = iofunc_write_verify(ctp, msg, ocb, NULL);
    if (status != EOK)
        return status;
    if ((msg->i.xtype & _IO_XTYPE_MASK) != _IO_XTYPE_NONE)
        return ENOSYS;

    char text[8] = "";
    size_t nbytes = _IO_WRITE_GET_NBYTES(msg);
    if (nbytes == 0 || nbytes >= sizeof text)
        return EINVAL;
    if (resmgr_msgget(ctp, text, nbytes, sizeof msg->i) != (ssize_t)nbytes)
        return EIO;

    if (strcmp(text, "reset\n") == 0 || strcmp(text, "reset") == 0)
        tripped = 0;
    else if (text[0] == '0' || text[0] == '1')
    {
        if (tripped && text[0] == '1')
            return EBUSY;
        value = text[0] - '0';
    }
    else
        return EINVAL;

    arm();
    _IO_SET_WRITE_NBYTES(ctp, nbytes);
    return EOK;
}

static int io_open(resmgr_context_t *ctp, io_open_t *msg, RESMGR_HANDLE_T *handle, void *extra)
{
    (void)handle;
    if ((msg->connect.ioflag & _IO_FLAG_WR) && owner != (uid_t)-1)
    {
        struct _client_info info;
        if (ConnectClientInfo(ctp->info.scoid, &info, 0) == -1)
            return errno;
        if (info.cred.euid != owner)
            return EACCES;
    }
    return iofunc_open_default(ctp, msg, &attr, extra);
}

static void arm(void)
{
    if (timeout_s <= 0)
        return;
    struct itimerspec its = {.it_value = {.tv_sec = timeout_s}};
    timer_settime(deadline, 0, &its, NULL);
}

static int on_deadline(message_context_t *ctp, int code, unsigned flags, void *handle)
{
    (void)ctp, (void)code, (void)flags, (void)handle;
    if (!tripped)
    {
        value = 0;
        tripped = 1;
        fprintf(stderr, "safeout: no write for %d s, output forced to 0\n", timeout_s);
    }
    return 0;
}
