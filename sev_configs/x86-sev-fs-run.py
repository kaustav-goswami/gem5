"""Boot Ubuntu on the AMD SEV/SEV-ES/SEV-SNP stdlib board."""

import argparse
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from sev_configs.boards.x86_sev_board import X86SevBoard
from sev_configs.cachehierarchies.sev_cache_hierarchy import SevCacheHierarchy
from sev_configs.memory.sev_memory import SevMemory
from sev_configs.processors.sev_processor import SevProcessor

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

CPU_TYPES = {
    "atomic": CPUTypes.ATOMIC,
    "timing": CPUTypes.TIMING,
    "minor": CPUTypes.MINOR,
    "o3": CPUTypes.O3,
}


def parse_args():
    parser = argparse.ArgumentParser(
        description="Boot an x86 full-system AMD SEV/SNP model"
    )
    parser.add_argument("--cpu", choices=CPU_TYPES, default="timing")
    parser.add_argument("--cores", type=int, default=2)
    parser.add_argument("--mem-size", default="3GiB")
    parser.add_argument(
        "--private-base", type=lambda value: int(value, 0), default=0x80000000
    )
    parser.add_argument("--private-size", default="128MiB")
    parser.add_argument("--asid", type=int, default=1)
    parser.add_argument("--c-bit", type=int, default=47)
    parser.add_argument("--memory-latency", type=int, default=8)
    parser.add_argument("--rmp-latency", type=int, default=12)
    parser.add_argument("--vmexit-latency", type=int, default=250)
    parser.add_argument("--no-sev-es", action="store_true")
    parser.add_argument("--no-sev-snp", action="store_true")
    parser.add_argument("--kernel", default=DEFAULT_KERNEL)
    parser.add_argument("--disk", default=DEFAULT_DISK)
    return parser.parse_args()


def main():
    args = parse_args()
    sev_es = not args.no_sev_es
    sev_snp = not args.no_sev_snp
    if sev_snp and not sev_es:
        raise ValueError("SEV-SNP requires SEV-ES; also pass --no-sev-snp")

    memory = SevMemory(
        size=args.mem_size,
        private_base=args.private_base,
        private_size=args.private_size,
    )
    processor = SevProcessor(
        cpu_type=CPU_TYPES[args.cpu],
        num_cores=args.cores,
    )
    board = X86SevBoard(
        clk_freq="3GHz",
        processor=processor,
        memory=memory,
        cache_hierarchy=SevCacheHierarchy(),
        sev_es=sev_es,
        sev_snp=sev_snp,
        default_asid=args.asid,
        c_bit_position=args.c_bit,
        memory_latency_cycles=args.memory_latency,
        rmp_latency_cycles=args.rmp_latency,
        vmexit_latency_cycles=args.vmexit_latency,
    )

    board.set_kernel_disk_workload(
        kernel=KernelResource(local_path=args.kernel),
        disk_image=DiskImageResource(
            local_path=args.disk,
            root_partition="1",
        ),
    )

    start, end = board.get_private_range()
    print(
        "[SEV] enabled"
        f" (ES={sev_es}, SNP={sev_snp}, ASID={args.asid}); "
        f"private=[{start:#x}, {end:#x}), C-bit={args.c_bit}"
    )
    print("[SEV] Booting Linux; serial output: m5out/board.pc.com_1.device")
    simulator = Simulator(board=board)
    simulator.run()
    print(
        f"[SEV] exit @ tick {simulator.get_current_tick()}: "
        f"{simulator.get_last_exit_event_cause()}"
    )


if __name__ == "__m5_main__":
    main()
