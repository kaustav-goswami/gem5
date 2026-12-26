"""Boot Linux, as an ordinary VM-like machine or as a trust domain.

Default: the whole machine is one TD (--tdx) or not (baseline).
--lifecycle: only threads between m5_tdx_enter and m5_tdx_exit are in the TD,
and only the reserved range is private (used by tdx_guest_test).
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tdx_configs.boards.x86_tdx_board import X86TdxBoard
from tdx_configs.cachehierarchies.tdx_cache_hierarchy import TdxCacheHierarchy
from tdx_configs.common import (
    add_tdx_args,
    apply_tdx,
)
from tdx_configs.memory.tdx_memory import TdxMemory
from tdx_configs.processors.tdx_processor import TdxProcessor

from m5.util.convert import toMemorySize

from gem5.components.processors.cpu_types import CPUTypes
from gem5.resources.resource import (
    DiskImageResource,
    KernelResource,
)
from gem5.simulate.simulator import Simulator

DEFAULT_KERNEL = "/home/kaustavg/kernel/x86/linux-6.9.9/vmlinux"
DEFAULT_DISK = (
    "/home/kaustavg/projects/kg-resources-2/src/shared-memcached/"
    "x86-disk-image-24-04/x86-ubuntu"
)
CPU_TYPES = {"timing": CPUTypes.TIMING, "o3": CPUTypes.O3,
             "minor": CPUTypes.MINOR, "atomic": CPUTypes.ATOMIC}

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--cpu", choices=CPU_TYPES, default="timing")
parser.add_argument("--cores", type=int, default=2)
parser.add_argument("--mem-size", default="3GiB")
parser.add_argument("--lifecycle", action="store_true")
parser.add_argument("--private-base", type=lambda v: int(v, 0),
                    default=0x80000000)
parser.add_argument("--private-size", default="128MiB")
parser.add_argument("--kernel", default=DEFAULT_KERNEL)
parser.add_argument("--disk", default=DEFAULT_DISK)
add_tdx_args(parser)
args = parser.parse_args()

private = None
if args.lifecycle:
    private = (args.private_base,
               args.private_base + toMemorySize(args.private_size))

board = X86TdxBoard(
    clk_freq="3GHz",
    processor=TdxProcessor(CPU_TYPES[args.cpu], args.cores),
    memory=TdxMemory(args.mem_latency, args.mem_size, num_channels=2),
    cache_hierarchy=TdxCacheHierarchy(),
    reserved_range=private,
)
apply_tdx(board, args, private)
board.set_kernel_disk_workload(
    kernel=KernelResource(local_path=args.kernel),
    disk_image=DiskImageResource(local_path=args.disk, root_partition="1"),
)

print(f"[TDX] {'trust domain' if args.tdx else 'baseline'}; serial output: "
      "m5out/board.pc.com_1.device")
simulator = Simulator(board=board)
simulator.run()
print(f"[TDX] exit @ tick {simulator.get_current_tick()}: "
      f"{simulator.get_last_exit_event_cause()}")
