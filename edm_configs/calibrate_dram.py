"""Peak bandwidth of the memory channel with no CPU or cache in front of it.

  build/X86/gem5.opt --outdir=m5out/dram edm_configs/calibrate_dram.py \\
      RoCoRaBaCh 100 0      # address mapping, read %, crossbar latency (ns)

Read system.ctrl.dram.avgRdBW, avgWrBW and peakBW (MiB of 10^6 B/s) in
m5out/dram/stats.txt.
"""

import sys

import m5
from m5.objects import *

amap, rd, lat = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
system = System(cache_line_size=64, mem_mode="timing")
system.clk_domain = SrcClockDomain(
    clock="1GHz", voltage_domain=VoltageDomain()
)
rng = AddrRange(0, size="1GiB")
system.mem_ranges = [rng]
system.gen = PyTrafficGen()
system.bus = SystemXBar(
    width=64,
    frontend_latency=lat // 2,
    forward_latency=0,
    response_latency=lat // 2,
)
system.system_port = system.bus.cpu_side_ports
system.gen.port = system.bus.cpu_side_ports
system.ctrl = MemCtrl(dram=DDR4_2400_8x8(range=rng, addr_mapping=amap))
system.ctrl.port = system.bus.mem_side_ports
root = Root(full_system=False, system=system)
m5.instantiate()


def trace():
    # 1 ms of 64 B linear requests, offered faster than the channel can take.
    yield system.gen.createLinear(10**9, 0, 1 << 29, 64, 1000, 1000, rd, 0)
    yield system.gen.createExit(0)


system.gen.start(trace())
m5.simulate()
