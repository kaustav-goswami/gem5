"""SE-mode system for the EDM strawman experiments.

Two O3 cores with private L1s and a shared L2, one memory behind a system
crossbar that adds the CXL latency. There is no separate remote memory.

  build/X86/gem5.opt edm_configs/run.py \
      --binary edm_configs/workloads/exp_swenc -- --mode sw --chunk 64

Arguments after "--" go to the workload.
"""

import argparse
import os
import shutil
import sys

import m5
from m5.objects import *
from m5.util import convert

# Fixed virtual regions, matching workloads/edm_common.h.
SHARED_VA, SHARED_SIZE = 0x200000000, 256 << 20
PRIVATE_VA, PRIVATE_SIZE = 0x300000000, 16 << 20

# Physical layout: memory the SE allocator uses, then the reserved regions.
GENERAL_SIZE = 1 << 30
SHARED_PA = GENERAL_SIZE
PRIVATE_PA = SHARED_PA + SHARED_SIZE  # the SGX PRM when --enclave is set

parser = argparse.ArgumentParser()
parser.add_argument("--binary", required=True)
parser.add_argument("--cpu", choices=["o3", "timing"], default="o3")
parser.add_argument("--num-cpus", type=int, default=2)
parser.add_argument(
    "--cxl-latency-ns",
    type=float,
    default=250.0,
    help="round trip added at the crossbar, half each way",
)
parser.add_argument("--clock", default="3GHz")
parser.add_argument("--l1-size", default="32KiB")
parser.add_argument("--l2-size", default="1MiB")
parser.add_argument(
    "--prefetch",
    action=argparse.BooleanOptionalAction,
    default=True,
    help="stride prefetchers at L1D and L2",
)
parser.add_argument(
    "--aes",
    action=argparse.BooleanOptionalAction,
    default=True,
    help="plug in the X86AESUnit",
)
parser.add_argument("--aes-latency", type=int, default=3)
parser.add_argument("--aes-count", type=int, default=2)
parser.add_argument(
    "--enclave",
    action="store_true",
    help="put private memory in the SGX model's PRM",
)

argv = sys.argv[1:]
split = argv.index("--") if "--" in argv else len(argv)
args = parser.parse_args(argv[:split])
workload_args = argv[split + 1 :]


class L1Cache(Cache):
    assoc = 8
    tag_latency = 2
    data_latency = 2
    response_latency = 2
    mshrs = 32
    tgts_per_mshr = 20


class L2Cache(Cache):
    assoc = 16
    tag_latency = 10
    data_latency = 10
    response_latency = 5
    mshrs = 64
    tgts_per_mshr = 12


def size_core(cpu):
    """Load, store and window sizes of a recent server core (gem5's defaults
    are smaller, and the 32-entry load queue alone capped bandwidth)."""
    cpu.LQEntries = 72
    cpu.SQEntries = 56
    cpu.numROBEntries = 224
    cpu.numPhysIntRegs = 256
    cpu.numPhysFloatRegs = 256
    for iq in cpu.instQueues:
        iq.numEntries = 97


def dram(addr_range, **kwargs):
    """One 64-bit DDR4-2400 channel, 19.2 GB/s peak. Consecutive lines go to
    different banks: gem5's default mapping keeps them in one bank, which caps
    a sequential stream at about 72% of peak."""
    return DDR4_2400_8x8(range=addr_range, addr_mapping="RoCoRaBaCh", **kwargs)


def plug_aes(cpu):
    """Attach an AES unit to the core's ISA and give O3 a matching FU."""
    for isa in cpu.isa:
        isa.aes_unit = X86AESUnit(
            op_latency=args.aes_latency, count=args.aes_count
        )
    if args.cpu != "o3":
        return
    for iq in cpu.instQueues:
        # Build every unit afresh: gem5 only adopts a list of SimObjects if
        # none of them already has a parent.
        units = []
        for fu in DefaultFUPool().FUList:
            # AES comes off the generic SIMD unit, so that only the AES
            # unit's latency and count apply.
            ops = [
                OpDesc(
                    opClass=str(op.opClass),
                    opLat=int(op.opLat),
                    pipelined=bool(op.pipelined),
                )
                for op in fu.opList
                if str(op.opClass) != "SimdAes"
            ]
            units.append(FUDesc(opList=ops, count=int(fu.count)))
        units.append(
            FUDesc(
                opList=[OpDesc(opClass="SimdAes", opLat=args.aes_latency)],
                count=args.aes_count,
            )
        )
        iq.fuPool = FUPool(FUList=units)


