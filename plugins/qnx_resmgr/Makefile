# SPDX-License-Identifier: GPL-3.0-only
# Builds libqnx_resmgr.so against an OpenPLC Runtime v4 source tree.
#   make OPENPLC_SRC=/opt/openplc-runtime            (on the QNX target, CC defaults to cc = clang)
#   make OPENPLC_SRC=../../upstream test             (lifecycle harness on a Linux host)
# On QNX dlopen lives in libc: make test TEST_LIBS=-lpthread (decided by the target build).
OPENPLC_SRC ?= ../../upstream
CC ?= cc
TEST_LIBS ?= -ldl -lpthread
DRV := $(OPENPLC_SRC)/core/src/drivers
CFLAGS ?= -O2
CFLAGS += -std=c11 -Wall -Wextra -fPIC -D_POSIX_C_SOURCE=200809L -I$(DRV) -I$(DRV)/plugins/native -I.
# -Werror applies to this plugin's own files; upstream's plugin_logger.c is built as upstream ships it.
SRCS := qnx_resmgr.c qnx_resmgr_shadow.c qnx_resmgr_conf.c qnx_resmgr_dev.c qnx_resmgr_wd.c
HDRS := qnx_resmgr_shadow.h qnx_resmgr_conf.h qnx_resmgr_dev.h qnx_resmgr_wd.h qnx_wd_proto.h

libqnx_resmgr.so: $(SRCS) $(HDRS) plugin_logger.o
	$(CC) $(CFLAGS) -Werror -shared -o $@ $(SRCS) plugin_logger.o -lpthread

plugin_logger.o: $(DRV)/plugins/native/plugin_logger.c
	$(CC) $(CFLAGS) -c -o $@ $<

tests/lifecycle: tests/lifecycle.c qnx_resmgr_shadow.c qnx_resmgr_conf.c $(HDRS)
	$(CC) $(CFLAGS) -Werror -o $@ tests/lifecycle.c qnx_resmgr_shadow.c qnx_resmgr_conf.c $(TEST_LIBS)

# Example io_notify client (ADR 0043); select mode builds anywhere, pulse mode needs QNX.
tests/notify: tests/notify.c
	$(CC) $(CFLAGS) -Werror -o $@ tests/notify.c

test: libqnx_resmgr.so tests/lifecycle
	./tests/lifecycle ./libqnx_resmgr.so

clean:
	rm -f libqnx_resmgr.so plugin_logger.o tests/lifecycle tests/notify

.PHONY: test clean
