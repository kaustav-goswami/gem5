/*
 * A pluggable AES unit. When an X86ISA object has one, AESENC, AESENCLAST,
 * AESDEC, AESDECLAST, AESIMC and AESKEYGENASSIST execute and CPUID reports
 * AES. When it does not, those instructions raise #UD.
 */

#ifndef __ARCH_X86_AES_UNIT_HH__
#define __ARCH_X86_AES_UNIT_HH__

#include <cstdint>

#include "base/statistics.hh"
#include "base/types.hh"
#include "params/X86AESUnit.hh"
#include "sim/faults.hh"
#include "sim/sim_object.hh"

namespace gem5
{

class ThreadContext;

namespace X86ISA
{

class AESUnit : public SimObject
{
  public:
    PARAMS(X86AESUnit);
    AESUnit(const Params &p);

    uint64_t round(uint64_t lo, uint64_t hi, bool decrypt, bool last,
                   bool high);
    uint64_t invMixColumns(uint64_t half);
    uint64_t keygenAssist(uint64_t half, uint8_t rcon);

  private:
    struct AESStats : public statistics::Group
    {
        AESStats(statistics::Group *parent);

        // These count executed micro-ops, so an out-of-order CPU also
        // includes the ones it later squashes.
        statistics::Scalar encryptMicroops;
        statistics::Scalar decryptMicroops;
        statistics::Scalar keyMicroops;
    } stats;
};

/**
 * Entry points for the micro-ops. Each returns InvalidOpcode when the thread's
 * ISA has no AES unit. Bit 0 of ext selects decryption, bit 1 the last round
 * and bit 2 the upper half.
 */
Fault aesRoundMicroop(ThreadContext *tc, uint64_t lo, uint64_t hi,
                      uint16_t ext, uint64_t &out);
Fault aesImcMicroop(ThreadContext *tc, uint64_t half, uint64_t &out);
Fault aesKeygenMicroop(ThreadContext *tc, uint64_t half, uint8_t rcon,
                       uint64_t &out);

} // namespace X86ISA
} // namespace gem5

#endif // __ARCH_X86_AES_UNIT_HH__
