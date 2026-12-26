# AMD SEV, SEV-ES, and SEV-SNP modeling in gem5

This branch adds an experimental AMD Secure Encrypted Virtualization model to
gem5. It follows the approach used by the Intel SGX model on the `sgx` branch:
model the architectural isolation checks and their performance costs without
implementing cryptography.

The implementation targets computer-architecture experiments involving:

1. SEV guest-private versus shared memory;
2. modeled memory-encryption latency;
3. SEV-ES encrypted VMSA transition costs;
4. SEV-SNP Reverse Map Table ownership, validation, and anti-remapping checks;
5. software-controlled lifecycle operations for workloads; and
6. a full-system x86 configuration built with the gem5 standard library.

> **Build status:** Source and workload/static tests are provided, but gem5 has
> not been compiled, as requested. A later `scons` build is still required to
> validate generated SimObject parameters and C++ linkage.

## Model scope

### Implemented

- A single confidential guest identified by an SEV ASID.
- A configurable system-physical guest-private range.
- A modeled C-bit position (configuration metadata).
- Private-memory access checks in the x86 TLB.
- Per-access encryption/decryption timing accounting.
- A system-wide SNP Reverse Map Table (RMP), indexed by 4 KiB system physical
  page.
- RMP ownership, GPA binding, validation, immutability, page type, and write
  permission fields.
- A small per-TLB RMP metadata cache and configurable miss latency.
- SEV activation/deactivation and SNP RMP operations through m5 pseudo-ops.
- SEV-ES VMSA save/restore timing on interrupts for Atomic/Timing, O3, and
  Minor CPUs.
- Checkpoint serialization of the system-wide RMP.
- Standard-library board, memory, processor, and cache components.
- A self-contained x86 guest test program.

### Deliberately not implemented

- AES-XTS or any other memory cryptography.
- Ciphertext storage in DRAM, integrity trees, MACs, or replay protection.
- AMD Secure Processor (PSP) firmware or the real SEV firmware command ABI.
- Launch measurement, attestation, migration, or key management.
- Real `RMPUPDATE`, `PVALIDATE`, `VMRUN`, or `VMGEXIT` instruction decoding.
- AMD-V VMCBs and nested page-table walking.
- Multiple concurrently executing encrypted VMs.
- SEV-aware DMA/IOMMU enforcement or SEV-TIO.
- KVM CPU support.

## Important address-translation limitation

gem5's x86 model does not currently implement AMD SVM. `EFER.SVME` is forced
off in `src/arch/x86/process.cc`. A real SNP access translates:

```
guest virtual address -> guest physical address -> system physical address
                                             \-> RMP check on the SPA
```

This implementation uses a single-guest full-system approximation in which
guest physical address equals system physical address (`GPA == SPA`). The RMP
still stores both values so the design can be extended when an NPT walker is
available. This is analogous to the SGX model using m5ops instead of
implementing the complete ENCLU/ENCLS instruction family.

## Architecture

### System parameters

The following parameters are added to `System` in `src/sim/System.py`:

| Parameter | Default | Purpose |
|---|---:|---|
| `sev_enabled` | `False` | Master enable; false preserves baseline behavior |
| `sev_es_enabled` | `False` | Enable encrypted VMSA transition modeling |
| `sev_snp_enabled` | `False` | Enable system-wide RMP checks |
| `sev_private_start` | `0` | Start of guest-private physical memory |
| `sev_private_end` | `0` | Exclusive end of guest-private memory |
| `sev_c_bit_mask` | `0` | Modeled page-table C-bit mask |
| `sev_default_asid` | `1` | Default confidential-guest ASID |
| `sev_memory_latency` | `8 cycles` | Encryption/decryption cost per private access |
| `sev_rmp_latency` | `12 cycles` | RMP metadata-cache miss cost |
| `sev_vmexit_latency` | `250 cycles` | SEV-ES VMSA transition cost |

`System` exposes corresponding C++ accessors plus:

```cpp
bool isSevPrivateAddr(Addr paddr) const;
const SevRmpEntry *lookupSevRmp(Addr spa) const;
bool updateSevRmp(...);
bool pvalidateSevPage(...);
bool removeSevRmp(...);
```

Invalid combinations fail at startup: SEV-ES/SNP require SEV, the private range
must be non-empty, and ASID zero is reserved for hypervisor/shared state.

### Reverse Map Table

The authoritative RMP lives on `System`, not in an instruction or data TLB.
This avoids the duplicated/incoherent metadata problem that a per-TLB map would
create. Each entry is keyed by aligned SPA and contains:

```cpp
struct SevRmpEntry
{
    Addr gpa;
    uint32_t asid;
    uint8_t pageType;
    bool assigned;
    bool validated;
    bool immutable;
    bool writable;
};
```

The page types are workload-defined numeric values. The supplied workload uses
zero for a normal page; one is reserved by convention for a VMSA page.

RMP operations follow these rules:

- `RMPUPDATE` only operates on configured private pages with nonzero ASIDs.
- An immutable entry cannot be replaced or removed.
- `PVALIDATE` requires an existing SPA/GPA/ASID match.
- Removal requires the assigning ASID and a mutable entry.
- RMP contents are serialized in system checkpoints.

