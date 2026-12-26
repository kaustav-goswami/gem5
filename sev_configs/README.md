# `sev_configs` — AMD SEV/SEV-ES/SEV-SNP stdlib package

This package builds an AMD confidential-VM style x86 machine on the gem5
standard library. The hardware model itself lives in the gem5 C++ tree and is
documented in [`../README-SEV.md`](../README-SEV.md).

## Contents

| Path | Role |
|---|---|
| `boards/x86_sev_board.py` | Arms System SEV params and reserves private DRAM |
| `memory/sev_memory.py` | DDR4 + private-range geometry |
| `processors/sev_processor.py` | Non-KVM x86 cores |
| `cachehierarchies/sev_cache_hierarchy.py` | Classic L1/L2 walk hierarchy |
| `x86-sev-fs-run.py` | Full-system Ubuntu boot runner |
| `workloads/sev_guest_test.c` | Guest m5op lifecycle + optional RMP exercise |
| `tests/test_sev_source.py` | Static/source tests (no gem5 rebuild) |

## Quick commands

```bash
# Source consistency + RMP behavioral tests (no gem5 build)
python3 -m unittest sev_configs.tests.test_sev_source -v

# Guest binary (host-side static build; run inside the guest later)
make -C sev_configs/workloads

# Full-system boot (requires a rebuilt gem5 binary)
./build/X86/gem5.opt sev_configs/x86-sev-fs-run.py
```
