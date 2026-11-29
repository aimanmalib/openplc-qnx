/* SPDX-License-Identifier: GPL-3.0-only */
/*
 * qnx_compat.h: small portability shims for building OpenPLC Runtime v4 natively on QNX 8.0.
 *
 * Rules (PRD 4.4): every shim sits behind #if defined(__QNX__) so Linux builds see an empty
 * header; a shim only enters a patch after the build on the target shows it is needed.
 * Nothing here is copied from QNX headers or from third-party ports.
 *
 * Status: skeleton. Each block below names the upstream line it is for and stays inactive
 * until the target build log proves the symbol is missing (results/qnx/).
 */
#ifndef OPENPLC_QNX_COMPAT_H
#define OPENPLC_QNX_COMPAT_H

#if defined(__QNX__)

#include <sys/socket.h>

/*
 * core/src/plc_app/utils/log.c sends with MSG_NOSIGNAL. If the QNX socket headers do not
 * define it, sending without the flag is safe only when SIGPIPE is ignored, which the port
 * does once at startup (see the patch that includes this header).
 */
#ifndef MSG_NOSIGNAL
#define OPENPLC_QNX_NEEDS_SIGPIPE_IGNORE 1
#define MSG_NOSIGNAL 0
#endif

#endif /* __QNX__ */

#endif /* OPENPLC_QNX_COMPAT_H */
