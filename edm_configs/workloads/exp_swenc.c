/*
 * Experiment 1: software encryption of a shared range used by an enclave.
 *
 * native: the enclave loads and stores the shared range directly.
 * sw:     the range holds ciphertext. Because CXL coherence does not cover
 *         private plaintext copies, every access to a chunk decrypts it into
 *         enclave memory again, and every write re-encrypts it.
 */
#include "edm_common.h"

static uint8_t *const shared = (uint8_t *)SHARED_VA;
static uint8_t *const priv = (uint8_t *)PRIVATE_VA;

int
main(int argc, char **argv)
{
    int sw = !strcmp(arg_str(argc, argv, "--mode", "native"), "sw");
    size_t size = arg_u64(argc, argv, "--size", 4 << 20);
    size_t chunk = arg_u64(argc, argv, "--chunk", 64);
    uint64_t hops = arg_u64(argc, argv, "--hops", 20000);
    use_enclave = arg_u64(argc, argv, "--enclave", 0);

    if (chunk < LINE || chunk > 4096 || (chunk & (chunk - 1)) ||
        size % chunk || size > SHARED_SIZE) {
        fprintf(stderr, "bad --size or --chunk\n");
        return 1;
    }
    map_regions();

    char config[64];
    snprintf(config, sizeof config, "%s/chunk=%zu", sw ? "sw" : "native",
             chunk);

    xts_key key;
    if (sw)
        xts_init(&key, 42);

    size_t lines = size / LINE;

    /* A single cycle over all lines (Sattolo), for the pointer chase. */
    uint32_t *next = malloc(lines * sizeof *next);
    uint64_t seed = 12345;
    for (size_t i = 0; i < lines; i++)
        next[i] = i;
    for (size_t i = lines - 1; i > 0; i--) {
        size_t j = next_rand(&seed) % i;
        uint32_t t = next[i];
        next[i] = next[j];
        next[j] = t;
    }

    enclave_enter();

    /* Word 0 of each line is the chase pointer, the rest is payload. */
    uint64_t expect = 0;
    for (size_t off = 0; off < size; off += chunk) {
        uint64_t *w = (uint64_t *)priv;
        for (size_t i = 0; i < chunk / 8; i++) {
            size_t line = (off + i * 8) / LINE;
            w[i] = (i % 8) ? off + i : next[line];
            expect += w[i];
        }
        if (sw)
            xts_crypt(&key, shared + off, priv, chunk, off / chunk, 0);
        else
            memcpy(shared + off, priv, chunk);
    }

    /* Sequential read bandwidth. */
    flush_range(shared, size);
    stats_reset();
    uint64_t t0 = now_ns();
    uint64_t sum = 0;
    for (size_t off = 0; off < size; off += chunk) {
        const uint64_t *w = (const uint64_t *)(shared + off);
        if (sw) {
            xts_crypt(&key, priv, shared + off, chunk, off / chunk, 1);
            w = (const uint64_t *)priv;
        }
        /* Unrolled by a line, so loop overhead does not limit bandwidth. */
        for (size_t i = 0; i < chunk / 8; i += 8)
            sum += w[i] + w[i + 1] + w[i + 2] + w[i + 3] + w[i + 4] +
                   w[i + 5] + w[i + 6] + w[i + 7];
    }
    uint64_t t1 = now_ns();
    stats_dump();
    result("swenc", config, "read_MBps", size * 1000.0 / (t1 - t0));
    result("swenc", config, "verify_ok", sum == expect);

    /* Latency of dependent random reads. */
    flush_range(shared, size);
    stats_reset();
    t0 = now_ns();
    uint64_t line = 0;
    for (uint64_t h = 0; h < hops; h++) {
        size_t off = line * LINE;
        if (sw) {
            size_t base = off & ~(chunk - 1);
            xts_crypt(&key, priv, shared + base, chunk, base / chunk, 1);
            line = *(const uint64_t *)(priv + (off - base));
        } else {
            line = *(volatile uint64_t *)(shared + off);
        }
    }
    t1 = now_ns();
    stats_dump();
    result("swenc", config, "latency_ns", (double)(t1 - t0) / hops);

    /* Sequential write bandwidth. The first pass is not timed: it leaves the
     * cache full of dirty lines, so that during the timed pass one line is
     * written back for every line stored. No flush is involved. */
    flush_range(shared, size);
    for (int pass = 0; pass < 2; pass++) {
        if (pass) {
            stats_reset();
            t0 = now_ns();
        }
        for (size_t off = 0; off < size; off += chunk) {
            uint64_t *w = (uint64_t *)(sw ? priv : shared + off);
            for (size_t i = 0; i < chunk / 8; i++)
                w[i] = off + i + pass;
            if (sw)
                xts_crypt(&key, shared + off, priv, chunk, off / chunk, 0);
        }
    }
    t1 = now_ns();
    stats_dump();
    result("swenc", config, "write_MBps", size * 1000.0 / (t1 - t0));

    enclave_exit();
    /* Keep the chase from being optimized away. */
    fprintf(stderr, "chase ended at line %lu\n", (unsigned long)line);
    return sum == expect ? 0 : 2;
}
