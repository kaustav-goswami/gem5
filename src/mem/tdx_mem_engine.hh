#ifndef __MEM_TDX_MEM_ENGINE_HH__
#define __MEM_TDX_MEM_ENGINE_HH__

#include "base/statistics.hh"
#include "mem/mem_delay.hh"
#include "params/TdxMemEngine.hh"

namespace gem5
{

class System;

/**
 * Intel TDX model: adds the latency of memory decryption and integrity
 * checking to reads of TD-private memory. It has unlimited throughput, as a
 * pipelined engine would.
 */
class TdxMemEngine : public MemDelay
{
  public:
    TdxMemEngine(const TdxMemEngineParams &p);

  protected:
    Tick delayReq(PacketPtr pkt) override;
    Tick delayResp(PacketPtr pkt) override;

  private:
    System *const system;
    const Tick readLatency;

    struct EngineStats : public statistics::Group
    {
        EngineStats(statistics::Group *parent);

        statistics::Scalar privateReads;
        statistics::Scalar sharedReads;
        statistics::Scalar privateWrites;
        statistics::Scalar addedTicks;
    } stats;
};

} // namespace gem5

#endif // __MEM_TDX_MEM_ENGINE_HH__
