#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <omp.h>

#define POLY 0x0000000000000007ULL
#define PERIOD 1317624576693539401ULL
#define CHUNK 128

/* Advance the 64-bit LFSR stream by 'n' steps in O(log n) time */
uint64_t starts(uint64_t n) {
    int i, j;
    uint64_t m2[64];
    uint64_t temp, ran;

    while (n < 0) n += PERIOD;
    while (n > PERIOD) n -= PERIOD;
    if (n == 0) return 0x1ULL;

    temp = 0x1ULL;
    for (i = 0; i < 64; i++) {
        m2[i] = temp;
        temp = (temp << 1) ^ ((int64_t)temp < 0 ? POLY : 0);
        temp = (temp << 1) ^ ((int64_t)temp < 0 ? POLY : 0);
    }

    for (i = 62; i >= 0; i--)
        if ((n >> i) & 1) break;

    ran = 0x2ULL;
    while (i > 0) {
        temp = 0;
        for (j = 0; j < 64; j++)
            if ((ran >> j) & 1) temp ^= m2[j];
        ran = temp;
        i -= 1;
        if ((n >> i) & 1)
            ran = (ran << 1) ^ ((int64_t)ran < 0 ? POLY : 0);
    }
    return ran;
}

int main(int argc, char **argv) {
    /* Default: 2^27 elements = 1 GB table; 4x updates */
    int log2_size = (argc > 1) ? atoi(argv[1]) : 27;
    uint64_t table_size = 1ULL << log2_size;
    uint64_t n_updates = 4ULL * table_size;

    uint64_t *table = (uint64_t *)aligned_alloc(64, table_size * sizeof(uint64_t));
    if (!table) {
        perror("Allocation failed");
        return 1;
    }

    /* Parallel initialization (first-touch for NUMA) */
    #pragma omp parallel for schedule(static)
    for (uint64_t i = 0; i < table_size; i++) {
        table[i] = i;
    }

    double t_start = omp_get_wtime();

    #pragma omp parallel
    {
        int tid = omp_get_thread_num();
        int nthreads = omp_get_num_threads();
        uint64_t updates_per_thread = n_updates / nthreads;
        uint64_t ran[CHUNK];

        /* Initialize independent LFSR seeds per thread */
        for (int j = 0; j < CHUNK; j++) {
            ran[j] = starts(tid * updates_per_thread + (updates_per_thread / CHUNK) * j);
        }

        /* Lock-free random read-modify-write loop */
        for (uint64_t i = 0; i < updates_per_thread / CHUNK; i++) {
            for (int j = 0; j < CHUNK; j++) {
                ran[j] = (ran[j] << 1) ^ ((int64_t)ran[j] < 0 ? POLY : 0);
                table[ran[j] & (table_size - 1)] ^= ran[j];
            }
        }
    }

    double elapsed = omp_get_wtime() - t_start;
    double gups = (double)n_updates / elapsed / 1e9;

    printf("Table Size : %.2f GB (2^%d elements)\n", (table_size * 8.0) / (1024*1024*1024), log2_size);
    printf("Threads    : %d\n", omp_get_max_threads());
    printf("Time       : %.4f s\n", elapsed);
    printf("Performance: %.4f GUPS\n", gups);

    free(table);
    return 0;
}
