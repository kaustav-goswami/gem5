"""x86 processor component for AMD SEV simulations."""

from gem5.components.processors.cpu_types import CPUTypes
from gem5.components.processors.simple_processor import SimpleProcessor
from gem5.isas import ISA


class SevProcessor(SimpleProcessor):
    """An x86 stdlib processor which executes the software SEV model.

    KVM is intentionally rejected because it bypasses gem5's x86 TLB and CPU
    interrupt paths, where the private-memory, RMP, and SEV-ES checks live.
    """

    def __init__(
        self,
        cpu_type: CPUTypes = CPUTypes.TIMING,
        num_cores: int = 2,
    ) -> None:
        if cpu_type == CPUTypes.KVM:
            raise ValueError(
                "The SEV model cannot use KVM: KVM bypasses gem5's modeled "
                "TLB and SEV-ES exit paths."
            )
        super().__init__(
            cpu_type=cpu_type,
            num_cores=num_cores,
            isa=ISA.X86,
        )
