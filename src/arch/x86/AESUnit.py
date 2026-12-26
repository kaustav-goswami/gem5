from m5.params import *
from m5.proxy import *
from m5.SimObject import SimObject


class X86AESUnit(SimObject):
    """AES instruction support that can be attached to an X86ISA.

    Leave X86ISA.aes_unit as NULL to model a CPU without AES. The latency and
    count parameters describe the functional unit; the Python helper in
    edm_configs/common.py applies them to the O3 CPU's unit pool. Simple CPUs
    ignore them.
    """

    type = "X86AESUnit"
    cxx_class = "gem5::X86ISA::AESUnit"
    cxx_header = "arch/x86/aes_unit.hh"

    op_latency = Param.Cycles(3, "Latency of one AES round micro-op")
    count = Param.Unsigned(
        2, "Units; each AES round needs two micro-ops (one per 64-bit half)"
    )