### TLB access checks

`X86ISA::TLB::sevAccessCheck` runs after ordinary x86 translation resolves a
physical address and before `finalizePhysical`.

When SEV is disabled, it immediately returns `NoFault`.

For shared/non-private memory:

- access proceeds normally;
- accesses made by an active confidential guest increment
  `sevSharedAccesses`.

For private memory:

1. a non-SEV context receives an x86 page fault;
2. an active SEV context pays `sev_memory_latency`;
3. with SNP active, the system-wide RMP entry is checked;
4. a metadata-cache miss pays `sev_rmp_latency`;
5. missing/unassigned, wrong-ASID, GPA-mismatch, unvalidated, and forbidden
   write accesses fault.

The same enforcement is applied to atomic/timing and functional x86
translations.

### SEV architectural state

The x86 ISA adds internal MISCREGs:

- `SevActive`
- `SevAsid`
- `SevEsEnabled`
- `SevSnpEnabled`
- `SevVmsaGpa`

They use the normal x86 ISA `regVal[]` checkpoint path.

`BaseISA` provides no-op generic lifecycle hooks so non-x86 targets continue to
build:

```cpp
sevActivate(tc, asid, vmsa_gpa, sev_es, sev_snp);
sevDeactivate(tc);
handleSevAsyncExit(tc);
```

The x86 implementation sets the MISCREGs and flushes the MMU whenever the
encryption context changes.

### SEV-ES interrupt behavior

Simple, O3, and Minor CPU interrupt-delivery paths call
`handleSevAsyncExit`. If an SEV-ES context is active, the model accounts for
the configured encrypted VMSA save/restore cost.

There is no separate host register context without AMD-V/VMCB support.
Therefore the single-guest model preserves the guest registers and active
context while delivering a guest interrupt. A future AMD-V implementation
should save guest state to a modeled VMSA, expose a scrubbed host context, and
restore the guest on `VMRUN`.

### Timing accounting

`BaseCPU` adds:

```cpp
void accountSevStall(Cycles cycles);
void accountSevVmexit(Cycles cycles);
```

These update statistics instead of injecting a literal timing bubble into
every CPU pipeline. This matches the mechanism used by the SGX model and keeps
the implementation CPU-model agnostic.

`accountSevVmexit` also increments the general SEV stall counters so
`sevStallCycles` is the total modeled SEV overhead. `sevVmexitCycles` is the
SEV-ES subset of that total.

## Guest m5ops

Opcodes are allocated directly after the existing hypercall opcode:

| Guest function | Opcode | Arguments |
|---|---:|---|
| `m5_sev_activate` | `0x72` | ASID, VMSA GPA, flags |
| `m5_sev_deactivate` | `0x73` | none |
| `m5_snp_rmpupdate` | `0x74` | SPA, GPA, packed attributes |
| `m5_snp_pvalidate` | `0x75` | SPA, GPA, validate boolean |
| `m5_snp_rmpremove` | `0x76` | SPA, ASID |

Activation flags:

- bit 0: SEV-ES
- bit 1: SEV-SNP

Packed RMP attributes:

- bits 31:0: ASID
- bits 39:32: page type
- bit 40: initially validated
- bit 41: immutable
- bit 42: writable

The pseudo-instructions return one on a successful RMP operation and zero on a
failed ownership/state transition.

## Statistics

Per CPU:

- `baseStats.sevStallCycles`
- `baseStats.sevStallEvents`
- `baseStats.sevVmexitCycles`
- `baseStats.sevVmexitEvents`

Per x86 TLB:

- `sevPrivateAccesses`
- `sevSharedAccesses`
- `sevRmpChecks`
- `sevRmpMisses`
- `sevRmpViolations`
- `sevRmpAliasFaults`
- `sevUnvalidatedFaults`
- `sevEncryptionCycles`
- `sevRmpCycles`

## Standard-library configuration

`sev_configs/` contains:

```text
sev_configs/
├── boards/x86_sev_board.py
├── cachehierarchies/sev_cache_hierarchy.py
├── memory/sev_memory.py
├── processors/sev_processor.py
├── tests/test_sev_source.py
├── workloads/
│   ├── Makefile
│   └── sev_guest_test.c
└── x86-sev-fs-run.py
```

`X86SevBoard` sets all System SEV parameters and reserves the private range
from Linux with:

```text
memmap=<private-size>$<private-base>
```

The reservation is necessary because accesses made while `SevActive == 0` are
denied. `SevProcessor` rejects KVM because native KVM execution bypasses the
gem5 TLB and interrupt hooks.

Default full-system resources:

- kernel:
  `/home/kaustavg/kernel/x86/linux-6.9.9/vmlinux`
- disk:
  `/home/kaustavg/projects/kg-resources-2/src/shared-memcached/x86-disk-image-24-04/x86-ubuntu`

After gem5 is rebuilt in a later step, run:

```bash
./build/X86/gem5.opt sev_configs/x86-sev-fs-run.py
```

Useful options:

