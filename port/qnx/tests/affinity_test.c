// SPDX-License-Identifier: GPL-3.0-only
/* Test of plc_set_thread_affinity() from patches/0008 (core/src/plc_app/thread_affinity.h).
 *
 * Builds on QNX and on Linux against the patched upstream tree:
 *   cc -I<upstream>/core/src/plc_app -o affinity_test affinity_test.c -lpthread
 *
 * In a fresh thread, for each online CPU n: pin to {n}, read the thread's mask back from the
 * kernel, and check it is exactly {n}. Then pin to all online CPUs, check a zero mask is a
 * no-op, and check a mask naming only a CPU that does not exist is refused. Prints one line
 * per check and "affinity_test: PASS" or "FAIL". Educational prototype, not for controlling
 * real machinery. */
#define _GNU_SOURCE
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <pthread.h>

#include "thread_affinity.h"

#if defined(__QNX__)
#include <sys/neutrino.h>
#include <sys/syspage.h>
#endif

static int failures;

static void check(int ok, const char *what)
{
    printf("%s %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) failures++;
}

static int online_cpus(void)
{
#if defined(__QNX__)
    return _syspage_ptr->num_cpu;
#else
    long n = sysconf(_SC_NPROCESSORS_ONLN);
    return n > 0 ? (int)n : 1;
#endif
}

/* Read the calling thread's CPU mask from the kernel (CPUs 0..63). */
static int read_mask(uint64_t *out)
{
#if defined(__QNX__)
    /* GET_AND_SET with a zero new mask returns the current mask and changes nothing. */
    unsigned int m = 0;
    if (ThreadCtl(_NTO_TCTL_RUNMASK_GET_AND_SET, &m) == -1) return -1;
    *out = m;
    return 0;
#else
    cpu_set_t cs;
    if (pthread_getaffinity_np(pthread_self(), sizeof cs, &cs) != 0) return -1;
    uint64_t m = 0;
    for (int cpu = 0; cpu < 64 && cpu < CPU_SETSIZE; ++cpu)
    {
        if (CPU_ISSET(cpu, &cs)) m |= 1ULL << cpu;
    }
    *out = m;
    return 0;
#endif
}

static void *run(void *arg)
{
    (void)arg;
    char what[160];
    int ncpu = online_cpus();
    if (ncpu > 32) ncpu = 32; /* the QNX read-back above is 32 bits wide */
    uint64_t all = ncpu >= 64 ? ~0ULL : (1ULL << ncpu) - 1;
    uint64_t got = 0;

    printf("online CPUs: %d\n", ncpu);
    for (int cpu = 0; cpu < ncpu; ++cpu)
    {
        uint64_t want = 1ULL << cpu;
        int rc = plc_set_thread_affinity(want);
        int rd = read_mask(&got);
        snprintf(what, sizeof what, "pin to CPU %d: rc=%d (%s), kernel mask 0x%llx", cpu, rc,
                 strerror(rc), (unsigned long long)got);
        check(rc == 0 && rd == 0 && got == want, what);
    }

    int rc = plc_set_thread_affinity(all);
    int rd = read_mask(&got);
    snprintf(what, sizeof what, "pin to all CPUs 0x%llx: rc=%d, kernel mask 0x%llx",
             (unsigned long long)all, rc, (unsigned long long)got);
    check(rc == 0 && rd == 0 && got == all, what);

    rc = plc_set_thread_affinity(0);
    rd = read_mask(&got);
    snprintf(what, sizeof what, "zero mask is a no-op: rc=%d, kernel mask 0x%llx", rc,
             (unsigned long long)got);
    check(rc == 0 && rd == 0 && got == all, what);

    if (ncpu < 31)
    {
        rc = plc_set_thread_affinity(1ULL << 31);
        rd = read_mask(&got);
        snprintf(what, sizeof what, "absent CPU 31 refused: rc=%d (%s), kernel mask 0x%llx", rc,
                 strerror(rc), (unsigned long long)got);
        check(rc != 0 && rd == 0 && got == all, what);
    }
    return NULL;
}

int main(void)
{
    pthread_t t;
    if (pthread_create(&t, NULL, run, NULL) != 0)
    {
        printf("FAIL pthread_create\n");
        return 1;
    }
    pthread_join(t, NULL);
    printf("affinity_test: %s\n", failures == 0 ? "PASS" : "FAIL");
    return failures == 0 ? 0 : 1;
}
