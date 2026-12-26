"""Full-system x86 board with the TDX model."""

from typing import (
    List,
    Optional,
    Tuple,
)

from gem5.components.boards.kernel_disk_workload import KernelDiskWorkload
from gem5.components.boards.x86_board import X86Board
from gem5.utils.override import overrides


class X86TdxBoard(X86Board):
    """X86Board that can keep a private range away from the guest kernel.

    The range is only needed in lifecycle mode (m5_tdx_enter/exit), where a
    test program reaches it through /dev/mem.
    """

    def __init__(
        self,
        *args,
        reserved_range: Optional[Tuple[int, int]] = None,
        **kwargs,
    ) -> None:
        super().__init__(*args, **kwargs)
        self._tdx_reserved = reserved_range

    @overrides(KernelDiskWorkload)
    def get_default_kernel_args(self) -> List[str]:
        args = super().get_default_kernel_args()
        if self._tdx_reserved is not None:
            start, end = self._tdx_reserved
            args.append(f"memmap=0x{end - start:x}$0x{start:x}")
        return args
