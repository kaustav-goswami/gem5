"""Options shared by the TDX run scripts."""


def add_tdx_args(parser):
    parser.add_argument(
        "--tdx",
        action="store_true",
        help="run as a trust domain (default: ordinary machine)",
    )
    parser.add_argument("--mem-latency", default="16ns",
                        help="decrypt + MAC check added to private reads")
    parser.add_argument("--accept-latency", default="1657ns")
    parser.add_argument("--sept-walk-latency", default="0ns")
    parser.add_argument("--vmcall-latency", default="9017ns")
    parser.add_argument("--ve-exit-latency", default="12137ns")
    parser.add_argument("--async-exit-latency", default="7236ns")
    parser.add_argument("--vm-exit-latency", default="1781ns")


def apply_tdx(board, args, private_range=None):
    """Set the System parameters of the TDX model on a stdlib board.

    Without private_range the whole machine is one trust domain. With
    (start, end) only that range is private, and only threads between
    m5_tdx_enter and m5_tdx_exit are in the TD.
    """
    board.tdx_enabled = args.tdx
    board.tdx_always_on = private_range is None
    if private_range is not None:
        board.tdx_private_start, board.tdx_private_end = private_range
    board.tdx_accept_latency = args.accept_latency
    board.tdx_sept_walk_latency = args.sept_walk_latency
    board.tdx_vmcall_latency = args.vmcall_latency
    board.tdx_ve_exit_latency = args.ve_exit_latency
    board.tdx_async_exit_latency = args.async_exit_latency
    board.vm_exit_latency = args.vm_exit_latency
