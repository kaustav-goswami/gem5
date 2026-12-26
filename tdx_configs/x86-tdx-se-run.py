"""Run a static x86 binary in SE mode, as an ordinary process or in a TD.

  build/X86/gem5.opt --outdir=m5out/td tdx_configs/x86-tdx-se-run.py \\
      --tdx --binary tdx_configs/workloads/tdx_bench -- seqread 16
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tdx_configs.common import (
    add_tdx_args,
    apply_tdx,
)
from tdx_configs.memory.tdx_memory import TdxMemory
from tdx_configs.processors.tdx_processor import TdxProcessor

from gem5.components.boards.simple_board import SimpleBoard
from gem5.components.cachehierarchies.classic.private_l1_shared_l2_cache_hierarchy import (
    PrivateL1SharedL2CacheHierarchy,
)
from gem5.components.processors.cpu_types import CPUTypes
from gem5.resources.resource import BinaryResource
from gem5.simulate.simulator import Simulator

CPU_TYPES = {"timing": CPUTypes.TIMING, "o3": CPUTypes.O3,
             "minor": CPUTypes.MINOR, "atomic": CPUTypes.ATOMIC}

argv = sys.argv[1:]
split = argv.index("--") if "--" in argv else len(argv)

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--binary", required=True)
parser.add_argument("--cpu", choices=CPU_TYPES, default="o3")
parser.add_argument("--cores", type=int, default=1)
parser.add_argument("--channels", type=int, default=1)
parser.add_argument("--mem-size", default="3GiB")
parser.add_argument("--l2-size", default="2MiB")
add_tdx_args(parser)
args = parser.parse_args(argv[:split])

board = SimpleBoard(
    clk_freq="3GHz",
    processor=TdxProcessor(CPU_TYPES[args.cpu], args.cores),
    memory=TdxMemory(args.mem_latency, args.mem_size, args.channels),
    cache_hierarchy=PrivateL1SharedL2CacheHierarchy(
        l1d_size="32KiB", l1i_size="32KiB", l2_size=args.l2_size
    ),
)
apply_tdx(board, args)
board.set_se_binary_workload(
    BinaryResource(local_path=args.binary),
    arguments=argv[split + 1 :],
    exit_on_work_items=False,
)

print(f"[TDX] {'trust domain' if args.tdx else 'baseline'}")
simulator = Simulator(board=board)
simulator.run()
print(f"[TDX] exit @ tick {simulator.get_current_tick()}: "
      f"{simulator.get_last_exit_event_cause()}")
