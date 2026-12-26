/*
 * What the STREAM and GUPS ports share: chunked access to a shared range that
 * is either plaintext (native) or software-encrypted (sw), the periodic
 * deviation check, and a one-off revocation.
 *
 * Single application thread. The second core runs the revoker (--revoke 1).
 */
#ifndef EDM_APP_H
#define EDM_APP_H

#include <pthread.h>

#include "edm_common.h"

typedef struct {
    uint64_t digest[4];
    uint64_t pad[4];
} record_t;

/* Sharer records sit at the start of the shared range, data 1 MiB in. */
#define records ((record_t *)SHARED_VA)
#define DATA ((uint8_t *)(SHARED_VA + (1 << 20)))
#define DATA_MAX (SHARED_SIZE - (1 << 20))

/* Three chunk-sized private buffers for the app, one for the revoker. */
#define BUF(i) ((void *)(PRIVATE_VA + (i) * 4096UL))

static int sw, trap, do_revoke;
static size_t chunk, data_bytes;
static xts_key keys[2], mac_key;
static int cur_key;

/* ---- chunk access ----------------------------------------------------- */

static inline const void *
chunk_read(size_t off, void *buf)
{
    if (!sw)
        return DATA + off;
    xts_crypt(&keys[cur_key], buf, DATA + off, chunk, off / chunk, 1);
    return buf;
}

static inline void *
chunk_write_begin(size_t off, void *buf)
{
    return sw ? buf : (void *)(DATA + off);
}

static inline void
chunk_write_end(size_t off, const void *buf)
{
    if (sw)
        xts_crypt(&keys[cur_key], DATA + off, buf, chunk, off / chunk, 0);
}

/* ---- deviation check --------------------------------------------------- */

static uint64_t interval, since_check, nrecords;
static uint64_t checks, check_ns, mismatches, changed_at, detected_at;
static uint8_t descriptor[256];

static void
digest_descriptor(uint64_t out[4])
{
    __m128i a = _mm_setzero_si128(), b = _mm_set1_epi8(1);
    for (size_t i = 0; i < sizeof descriptor; i += 16) {
        __m128i m = _mm_loadu_si128((const __m128i *)(descriptor + i));
        a = aes_block(mac_key.enc, _mm_xor_si128(a, m), 0);
        b = aes_block(mac_key.tweak, _mm_xor_si128(b, m), 0);
    }
    _mm_storeu_si128((__m128i *)out, a);
    _mm_storeu_si128((__m128i *)(out + 2), b);
}

static void
check(void)
{
    if (trap)
        enclave_exit();
    uint64_t t0 = now_ns(), local[4];
    digest_descriptor(local);
    for (uint64_t r = 0; r < nrecords; r++) {
        _mm_clflush(&records[r]);
        _mm_mfence();
        volatile uint64_t *d = records[r].digest;
        if ((d[0] ^ local[0]) | (d[1] ^ local[1]) | (d[2] ^ local[2]) |
            (d[3] ^ local[3])) {
            mismatches++;
            if (!detected_at)
                detected_at = now_ns();
        }
    }
    checks++;
    check_ns += now_ns() - t0;
    if (trap)
        enclave_enter();
}

/* Call with the number of data accesses just made. */
static inline void
tick(uint64_t n)
{
    if (!interval)
        return;
    since_check += n;
    while (since_check >= interval) {
        since_check -= interval;
        check();
    }
}

/* ---- midpoint events --------------------------------------------------- */

static int revoke_request, revoke_done;
static uint64_t revoke_ns, stall_ns;
static pthread_t revoker_thread;

