/*
 * Shared helpers for the three strawman experiments.
 *
 * The workloads use two fixed virtual regions that edm_configs/run.py maps to
 * fixed physical ranges:
 *   SHARED_VA   the range the sharers exchange data through (untrusted).
 *   PRIVATE_VA  enclave memory. With --enclave it lies inside the SGX model's
 *               PRM and may only be touched between sgx_enter and sgx_exit.
 * Compile with -DNO_M5 to run natively on the host as a functional test.
 */

#ifndef EDM_COMMON_H
#define EDM_COMMON_H

#include <emmintrin.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <wmmintrin.h>

#define SHARED_VA   0x200000000UL
#define SHARED_SIZE (256UL << 20)
#define PRIVATE_VA  0x300000000UL
#define PRIVATE_SIZE (16UL << 20)

#define LINE 64

/* ---- gem5 pseudo-ops (x86 magic instruction) ------------------------- */

#ifndef NO_M5
#define M5_OP(func, a0)                                                   \
    ({                                                                    \
        uint64_t ret_;                                                    \
        __asm__ volatile(".byte 0x0F, 0x04; .word " #func                 \
                         : "=a"(ret_)                                     \
                         : "D"((uint64_t)(a0)), "S"((uint64_t)0)          \
                         : "memory", "rcx", "rdx", "r8", "r9", "r10",     \
                           "r11");                                        \
        ret_;                                                             \
    })
static inline uint64_t now_ns(void) { return M5_OP(0x07, 0); }
static inline void stats_reset(void) { M5_OP(0x40, 0); }
static inline void stats_dump(void) { M5_OP(0x41, 0); }
/* The pseudo-op does not serialize the O3 pipeline: without the fence a
 * younger access to enclave memory can be checked before entry takes effect. */
static inline void
sgx_enter_op(uint64_t id)
{
    M5_OP(0x72, id);
    __asm__ volatile("mfence" ::: "memory");
}
static inline void sgx_exit_op(void) { M5_OP(0x73, 0); }
#else
static inline uint64_t
now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000UL + t.tv_nsec;
}
static inline void stats_reset(void) {}
static inline void stats_dump(void) {}
static inline void sgx_enter_op(uint64_t id) { (void)id; }
static inline void sgx_exit_op(void) {}
#endif

static int use_enclave = 0;

static inline void
enclave_enter(void)
{
    if (use_enclave)
        sgx_enter_op(1);
}

static inline void
enclave_exit(void)
{
    if (use_enclave)
        sgx_exit_op();
}

/* ---- arguments, memory, output --------------------------------------- */

static const char *
arg_str(int argc, char **argv, const char *name, const char *def)
{
    for (int i = 1; i + 1 < argc; i++)
        if (!strcmp(argv[i], name))
            return argv[i + 1];
    return def;
}

static uint64_t
arg_u64(int argc, char **argv, const char *name, uint64_t def)
{
    const char *s = arg_str(argc, argv, name, NULL);
    return s ? strtoull(s, NULL, 0) : def;
}

static void
map_regions(void)
{
#ifdef NO_M5
    int flags = MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED;
    if (mmap((void *)SHARED_VA, SHARED_SIZE, PROT_READ | PROT_WRITE, flags,
             -1, 0) == MAP_FAILED ||
        mmap((void *)PRIVATE_VA, PRIVATE_SIZE, PROT_READ | PROT_WRITE, flags,
             -1, 0) == MAP_FAILED) {
        perror("mmap");
        exit(1);
    }
#endif
}

static inline void
flush_range(const void *p, size_t n)
{
    for (size_t i = 0; i < n; i += LINE)
        _mm_clflush((const char *)p + i);
    _mm_mfence();
}

static void
result(const char *exp, const char *config, const char *metric, double value)
{
    printf("RESULT,%s,%s,%s,%.3f\n", exp, config, metric, value);
    fflush(stdout);
}

static inline uint64_t
next_rand(uint64_t *s)
{
    *s ^= *s << 13;
    *s ^= *s >> 7;
    *s ^= *s << 17;
    return *s;
}

/* ---- AES-128 XTS with AES-NI ----------------------------------------- */

typedef struct {
    __m128i enc[11];
    __m128i dec[11];
    __m128i tweak[11];
} xts_key;

#define EXPAND(rk, i, rcon)                                               \
    do {                                                                  \
        __m128i k_ = rk[i - 1];                                           \
        __m128i g_ = _mm_shuffle_epi32(                                   \
            _mm_aeskeygenassist_si128(k_, rcon), 0xff);                   \
        k_ = _mm_xor_si128(k_, _mm_slli_si128(k_, 4));                    \
        k_ = _mm_xor_si128(k_, _mm_slli_si128(k_, 4));                    \
        k_ = _mm_xor_si128(k_, _mm_slli_si128(k_, 4));                    \
        rk[i] = _mm_xor_si128(k_, g_);                                    \
    } while (0)

static void
expand_key(__m128i *rk, __m128i key)
{
    rk[0] = key;
    EXPAND(rk, 1, 0x01); EXPAND(rk, 2, 0x02); EXPAND(rk, 3, 0x04);
    EXPAND(rk, 4, 0x08); EXPAND(rk, 5, 0x10); EXPAND(rk, 6, 0x20);
    EXPAND(rk, 7, 0x40); EXPAND(rk, 8, 0x80); EXPAND(rk, 9, 0x1b);
    EXPAND(rk, 10, 0x36);
}

static void
xts_init(xts_key *k, uint64_t seed)
{
    expand_key(k->enc, _mm_set_epi64x(seed * 0x9e3779b97f4a7c15UL, seed));
    expand_key(k->tweak, _mm_set_epi64x(~seed, seed ^ 0x5a5a5a5aUL));
    k->dec[0] = k->enc[10];
    for (int i = 1; i < 10; i++)
        k->dec[i] = _mm_aesimc_si128(k->enc[10 - i]);
    k->dec[10] = k->enc[0];
}

static inline __m128i
aes_block(const __m128i *rk, __m128i b, int decrypt)
{
    b = _mm_xor_si128(b, rk[0]);
    for (int i = 1; i < 10; i++)
        b = decrypt ? _mm_aesdec_si128(b, rk[i]) : _mm_aesenc_si128(b, rk[i]);
    return decrypt ? _mm_aesdeclast_si128(b, rk[10])
                   : _mm_aesenclast_si128(b, rk[10]);
}

/* Encrypt or decrypt one data unit (len a multiple of 16). The data unit
 * number is its position in the shared range, the same for every sharer. */
static void
xts_crypt(const xts_key *k, void *dst, const void *src, size_t len,
          uint64_t unit, int decrypt)
{
    __m128i t = aes_block(k->tweak, _mm_set_epi64x(0, unit), 0);
    uint64_t tw[2];
    _mm_storeu_si128((__m128i *)tw, t);

    for (size_t i = 0; i < len; i += 16) {
        t = _mm_set_epi64x(tw[1], tw[0]);
        __m128i b = _mm_loadu_si128((const __m128i *)((const char *)src + i));
        b = aes_block(decrypt ? k->dec : k->enc, _mm_xor_si128(b, t), decrypt);
        _mm_storeu_si128((__m128i *)((char *)dst + i), _mm_xor_si128(b, t));

        uint64_t carry = tw[1] >> 63;
        tw[1] = (tw[1] << 1) | (tw[0] >> 63);
        tw[0] = (tw[0] << 1) ^ (carry * 0x87);
    }
}

#endif
