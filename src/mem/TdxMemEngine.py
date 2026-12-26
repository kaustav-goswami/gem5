from m5.objects.MemDelay import MemDelay
from m5.params import *
from m5.proxy import *


class TdxMemEngine(MemDelay):
    """Memory encryption and integrity engine of the Intel TDX model.

    Place one between the memory bus and each memory controller. Reads of
    TD-private lines are returned read_latency later (decryption and MAC
    check). Writes are posted, so their encryption is not visible to the
    core and is not delayed. With System.tdx_enabled false, nothing is
    delayed.
    """

    type = "TdxMemEngine"
    cxx_header = "mem/tdx_mem_engine.hh"
    cxx_class = "gem5::TdxMemEngine"

    system = Param.System(Parent.any, "System that owns the TDX page state")
    read_latency = Param.Latency("16ns", "Added to each private-memory read")