static void *
revoker(void *arg)
{
    (void)arg;
    enclave_enter();
    while (!__atomic_load_n(&revoke_request, __ATOMIC_SEQ_CST))
        _mm_pause();
    uint64_t t0 = now_ns();
    xts_init(&keys[cur_key ^ 1], 2);
    for (size_t off = 0; off < data_bytes; off += chunk) {
        xts_crypt(&keys[cur_key], BUF(3), DATA + off, chunk, off / chunk, 1);
        xts_crypt(&keys[cur_key ^ 1], DATA + off, BUF(3), chunk, off / chunk,
                  0);
        /* One fence after the loop: fencing per chunk would serialize the
         * write-backs and measure latency, not bandwidth. */
        for (size_t i = 0; i < chunk; i += LINE)
            _mm_clflush(DATA + off + i);
    }
    _mm_mfence();
    cur_key ^= 1;
    revoke_ns = now_ns() - t0;
    __atomic_store_n(&revoke_done, 1, __ATOMIC_SEQ_CST);
    enclave_exit();
    return NULL;
}

/* Halfway through the run: change one sharer's record, and/or revoke. */
static void
midpoint(void)
{
    if (interval && nrecords) {
        records[nrecords - 1].digest[0] ^= 1;
        _mm_mfence();
        changed_at = now_ns();
    }
    if (do_revoke) {
        uint64_t t0 = now_ns();
        __atomic_store_n(&revoke_request, 1, __ATOMIC_SEQ_CST);
        while (!__atomic_load_n(&revoke_done, __ATOMIC_SEQ_CST))
            _mm_pause();
        stall_ns = now_ns() - t0;
    }
}

/* ---- setup and report -------------------------------------------------- */

static void
app_setup(int argc, char **argv, size_t bytes)
{
    sw = !strcmp(arg_str(argc, argv, "--mode", "native"), "sw");
    chunk = arg_u64(argc, argv, "--chunk", 64);
    interval = arg_u64(argc, argv, "--interval", 0);
    nrecords = arg_u64(argc, argv, "--records", 2);
    trap = arg_u64(argc, argv, "--trap", 0);
    do_revoke = arg_u64(argc, argv, "--revoke", 0);
    use_enclave = arg_u64(argc, argv, "--enclave", 0);
    data_bytes = bytes;

    if (chunk < LINE || chunk > 4096 || (chunk & (chunk - 1)) ||
        bytes % chunk || bytes > DATA_MAX || nrecords > 1024 ||
        (do_revoke && !sw)) {
        fprintf(stderr, "bad arguments\n");
        exit(1);
    }
    map_regions();
    if (sw)
        xts_init(&keys[0], 42);
    if (interval) {
        xts_init(&mac_key, 7);
        for (size_t i = 0; i < sizeof descriptor; i++)
            descriptor[i] = i * 31;
        uint64_t expected[4];
        digest_descriptor(expected);
        for (uint64_t r = 0; r < nrecords; r++)
            memcpy(records[r].digest, expected, sizeof expected);
        flush_range(records, nrecords * sizeof(record_t));
    }
    if (do_revoke && pthread_create(&revoker_thread, NULL, revoker, NULL)) {
        perror("pthread_create");
        exit(1);
    }
}

static void
app_report(const char *app, int ok, uint64_t runtime_ns)
{
    char config[96];
    snprintf(config, sizeof config,
             "%s/chunk=%zu/bytes=%zu/interval=%lu/records=%lu/trap=%d/revoke=%d",
             sw ? "sw" : "native", chunk, data_bytes, (unsigned long)interval,
             (unsigned long)nrecords, trap, do_revoke);
    result(app, config, "runtime_ns", runtime_ns);
    result(app, config, "verify_ok", ok);
    if (interval) {
        result(app, config, "checks", checks);
        if (checks)
            result(app, config, "ns_per_check", (double)check_ns / checks);
        if (detected_at && detected_at >= changed_at)
            result(app, config, "detect_delay_ns", detected_at - changed_at);
    }
    if (do_revoke) {
        pthread_join(revoker_thread, NULL);
        result(app, config, "revoke_ns", revoke_ns);
        result(app, config, "stall_ns", stall_ns);
    }
}

#endif