system = System()
system.clk_domain = SrcClockDomain(
    clock=args.clock, voltage_domain=VoltageDomain()
)
system.mem_mode = "timing"
system.cache_line_size = 64

general = AddrRange(0, size=GENERAL_SIZE)
reserved = AddrRange(SHARED_PA, size=SHARED_SIZE + PRIVATE_SIZE)
system.mem_ranges = [general, reserved]

if args.enclave:
    if not hasattr(System, "prm_start"):
        m5.fatal("--enclave needs a gem5 built with the SGX model")
    system.prm_start = PRIVATE_PA
    system.prm_end = PRIVATE_PA + PRIVATE_SIZE

# The crossbar runs at 1 GHz so that its latencies are in nanoseconds. It is
# pipelined: the latency delays each packet without blocking the next one.
half = int(round(args.cxl_latency_ns / 2))
system.xbar_clk = SrcClockDomain(clock="1GHz", voltage_domain=VoltageDomain())
system.membus = SystemXBar(
    clk_domain=system.xbar_clk,
    frontend_latency=half,
    forward_latency=0,
    response_latency=half,
    width=64,
)
system.system_port = system.membus.cpu_side_ports

cpu_class = {"o3": X86O3CPU, "timing": X86TimingSimpleCPU}[args.cpu]
system.cpu = [cpu_class(cpu_id=i) for i in range(args.num_cpus)]
system.l2bus = L2XBar()
system.l2 = L2Cache(size=args.l2_size)
if args.prefetch:
    system.l2.prefetcher = StridePrefetcher(
        degree=16, prefetch_on_access=True, queue_size=64
    )
system.l2.cpu_side = system.l2bus.mem_side_ports
system.l2.mem_side = system.membus.cpu_side_ports

# The guest sees its own path (on the stack and through /proc/self/exe), and the
# length of that path shifts its memory layout and so its timing. Run a copy
# from a fixed-length path so results do not depend on where the checkout is.
stage = f"/tmp/edm-gem5-{os.getuid():010d}"
os.makedirs(stage, mode=0o700, exist_ok=True)
staged = os.path.join(stage, os.path.basename(args.binary))
shutil.copy2(args.binary, f"{staged}.{os.getpid()}")
os.replace(f"{staged}.{os.getpid()}", staged)

process = Process(
    executable=staged,
    cmd=[os.path.basename(args.binary)] + workload_args,
)
if args.enclave:
    process.cmd = list(process.cmd) + ["--enclave", "1"]
system.workload = SEWorkload.init_compatible(staged)

for cpu in system.cpu:
    cpu.icache = L1Cache(size=args.l1_size)
    cpu.dcache = L1Cache(size=args.l1_size)
    cpu.icache_port = cpu.icache.cpu_side
    cpu.dcache_port = cpu.dcache.cpu_side
    cpu.icache.mem_side = system.l2bus.cpu_side_ports
    cpu.dcache.mem_side = system.l2bus.cpu_side_ports
    # Page walkers go through the L2.
    cpu.mmu.itb.walker.port = system.l2bus.cpu_side_ports
    cpu.mmu.dtb.walker.port = system.l2bus.cpu_side_ports
    if args.prefetch:
        cpu.dcache.prefetcher = StridePrefetcher(
            degree=16, prefetch_on_access=True
        )
    if args.cpu == "o3":
        size_core(cpu)
    cpu.createInterruptController()
    cpu.interrupts[0].pio = system.membus.mem_side_ports
    cpu.interrupts[0].int_requestor = system.membus.cpu_side_ports
    cpu.interrupts[0].int_responder = system.membus.mem_side_ports
    cpu.workload = process
    cpu.createThreads()
    if args.aes:
        plug_aes(cpu)

# conf_table_reported=False keeps the SE page allocator out of the reserved
# regions; they are mapped explicitly below.
system.mem_ctrl = MemCtrl(dram=dram(general))
system.reserved_ctrl = MemCtrl(dram=dram(reserved, conf_table_reported=False))
system.mem_ctrl.port = system.membus.mem_side_ports
system.reserved_ctrl.port = system.membus.mem_side_ports

root = Root(full_system=False, system=system)
m5.instantiate()

process.map(SHARED_VA, SHARED_PA, SHARED_SIZE, True)
process.map(PRIVATE_VA, PRIVATE_PA, PRIVATE_SIZE, True)

event = m5.simulate()
print(f"Exit @ tick {m5.curTick()}: {event.getCause()}")
if event.getCause() != "exiting with last active thread context":
    sys.exit(1)
sys.exit(event.getCode())
