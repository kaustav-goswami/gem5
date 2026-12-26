/*
 * Microbenchmarks for the costs the TDX model adds. Run the same binary with
 * and without --tdx and compare.
 *
 *   tdx_bench firsttouch <MiB>   first write to each 4 KiB page (page accept)
 *   tdx_bench seqread <MiB>      sequential read of warmed memory
 *   tdx_bench chase <MiB>        dependent loads (memory latency)
 *   tdx_bench vmcall <count>     hypercall round trip
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "tdx_ops.h"

#define LINE 64
#define PAGE 4096

static volatile uint64_t sink;

int
main(int argc, char **argv)
{
    if (argc != 3) {
        fprintf(stderr, "usage: %s firsttouch|seqread|chase|vmcall N\n",
                argv[0]);
        return 1;
    }
    const char *test = argv[1];
    const uint64_t n = strtoull(argv[2], NULL, 0);

    if (!strcmp(test, "vmcall")) {
        for (int kind = 0; kind < 2; kind++) {
            uint64_t t0 = m5_time_ns();
            for (uint64_t i = 0; i < n; i++)
                tdx_vmcall(kind);
            printf("RESULT,vmcall,kind%d_ns,%.1f\n", kind,
                   (double)(m5_time_ns() - t0) / n);
        }
        return 0;
    }

    const size_t bytes = n << 20;
    uint8_t *buf = aligned_alloc(PAGE, bytes);
    if (!buf) {
        perror("aligned_alloc");
        return 1;
    }

    if (!strcmp(test, "firsttouch")) {
        m5_stats_reset();
        uint64_t t0 = m5_time_ns();
        for (size_t off = 0; off < bytes; off += PAGE)
            buf[off] = 1;
        uint64_t ns = m5_time_ns() - t0;
        m5_stats_dump();
        printf("RESULT,firsttouch,ns_per_page,%.1f\n",
               (double)ns / (bytes / PAGE));
    } else if (!strcmp(test, "seqread")) {
        memset(buf, 1, bytes);
        m5_stats_reset();
        uint64_t t0 = m5_time_ns(), sum = 0;
        for (size_t off = 0; off < bytes; off += sizeof(uint64_t))
            sum += *(volatile uint64_t *)(buf + off);
        uint64_t ns = m5_time_ns() - t0;
        m5_stats_dump();
        sink = sum;
        printf("RESULT,seqread,MBps,%.1f\n", bytes * 1000.0 / ns);
    } else if (!strcmp(test, "chase")) {
        /* A single random cycle over all lines (Sattolo's algorithm). */
        const size_t lines = bytes / LINE;
        size_t *order = malloc(lines * sizeof *order);
        if (!order) {
            perror("malloc");
            return 1;
        }
        for (size_t i = 0; i < lines; i++)
            order[i] = i;
        uint64_t seed = 12345;
        for (size_t i = lines - 1; i > 0; i--) {
            seed = seed * 6364136223846793005ULL + 1442695040888963407ULL;
            size_t j = (seed >> 33) % i, t = order[i];
            order[i] = order[j];
            order[j] = t;
        }
        for (size_t i = 0; i < lines; i++)
            *(void **)(buf + i * LINE) = buf + order[i] * LINE;
        const size_t steps = lines < (1 << 17) ? lines : (1 << 17);
        void *p = buf;
        m5_stats_reset();
        uint64_t t0 = m5_time_ns();
        for (size_t i = 0; i < steps; i++)
            p = *(void *volatile *)p;
        uint64_t ns = m5_time_ns() - t0;
        m5_stats_dump();
        sink = (uint64_t)p;
        printf("RESULT,chase,ns_per_load,%.1f\n", (double)ns / steps);
        free(order);
    } else {
        fprintf(stderr, "unknown test %s\n", test);
        return 1;
    }
    free(buf);
    return 0;
}
