"""x86 cores for TDX model runs."""

from gem5.components.processors.cpu_types import CPUTypes
from gem5.components.processors.simple_processor import SimpleProcessor
from gem5.isas import ISA


class TdxProcessor(SimpleProcessor):
    """SimpleProcessor which rejects KVM: KVM bypasses the modeled TLB."""

    def __init__(
        self,
        cpu_type: CPUTypes = CPUTypes.O3,
        num_cores: int = 1,
    ) -> None:
        if cpu_type == CPUTypes.KVM:
            raise ValueError("The TDX model cannot use KVM")
        super().__init__(
            cpu_type=cpu_type,
            num_cores=num_cores,
            isa=ISA.X86,
        )
