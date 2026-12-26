// Host check of src/arch/x86/aes_core.hh against the CPU's own AES-NI, using
// the same micro-op sequence as the gem5 macro-ops. Needs no gem5 build.
//   g++ -O2 -maes -I src edm_configs/tests/test_aes_core.cc -o /tmp/t && /tmp/t
#include <wmmintrin.h>

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>

#include "arch/x86/aes_core.hh"

using namespace gem5::X86ISA::aes_core;

struct U128 { uint64_t lo, hi; };

static __m128i vec(U128 v) { return _mm_set_epi64x(v.hi, v.lo); }

static void
expect(__m128i hw, U128 sw, const char *what)
{
    U128 h;
    std::memcpy(&h, &hw, 16);
    if (h.lo != sw.lo || h.hi != sw.hi) {
        std::printf("FAIL %s\n", what);
        std::exit(1);
    }
}

static U128
model(U128 s, U128 k, bool dec, bool last)
{
    return {roundHalf(s.lo, s.hi, dec, last, false) ^ k.lo,
            roundHalf(s.lo, s.hi, dec, last, true) ^ k.hi};
}

template <int rcon>
static void
keygen(U128 s)
{
    expect(_mm_aeskeygenassist_si128(vec(s), rcon),
           {keygenHalf(s.lo, rcon), keygenHalf(s.hi, rcon)}, "keygen");
}

int
main()
{
    std::mt19937_64 rng(1);
    for (int i = 0; i < 20000; i++) {
        U128 s{rng(), rng()}, k{rng(), rng()};
        expect(_mm_aesenc_si128(vec(s), vec(k)),
               model(s, k, false, false), "aesenc");
        expect(_mm_aesenclast_si128(vec(s), vec(k)),
               model(s, k, false, true), "aesenclast");
        expect(_mm_aesdec_si128(vec(s), vec(k)),
               model(s, k, true, false), "aesdec");
        expect(_mm_aesdeclast_si128(vec(s), vec(k)),
               model(s, k, true, true), "aesdeclast");
        expect(_mm_aesimc_si128(vec(s)),
               {imcHalf(s.lo), imcHalf(s.hi)}, "aesimc");
        keygen<0x01>(s);
        keygen<0x36>(s);
        keygen<0x80>(s);
    }
    std::puts("PASS: aes_core matches AES-NI on 20000 random inputs");
    return 0;
}
