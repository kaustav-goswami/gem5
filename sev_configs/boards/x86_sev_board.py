"""SEV-aware full-system x86 board built on the gem5 standard library."""

from typing import (
    List,
    Optional,
)

from gem5.components.boards.kernel_disk_workload import KernelDiskWorkload
from gem5.components.boards.x86_board import X86Board
from gem5.components.cachehierarchies.abstract_cache_hierarchy import (
    AbstractCacheHierarchy,
)
from gem5.components.memory.abstract_memory_system import AbstractMemorySystem
from gem5.components.processors.abstract_processor import AbstractProcessor
from gem5.utils.override import overrides


class X86SevBoard(X86Board):
    """Configure the System-level SEV, SEV-ES, and SEV-SNP model.

    The current model represents one confidential guest in a full-system gem5
    run. Since AMD-V nested paging is not yet implemented, guest physical and
    system physical addresses are equal. The private range is reserved from
    Linux so ordinary host/OS allocation cannot enter it.
    """

    def __init__(
        self,
        clk_freq: str,
        processor: AbstractProcessor,
        memory: AbstractMemorySystem,
        cache_hierarchy: AbstractCacheHierarchy,
        private_start: Optional[int] = None,
        private_end: Optional[int] = None,
        sev_es: bool = True,
        sev_snp: bool = True,
        default_asid: int = 1,
        c_bit_position: int = 47,
        memory_latency_cycles: int = 8,
        rmp_latency_cycles: int = 12,
        vmexit_latency_cycles: int = 250,
        reserve_private_from_os: bool = True,
    ) -> None:
        super().__init__(
            clk_freq=clk_freq,
            processor=processor,
            memory=memory,
            cache_hierarchy=cache_hierarchy,
        )

        if private_start is None or private_end is None:
            if not hasattr(memory, "get_private_range"):
                raise ValueError(
                    "Use SevMemory or pass private_start/private_end explicitly"
                )
            memory_start, memory_end = memory.get_private_range()
            private_start = (
                memory_start if private_start is None else private_start
            )
            private_end = memory_end if private_end is None else private_end

        if private_start % 4096 or private_end % 4096:
            raise ValueError("SEV private range must be 4KiB aligned")
        if private_end <= private_start:
            raise ValueError(
                "SEV private_end must be greater than private_start"
            )
        if sev_snp and not sev_es:
            raise ValueError("This SNP model requires SEV-ES to be enabled")
        if default_asid <= 0:
            raise ValueError("SEV ASID 0 is reserved")
        if not 0 <= c_bit_position < 64:
            raise ValueError("C-bit position must be in [0, 63]")

        self._private_start = private_start
        self._private_end = private_end
        self._reserve_private_from_os = reserve_private_from_os

        self.sev_enabled = True
        self.sev_es_enabled = sev_es
        self.sev_snp_enabled = sev_snp
        self.sev_private_start = private_start
        self.sev_private_end = private_end
        self.sev_c_bit_mask = 1 << c_bit_position
        self.sev_default_asid = default_asid
        self.sev_memory_latency = memory_latency_cycles
        self.sev_rmp_latency = rmp_latency_cycles
        self.sev_vmexit_latency = vmexit_latency_cycles

    def get_private_range(self):
        """Return the configured private physical range."""
        return (self._private_start, self._private_end)

    @overrides(KernelDiskWorkload)
    def get_default_kernel_args(self) -> List[str]:
        args = super().get_default_kernel_args()
        if self._reserve_private_from_os:
            size = self._private_end - self._private_start
            args.append(f"memmap=0x{size:x}$0x{self._private_start:x}")
        return args
