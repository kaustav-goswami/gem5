# `tdx_configs`: Intel TDX model

Run scripts and workloads for the TDX model. The model itself, its parameters,
build and run commands and limitations are in [`../README-TDX.md`](../README-TDX.md).

| Path | Role |
|---|---|
| `x86-tdx-se-run.py` | Run a static binary as an ordinary process or in a TD |
| `x86-tdx-fs-run.py` | Boot Linux; whole-machine TD or lifecycle mode |
| `common.py` | Command-line options and System parameters |
| `memory/tdx_memory.py` | DDR4 with the encryption engine |
| `boards/`, `processors/`, `cachehierarchies/` | Stdlib components |
| `workloads/tdx_bench.c` | Page accept, bandwidth, latency, hypercall tests |
| `workloads/tdx_guest_test.c` | Full-system lifecycle test |
| `tests/test_tdx_source.py` | Source consistency checks, no build |
