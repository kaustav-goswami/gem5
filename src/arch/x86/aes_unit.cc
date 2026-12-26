#include "arch/x86/aes_unit.hh"

#include <memory>

#include "arch/x86/aes_core.hh"
#include "arch/x86/faults.hh"
#include "arch/x86/isa.hh"
#include "cpu/thread_context.hh"

namespace gem5
{
namespace X86ISA
{

AESUnit::AESUnit(const Params &p) : SimObject(p), stats(this)
{}

AESUnit::AESStats::AESStats(statistics::Group *parent)
    : statistics::Group(parent),
      ADD_STAT(encryptMicroops, statistics::units::Count::get(),
               "AES encryption round micro-ops executed"),
      ADD_STAT(decryptMicroops, statistics::units::Count::get(),
               "AES decryption round micro-ops executed"),
      ADD_STAT(keyMicroops, statistics::units::Count::get(),
               "AESIMC and AESKEYGENASSIST micro-ops executed")
{}

uint64_t
AESUnit::round(uint64_t lo, uint64_t hi, bool decrypt, bool last, bool high)
{
    if (decrypt)
        stats.decryptMicroops++;
    else
        stats.encryptMicroops++;
    return aes_core::roundHalf(lo, hi, decrypt, last, high);
}

uint64_t
AESUnit::invMixColumns(uint64_t half)
{
    stats.keyMicroops++;
    return aes_core::imcHalf(half);
}

uint64_t
AESUnit::keygenAssist(uint64_t half, uint8_t rcon)
{
    stats.keyMicroops++;
    return aes_core::keygenHalf(half, rcon);
}

namespace
{

AESUnit *
unitOf(ThreadContext *tc)
{
    return static_cast<ISA *>(tc->getIsaPtr())->aesUnit();
}

} // anonymous namespace

Fault
aesRoundMicroop(ThreadContext *tc, uint64_t lo, uint64_t hi, uint16_t ext,
                uint64_t &out)
{
    AESUnit *unit = unitOf(tc);
    if (!unit)
        return std::make_shared<InvalidOpcode>();
    out = unit->round(lo, hi, ext & 1, ext & 2, ext & 4);
    return NoFault;
}

Fault
aesImcMicroop(ThreadContext *tc, uint64_t half, uint64_t &out)
{
    AESUnit *unit = unitOf(tc);
    if (!unit)
        return std::make_shared<InvalidOpcode>();
    out = unit->invMixColumns(half);
    return NoFault;
}

Fault
aesKeygenMicroop(ThreadContext *tc, uint64_t half, uint8_t rcon, uint64_t &out)
{
    AESUnit *unit = unitOf(tc);
    if (!unit)
        return std::make_shared<InvalidOpcode>();
    out = unit->keygenAssist(half, rcon);
    return NoFault;
}

} // namespace X86ISA
} // namespace gem5
