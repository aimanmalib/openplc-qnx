# SPDX-License-Identifier: GPL-3.0-only
# Builds openplc-wd (ADR 0040) natively on the QNX target: make CC=cc (clang).
# wd_logic.c also builds on Linux for the host unit test (tests/host/wd-logic.c).
CC ?= cc
CFLAGS ?= -O2
CFLAGS += -std=c11 -Wall -Wextra -Werror -D_QNX_SOURCE -D_POSIX_C_SOURCE=200809L -I. -I../../../plugins/qnx_resmgr

openplc-wd: openplc-wd.c wd_logic.c wd_logic.h ../../../plugins/qnx_resmgr/qnx_wd_proto.h
	$(CC) $(CFLAGS) -o $@ openplc-wd.c wd_logic.c

clean:
	rm -f openplc-wd

.PHONY: clean
