/*
 * The GUPS update loop of progs/gups.c on a table in the shared range: 128
 * LFSR streams, read-xor-write. The update count is set separately from the
 * table size so that slow configurations finish.
 */
#include "edm_app.h"

#define POLY 0x0000000000000007UL
#define STREAMS 128

static inline uint64_t
lfsr(uint64_t r)
{
    return (r << 1) ^ ((int64_t)r < 0 ? POLY : 0);
}

int
main(int argc, char **argv)
{
    int log2_size = arg_u64(argc, argv, "--log2", 19);
    uint64_t updates = arg_u64(argc, argv, "--updates", 1 << 17);
    uint64_t size = 1UL << log2_size;
    app_setup(argc, argv, size * 8);

    const size_t w = chunk / 8;
    updates -= updates % STREAMS;

    uint64_t ran[STREAMS], s = 0x2545f4914f6cdd1dUL;
    for (int j = 0; j < STREAMS; j++)
        ran[j] = next_rand(&s);

    enclave_enter();
    uint64_t expect = 0;
    for (size_t off = 0; off < size * 8; off += chunk) {
        uint64_t *p = chunk_write_begin(off, BUF(0));
        for (size_t i = 0; i < w; i++) {
            p[i] = off / 8 + i;
            expect ^= p[i];
        }
        chunk_write_end(off, p);
    }
    flush_range(DATA, size * 8);

    stats_reset();
    uint64_t start = now_ns();
    for (uint64_t i = 0; i < updates / STREAMS; i++) {
        if (i == updates / STREAMS / 2)
            midpoint();
        for (int j = 0; j < STREAMS; j++) {
            ran[j] = lfsr(ran[j]);
            expect ^= ran[j];
            uint64_t idx = ran[j] & (size - 1);
            if (!sw) {
                ((uint64_t *)DATA)[idx] ^= ran[j];
            } else {
                size_t off = (idx * 8) & ~(chunk - 1);
                uint64_t *p = BUF(0);
                chunk_read(off, p);
                p[idx & (w - 1)] ^= ran[j];
                chunk_write_end(off, p);
            }
            tick(1);
        }
    }
    uint64_t runtime = now_ns() - start;
    stats_dump();

    /* The XOR of the table must equal that of the initial values and every
     * update. */
    uint64_t got = 0;
    for (size_t off = 0; off < size * 8; off += chunk) {
        const uint64_t *p = chunk_read(off, BUF(0));
        for (size_t i = 0; i < w; i++)
            got ^= p[i];
    }
    enclave_exit();

    int ok = got == expect;
    app_report("gups", ok, runtime);
    char config[64];
    snprintf(config, sizeof config, "%s/chunk=%zu/interval=%lu/revoke=%d",
             sw ? "sw" : "native", chunk, (unsigned long)interval, do_revoke);
    result("gups", config, "MUPS", updates * 1000.0 / runtime);
    return ok ? 0 : 2;
}
