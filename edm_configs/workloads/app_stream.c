/*
 * The four STREAM kernels of progs/stream.c on arrays in the shared range,
 * one pass each. Based on a variant of the STREAM benchmark code: these are
 * not STREAM benchmark results.
 */
#include "edm_app.h"

int
main(int argc, char **argv)
{
    size_t n = arg_u64(argc, argv, "--elements", 1 << 18);
    size_t bytes = n * sizeof(double);
    app_setup(argc, argv, 3 * bytes);
    if (bytes % chunk) {
        fprintf(stderr, "bad --elements\n");
        return 1;
    }

    const size_t a = 0, b = bytes, c = 2 * bytes;
    const size_t w = chunk / sizeof(double);
    const uint64_t lines = chunk / LINE;
    const double scalar = 3.0;
    static const char *name[4] = {"copy_MBps", "scale_MBps", "add_MBps",
                                  "triad_MBps"};
    uint64_t kernel_ns[4];

    enclave_enter();
    for (size_t off = 0; off < bytes; off += chunk) {
        double *p;
        p = chunk_write_begin(a + off, BUF(0));
        for (size_t i = 0; i < w; i++) p[i] = 1.0;
        chunk_write_end(a + off, p);
        p = chunk_write_begin(b + off, BUF(0));
        for (size_t i = 0; i < w; i++) p[i] = 2.0;
        chunk_write_end(b + off, p);
        p = chunk_write_begin(c + off, BUF(0));
        for (size_t i = 0; i < w; i++) p[i] = 0.0;
        chunk_write_end(c + off, p);
    }
    flush_range(DATA, 3 * bytes);

    stats_reset();
    uint64_t start = now_ns();
    for (int k = 0; k < 4; k++) {
        if (k == 2)
            midpoint();
        uint64_t t0 = now_ns();
        for (size_t off = 0; off < bytes; off += chunk) {
            const double *x, *y;
            double *z;
            size_t dst;
            switch (k) {
              case 0: /* c = a */
                x = chunk_read(a + off, BUF(0));
                z = chunk_write_begin(dst = c + off, BUF(2));
                for (size_t i = 0; i < w; i++) z[i] = x[i];
                tick(2 * lines);
                break;
              case 1: /* b = scalar * c */
                x = chunk_read(c + off, BUF(0));
                z = chunk_write_begin(dst = b + off, BUF(2));
                for (size_t i = 0; i < w; i++) z[i] = scalar * x[i];
                tick(2 * lines);
                break;
              case 2: /* c = a + b */
                x = chunk_read(a + off, BUF(0));
                y = chunk_read(b + off, BUF(1));
                z = chunk_write_begin(dst = c + off, BUF(2));
                for (size_t i = 0; i < w; i++) z[i] = x[i] + y[i];
                tick(3 * lines);
                break;
              default: /* a = b + scalar * c */
                x = chunk_read(b + off, BUF(0));
                y = chunk_read(c + off, BUF(1));
                z = chunk_write_begin(dst = a + off, BUF(2));
                for (size_t i = 0; i < w; i++) z[i] = x[i] + scalar * y[i];
                tick(3 * lines);
                break;
            }
            chunk_write_end(dst, z);
        }
        kernel_ns[k] = now_ns() - t0;
    }
    uint64_t runtime = now_ns() - start;
    stats_dump();

    /* After one pass: c = 1 + 3, b = 3, a = 3 + 3 * 4. */
    int ok = 1;
    for (size_t off = 0; off < bytes; off += chunk) {
        const double *x = chunk_read(a + off, BUF(0));
        for (size_t i = 0; i < w; i++) ok &= x[i] == 15.0;
        x = chunk_read(b + off, BUF(0));
        for (size_t i = 0; i < w; i++) ok &= x[i] == 3.0;
        x = chunk_read(c + off, BUF(0));
        for (size_t i = 0; i < w; i++) ok &= x[i] == 4.0;
    }
    enclave_exit();

    app_report("stream", ok, runtime);
    for (int k = 0; k < 4; k++) {
        char config[64];
        snprintf(config, sizeof config, "%s/chunk=%zu/interval=%lu/revoke=%d",
                 sw ? "sw" : "native", chunk, (unsigned long)interval,
                 do_revoke);
        result("stream", config, name[k],
               (k < 2 ? 2 : 3) * bytes * 1000.0 / kernel_ns[k]);
    }
    return ok ? 0 : 2;
}
