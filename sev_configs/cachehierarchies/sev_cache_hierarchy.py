"""Classic cache hierarchy for AMD SEV simulations."""

from gem5.components.cachehierarchies.classic.private_l1_shared_l2_walk_cache_hierarchy import (
    PrivateL1SharedL2WalkCacheHierarchy,
)


class SevCacheHierarchy(PrivateL1SharedL2WalkCacheHierarchy):
    """Private L1s, shared L2, and page-walk caches.

    SEV checks precede cache access in the x86 TLB. The hierarchy therefore
    needs no encryption-specific cache SimObjects.
    """

    def __init__(
        self,
        l1d_size: str = "32KiB",
        l1i_size: str = "32KiB",
        l2_size: str = "2MiB",
    ) -> None:
        super().__init__(
            l1d_size=l1d_size,
            l1i_size=l1i_size,
            l2_size=l2_size,
        )
