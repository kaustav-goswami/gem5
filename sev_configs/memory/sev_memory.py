"""DDR4 memory with a guest-private range for AMD SEV experiments."""

from typing import Tuple

from m5.util.convert import toMemorySize

from gem5.components.memory.dram_interfaces.ddr4 import DDR4_2400_8x8
from gem5.components.memory.memory import ChanneledMemory

DEFAULT_PRIVATE_BASE = 0x80000000
DEFAULT_PRIVATE_SIZE = "128MiB"


class SevMemory(ChanneledMemory):
    """Dual-channel DDR4 plus geometry for guest-private memory.

    The physical DRAM remains ordinary gem5 memory. Confidentiality and SNP
    integrity are applied by the x86 TLB using the System's SEV parameters and
    system-wide RMP.
    """

    def __init__(
        self,
        size: str = "3GiB",
        private_base: int = DEFAULT_PRIVATE_BASE,
        private_size: str = DEFAULT_PRIVATE_SIZE,
    ) -> None:
        super().__init__(
            dram_interface_class=DDR4_2400_8x8,
            num_channels=2,
            interleaving_size=64,
            size=size,
        )
        self._private_base = private_base
        self._private_size = toMemorySize(private_size)
        if private_base % 4096:
            raise ValueError("SEV private_base must be 4KiB aligned")
        if self._private_size <= 0 or self._private_size % 4096:
            raise ValueError(
                "SEV private_size must be a positive 4KiB multiple"
            )
        if private_base + self._private_size > toMemorySize(size):
            raise ValueError("SEV private-memory range does not fit in DRAM")

    def get_private_range(self) -> Tuple[int, int]:
        """Return ``(start, exclusive_end)`` in system physical addresses."""
        return (
            self._private_base,
            self._private_base + self._private_size,
        )
