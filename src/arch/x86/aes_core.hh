/*
 * AES round functions on the two 64-bit halves of an XMM register.
 *
 * This header has no gem5 dependencies so that it can be checked on the host
 * against real AES-NI (see edm_configs/tests/test_aes_core.cc).
 */

#ifndef __ARCH_X86_AES_CORE_HH__
#define __ARCH_X86_AES_CORE_HH__

#include <array>
#include <cstdint>

namespace gem5
{
namespace X86ISA
{
namespace aes_core
{

inline uint8_t
xtime(uint8_t a)
{
    return (a << 1) ^ ((a & 0x80) ? 0x1b : 0);
}

/** Multiplication in GF(2^8) with the AES polynomial. */
inline uint8_t
gmul(uint8_t a, uint8_t b)
{
    uint8_t p = 0;
    for (int i = 0; i < 8; i++) {
        if (b & 1)
            p ^= a;
        a = xtime(a);
        b >>= 1;
    }
    return p;
}

struct Tables
{
    std::array<uint8_t, 256> sbox;
    std::array<uint8_t, 256> inv;

    Tables()
    {
        for (int x = 0; x < 256; x++) {
            // x^254 is the multiplicative inverse (and maps 0 to 0).
            uint8_t r = 1;
            for (int i = 0; i < 254; i++)
                r = gmul(r, x);
            uint8_t s = r;
            for (int i = 1; i <= 4; i++)
                s ^= static_cast<uint8_t>((r << i) | (r >> (8 - i)));
            sbox[x] = s ^ 0x63;
            inv[sbox[x]] = x;
        }
    }
};

inline const Tables &
tables()
{
    static const Tables t;
    return t;
}

/** MixColumns (or its inverse) on one column held in a 32-bit word. */
inline uint32_t
mixColumn(uint32_t col, bool inverse)
{
    static const uint8_t fwd[4] = {2, 3, 1, 1};
    static const uint8_t bwd[4] = {14, 11, 13, 9};
    const uint8_t *m = inverse ? bwd : fwd;

    uint32_t out = 0;
    for (int row = 0; row < 4; row++) {
        uint8_t b = 0;
        for (int k = 0; k < 4; k++)
            b ^= gmul((col >> (8 * k)) & 0xff, m[(k - row + 4) % 4]);
        out |= static_cast<uint32_t>(b) << (8 * row);
    }
    return out;
}

/**
 * One half of an AES round without AddRoundKey, which the macro-op performs
 * with an ordinary XOR.
 *
 * @param lo, hi  The 128-bit state.
 * @param decrypt Inverse round (AESDEC, AESDECLAST).
 * @param last    Final round, no MixColumns.
 * @param high    Return columns 2-3 instead of columns 0-1.
 */
inline uint64_t
roundHalf(uint64_t lo, uint64_t hi, bool decrypt, bool last, bool high)
{
    const auto &table = decrypt ? tables().inv : tables().sbox;
    uint64_t out = 0;

    for (int i = 0; i < 2; i++) {
        const int c = i + (high ? 2 : 0);
        uint32_t col = 0;
        for (int r = 0; r < 4; r++) {
            // ShiftRows rotates row r left by r; the inverse rotates right.
            const int from = (decrypt ? c - r + 4 : c + r) % 4;
            const uint64_t half = from < 2 ? lo : hi;
            const uint8_t byte = half >> (8 * ((from % 2) * 4 + r));
            col |= static_cast<uint32_t>(table[byte]) << (8 * r);
        }
        if (!last)
            col = mixColumn(col, decrypt);
        out |= static_cast<uint64_t>(col) << (32 * i);
    }
    return out;
}

/** AESIMC on one half: InvMixColumns of both columns. */
inline uint64_t
imcHalf(uint64_t half)
{
    return mixColumn(half, true) |
        (static_cast<uint64_t>(mixColumn(half >> 32, true)) << 32);
}

/**
 * AESKEYGENASSIST on one half: each result half depends only on the upper
 * 32 bits of the matching source half.
 */
inline uint64_t
keygenHalf(uint64_t half, uint8_t rcon)
{
    const uint32_t x = half >> 32;
    uint32_t sub = 0;
    for (int i = 0; i < 4; i++) {
        sub |= static_cast<uint32_t>(tables().sbox[(x >> (8 * i)) & 0xff])
            << (8 * i);
    }
    const uint32_t rot = ((sub >> 8) | (sub << 24)) ^ rcon;
    return sub | (static_cast<uint64_t>(rot) << 32);
}

} // namespace aes_core
} // namespace X86ISA
} // namespace gem5

#endif // __ARCH_X86_AES_CORE_HH__
