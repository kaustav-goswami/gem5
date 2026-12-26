"""DDR4 with a TDX memory engine in front of every memory controller."""

from typing import (
    Sequence,
    Tuple,
)

from m5.objects import (
    AddrRange,
    Port,
    TdxMemEngine,
)

from gem5.components.memory.dram_interfaces.ddr4 import DDR4_2400_8x8
from gem5.components.memory.memory import ChanneledMemory
from gem5.utils.override import overrides


class TdxMemory(ChanneledMemory):
    """ChanneledMemory whose ports go through TdxMemEngine objects.

    The engines are present with TDX disabled too (they then add nothing), so
    the baseline and TD machines have the same topology.
    """

    def __init__(
        self,
        read_latency: str = "16ns",
        size: str = "3GiB",
        num_channels: int = 1,
    ) -> None:
        super().__init__(
            dram_interface_class=DDR4_2400_8x8,
            num_channels=num_channels,
            interleaving_size=64,
            size=size,
            addr_mapping="RoCoRaBaCh",
        )
        self.tdx_engines = [
            TdxMemEngine(read_latency=read_latency)
            for _ in range(num_channels)
        ]
        for engine, ctrl in zip(self.tdx_engines, self.mem_ctrl):
            engine.mem_side_port = ctrl.port

    @overrides(ChanneledMemory)
    def get_mem_ports(self) -> Sequence[Tuple[AddrRange, Port]]:
        return [
            (ctrl.dram.range, engine.cpu_side_port)
            for engine, ctrl in zip(self.tdx_engines, self.mem_ctrl)
        ]
