#include "mem/tdx_mem_engine.hh"

#include "mem/packet.hh"
#include "sim/system.hh"

namespace gem5
{

TdxMemEngine::TdxMemEngine(const TdxMemEngineParams &p)
    : MemDelay(p),
      system(p.system),
      readLatency(p.read_latency),
      stats(this)
{
}

Tick
TdxMemEngine::delayReq(PacketPtr pkt)
{
    // Writes are only counted: delaying them here could let a later read of
    // the same line overtake the write on its way to the controller.
    if (pkt->isWrite() && system->isTdxPrivate(pkt->getAddr()))
        stats.privateWrites++;
    return 0;
}

Tick
TdxMemEngine::delayResp(PacketPtr pkt)
{
    if (!pkt->isRead() || !system->tdxEnabled())
        return 0;
    if (!system->isTdxPrivate(pkt->getAddr())) {
        stats.sharedReads++;
        return 0;
    }
    stats.privateReads++;
    stats.addedTicks += readLatency;
    return readLatency;
}

TdxMemEngine::EngineStats::EngineStats(statistics::Group *parent)
    : statistics::Group(parent),
      ADD_STAT(privateReads, statistics::units::Count::get(),
               "Reads of TD-private memory"),
      ADD_STAT(sharedReads, statistics::units::Count::get(),
               "Reads of shared memory"),
      ADD_STAT(privateWrites, statistics::units::Count::get(),
               "Writes to TD-private memory"),
      ADD_STAT(addedTicks, statistics::units::Tick::get(),
               "Total read latency added")
{
}

} // namespace gem5
