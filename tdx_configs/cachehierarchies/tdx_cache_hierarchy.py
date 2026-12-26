"""Classic cache hierarchy for TDX model runs."""

from gem5.components.cachehierarchies.classic.private_l1_shared_l2_walk_cache_hierarchy import (
    PrivateL1SharedL2WalkCacheHierarchy,
)


class TdxCacheHierarchy(PrivateL1SharedL2WalkCacheHierarchy):
    """Private L1s, shared L2 and page-walk caches.

    Memory is encrypted below the last-level cache, so the caches need no
    TDX-specific objects.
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