```bash
./build/X86/gem5.opt sev_configs/x86-sev-fs-run.py \
    --cpu timing \
    --cores 2 \
    --private-base 0x80000000 \
    --private-size 128MiB \
    --asid 1 \
    --memory-latency 8 \
    --rmp-latency 12 \
    --vmexit-latency 250
```

Use `--no-sev-snp` for SEV-ES without SNP. Use both `--no-sev-snp` and
`--no-sev-es` for basic SEV.

## Guest workload

`sev_configs/workloads/sev_guest_test.c` emits x86 m5ops directly and does not
depend on `libm5`.

Build it without rebuilding gem5:

```bash
make -C sev_configs/workloads
```

Lifecycle-only run inside gem5:

```bash
./sev_guest_test
```

SNP private-memory run:

```bash
sudo ./sev_guest_test 0x80000000 3
```

The second argument is the activation flag value (`3` = ES + SNP). The test:

1. maps 16 private pages through `/dev/mem`;
2. assigns each SPA/GPA pair with `RMPUPDATE`;
3. activates ASID 1;
4. validates each page;
5. reads and writes one byte per page;
6. deactivates the confidential context; and
7. removes the RMP assignments.

The `/dev/mem` path requires root and a kernel with
`CONFIG_STRICT_DEVMEM=n`.

## Validation without compiling gem5

The following checks do not build gem5:

```bash
python3 -m py_compile \
    sev_configs/__init__.py \
    sev_configs/boards/*.py \
    sev_configs/cachehierarchies/*.py \
    sev_configs/memory/*.py \
    sev_configs/processors/*.py \
    sev_configs/x86-sev-fs-run.py \
    sev_configs/tests/test_sev_source.py

python3 -m unittest sev_configs.tests.test_sev_source -v

make -C sev_configs/workloads clean static
objdump --disassemble=main sev_configs/workloads/sev_guest_test

git diff --check
```

### Latest validation results

All of the above were executed successfully without compiling gem5:

- `py_compile`: all `sev_configs` modules OK
- `unittest`: **18/18 passed** (source consistency + RMP behavioral model)
- guest binary: static build with `-Werror` succeeded
- `objdump`: confirmed encodings `0f 04 72/73/74/75/76 00`
- `git diff --check`: clean

A later `scons` build is still required before running
`sev_configs/x86-sev-fs-run.py` under `gem5.opt`.

The static unit tests verify:

- m5op opcode consistency between public headers, the guest API, and the
  workload;
- pseudo-instruction dispatch coverage;
- Python System parameter to C++ constructor consistency;
- system-wide (not per-TLB) RMP ownership and the TLB RMP miss-cache;
- MISCREG placement, SEV-ES interrupt hooks, and checkpoint field coverage;
- board `memmap=` private-range reservation;
- Python parseability of every `sev_configs` module;
- a pure-Python RMP behavioral model that mirrors
  `System::{update,pvalidate,remove}SevRmp` (assign/validate/access/remove,
  ASID-0 rejection, alias/owner faults, immutability, read-only writes, and
  attribute packing).

`objdump` should show the x86 magic encodings:

```text
0f 04 72 00  # activate
0f 04 73 00  # deactivate
0f 04 74 00  # RMPUPDATE
0f 04 75 00  # PVALIDATE
0f 04 76 00  # RMPREMOVE
```

## File-by-file source changes

- `src/sim/System.py`: SEV/SNP configuration parameters.
- `src/sim/system.{hh,cc}`: system-wide RMP, accessors, validation, checkpoint
  support.
- `src/arch/x86/regs/misc.hh`: SEV execution-state MISCREGs.
- `src/arch/generic/isa.hh`: generic lifecycle hooks.
- `src/arch/x86/isa.{hh,cc}`: x86 activation/deactivation and SEV-ES exit
  accounting.
- `src/arch/x86/tlb.{hh,cc}`: private-memory and SNP RMP checks plus stats.
- `src/cpu/base.{hh,cc}`: SEV timing statistics.
- `src/cpu/simple/base.cc`: SEV-ES interrupt hook.
- `src/cpu/o3/cpu.cc`: SEV-ES interrupt hook.
- `src/cpu/minor/execute.cc`: SEV-ES interrupt hook.
- `include/gem5/asm/generic/m5ops.h`: opcodes and generated-stub entries.
- `include/gem5/m5ops.h`: guest API declarations.
- `src/sim/pseudo_inst.{hh,cc}`: lifecycle/RMP handlers and dispatch.
- `sev_configs/`: standard-library system, workload, and static tests.

## Future work

The main architectural extension is AMD-V:

1. implement a VMCB and `VMRUN`/`VMEXIT` subset;
2. add an NPT walker producing distinct GPA and SPA values;
3. bind RMP checks to the resulting SPA while comparing the true GPA;
4. model separate host and encrypted guest register files/VMSAs;
5. add multiple ASID contexts and TLB tagging; and
6. route DMA through an SNP-aware IOMMU.

Those changes are intentionally separated from this SGX-shaped, single-guest
model so the initial implementation remains usable with the existing gem5 x86
full-system board.
