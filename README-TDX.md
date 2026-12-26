# Intel TDX model in gem5

An architectural and timing model of Intel Trust Domain Extensions (TDX) for
measuring how much slower a workload runs inside a trust domain (TD). It
follows the SGX (`sgx` branch) and SEV (`sev` branch) models: isolation checks
and their costs are modeled, cryptography is not.

**Status:** not compiled and not run. Only Python syntax checks and the source
consistency tests have been run. Nothing is committed.

## 1. What is modeled

| TDX mechanism | What it does on hardware | In this model |
|---|---|---|
| Memory encryption and integrity (TME-MK, MAC and TD-owner bit) | Private lines are decrypted and checked in the memory controller | `TdxMemEngine` returns private reads 16 ns later |
| Page acceptance (`TDG.MEM.PAGE.ACCEPT`) | A TD accepts each private page before using it | First touch of a page delays the translation; accepts run one at a time |
| Hypercalls (`TDG.VP.VMCALL`) | TD exit through the TDX module and back | The calling thread is suspended for the round-trip time |
| Asynchronous TD exits | Interrupts go through the TDX module | The thread's translations are held until the extra exit time has passed |
| Secure EPT | Protected second-level page tables | Optional extra cost per TLB miss, **0 by default** |
| Private and shared memory (`MapGPA`) | Shared pages are not encrypted with the TD key | Per-page shared flag; conversion costs a hypercall and forces re-acceptance |
| PAMT ownership | A physical page belongs to at most one TD | A single TD: a non-TD access to an accepted page faults |

### Not modeled

- Encryption, MACs, ciphertext in DRAM, integrity failures.
- `TDCALL`, `SEAMCALL`, the TDX module, the SEAM range, TD build and launch.
- Measurement, attestation, keys, migration.
- More than one TD; guest-physical to host-physical translation.
- DMA and IOMMU restrictions, bounce-buffer copies (the guest kernel would
  have to do them).
- Bandwidth limits of the encryption engine, metadata traffic (PAMT, Secure
  EPT), cache-line flushes on page conversion.
- KVM CPUs.

## 2. How it differs from the SGX and SEV models here

In those two models, `stallPipeline` and `accountSevStall` only add to a
statistics counter. **They do not delay the simulated CPU**, so their simulated
run time does not include the modeled costs. This model changes simulated time:

| Cost | Mechanism | Where |
|---|---|---|
| Encryption latency | Memory responses are delayed | `src/mem/tdx_mem_engine.cc` |
| Accept, Secure EPT walk, asynchronous exit | A timing translation finishes later | `TLB::completeTiming` in `src/arch/x86/tlb.cc` |
| Hypercall | `ThreadContext::quiesceTick` | `ISA::tdxVmcall` in `src/arch/x86/isa.cc` |

## 3. Two modes

**Whole-machine TD** (`tdx_always_on=True`, the default in both run scripts).
Everything is in one TD and all memory is private unless converted with
`MapGPA`. Unmodified programs can be measured. This is the mode for slowdown
numbers, and it matches how TDX is used (the whole VM is the TD).

**Lifecycle** (`--lifecycle`, full system only). Only threads between
`m5_tdx_enter` and `m5_tdx_exit` are in the TD, and only a range reserved from
the guest kernel is private. This is for isolation tests, like the SGX and SEV
tests. A non-TD access to a page the TD accepted raises a page fault.

A lifecycle private range must hold nothing that non-TD code uses, which is why
whole memory cannot be private in this mode.

## 4. Parameters

`System` parameters (`src/sim/System.py`), set by `tdx_configs/common.py`:

| Parameter | Default | Script option | Source |
|---|---|---|---|
| `tdx_enabled` | False | `--tdx` | |
| `tdx_always_on` | False | off with `--lifecycle` | |
| `tdx_private_start`, `_end` | 0, 0 (all memory) | `--private-base`, `--private-size` | |
| `tdx_accept_latency` | 1657 ns | `--accept-latency` | derived, [B] |
| `tdx_sept_walk_latency` | 0 ns | `--sept-walk-latency` | no measurement found |
| `tdx_vmcall_latency` | 9017 ns | `--vmcall-latency` | measured, [C] |
| `tdx_ve_exit_latency` | 12137 ns | `--ve-exit-latency` | measured, [C] |
| `tdx_async_exit_latency` | 7236 ns | `--async-exit-latency` | assumption, [D] |
| `vm_exit_latency` | 1781 ns | `--vm-exit-latency` | measured, [C] |
| `TdxMemEngine.read_latency` | 16 ns | `--mem-latency` | measured, [A] |

Latencies are in time, so they do not change with the core clock.

### Where the numbers come from

M. Misono, D. Stavrakakis, N. Santos, P. Bhatotia, "Confidential VMs
Explained: An Empirical Analysis of AMD SEV-SNP and Intel TDX", *Proc. ACM
Meas. Anal. Comput. Syst.* 8(3), article 36, December 2024, DOI
10.1145/3700418. TDX hardware: 5th-generation Xeon Platinum 8570, DDR5-4800,
TDX module 1.5.

- **[A]** Section 4.3.1: Intel MLC shows 16 ns more random idle read latency.
- **[B]** Section 4.3.2: first `mmap(MAP_POPULATE)` of 32 GB takes 29.05 s in a
  TD and 15.15 s in a normal VM. (29.05 - 15.15) s / 8,388,608 pages = 1657 ns
  per 4 KiB page. This is an amortized figure: it assumes 32 GiB, and the guest
  may accept in larger units than 4 KiB.
- **[C]** Figure 5(b): hypercall 1781 ns in a normal VM, 9017 ns by direct
  `TDCALL`, 12137 ns through `#VE`.
- **[D]** Not measured. It is 9017 - 1781: the extra cost of a TD round trip
  over a VM round trip, on the assumption that the baseline machine's interrupt
  path already stands for the VM one.

The defaults come from DDR5 server hardware and the gem5 machine here uses
DDR4-2400 with a smaller cache hierarchy. Treat absolute slowdowns as estimates
and report the parameters with any result.

## 5. Details of each mechanism

### 5.1 Memory engine

```
cores -> L1 -> L2 -> memory bus -> TdxMemEngine -> memory controller -> DRAM
```

`tdx_configs/memory/tdx_memory.py` puts one engine in front of each controller.

- Delays the **response** of every read whose line is private.
- Does not delay writes. Writes are posted, and delaying them on the request
  path could let a later read of the same line overtake them.
- Has unlimited throughput, like a pipelined engine. Bandwidth falls only
  because each read takes longer.
- Stays in the path with TDX disabled and adds nothing, so both machines have
  the same topology.

The paper reports 7 to 10 % lower peak bandwidth in a TD. This model does not
aim to reproduce that.

### 5.2 Translation-time checks

Every x86 translation that reaches DRAM passes `TLB::tdxAccessCheck`:

| Page | Thread | Result |
|---|---|---|
| shared | any | allowed |
| private | in TD | allowed; accepted on first touch |
| private, accepted | not in TD | page fault |
| private, not accepted | not in TD | allowed (not yet owned by the TD) |

Devices, the local APIC and memory-mapped m5ops are skipped. Functional
accesses (loader, debugger) are not checked.

`TLB::completeTiming` then adds up what the translation owes: a pending page
accept (queued behind earlier ones), the Secure EPT cost if it was a TLB miss,
and the rest of an asynchronous exit. With nothing owed it calls
`translation->finish` at once, exactly as before. It is used both for TLB hits
and by the full-system page walker (`pagetable_walker.cc`). The O3 CPU is woken
through `BaseCPU::translationResumed`.

Page state lives on `System` (`_tdxPages`), is shared by all TLBs, and is saved
in checkpoints.

### 5.3 Exits

- **Hypercall:** `m5_tdx_vmcall(kind)` suspends the thread. In a TD it costs
  `tdx_vmcall_latency` (kind 0) or `tdx_ve_exit_latency` (kind 1); otherwise
  `vm_exit_latency`. So the same binary gives the VM and the TD numbers.
- **Asynchronous exit:** the simple, Minor and O3 CPUs call
  `ISA::tdxAsyncExit` before delivering an interrupt. Full system only; SE mode
  has no interrupts. Every interrupt taken in a TD counts; posted-interrupt
  delivery, which avoids some exits, is not modeled.

## 6. Pseudo-ops

| Name | Number | Arguments | Effect |
|---|---|---|---|
| `m5_tdx_enter` | 0x78 | | thread joins the TD (lifecycle mode) |
| `m5_tdx_exit` | 0x79 | | thread leaves the TD |
| `m5_tdx_vmcall` | 0x7a | kind | hypercall |
| `m5_tdx_map_gpa` | 0x7b | vaddr, size, shared | convert pages, then a hypercall |

0x72 to 0x76 are avoided because the SGX and SEV branches use them.

With TDX disabled, `enter`, `exit` and the conversion do nothing; `vmcall` and
the hypercall of `map_gpa` still cost a VM exit.

The magic instruction does not serialize the O3 pipeline. The wrappers in
`tdx_configs/workloads/tdx_ops.h` add `mfence` after every operation. Keep it
if you write your own.

## 7. Build

**Do not build into `build/X86`** if you still need the binary there: it is the
EDM strawman build with the AES unit, and `ARTIFACT.md` on that branch records
its hash. Use a separate directory:

```bash
cd /home/kaustavg/projects/ai-slops/edm-cxl/gem5-sgx && scons defconfig build/X86_TDX build_opts/X86
```

```bash
cd /home/kaustavg/projects/ai-slops/edm-cxl/gem5-sgx && scons build/X86_TDX/gem5.opt -j8
```

Workloads (static, x86):

```bash
cd /home/kaustavg/projects/ai-slops/edm-cxl/gem5-sgx && make -C tdx_configs/workloads
```

Source checks (no build needed):

```bash
cd /home/kaustavg/projects/ai-slops/edm-cxl/gem5-sgx && python3 -m unittest tdx_configs.tests.test_tdx_source -v
```

## 8. Run

### SE mode (start here)

Baseline, then the same program as a TD:

```bash
cd /home/kaustavg/projects/ai-slops/edm-cxl/gem5-sgx && build/X86_TDX/gem5.opt --outdir=m5out/tdx/chase-vm tdx_configs/x86-tdx-se-run.py --binary tdx_configs/workloads/tdx_bench -- chase 16
```

```bash
cd /home/kaustavg/projects/ai-slops/edm-cxl/gem5-sgx && build/X86_TDX/gem5.opt --outdir=m5out/tdx/chase-td tdx_configs/x86-tdx-se-run.py --tdx --binary tdx_configs/workloads/tdx_bench -- chase 16
```

Replace `chase 16` with `seqread 16`, `firsttouch 16` or `vmcall 1000`. Any
static x86 binary works with `--binary`.

Options: `--cpu timing|o3|minor|atomic` (default `o3`), `--cores`,
`--channels`, `--l2-size`, and the latency options of section 4. Atomic CPUs
apply no translation delays, so use them only for functional checks.

### Full system

The defaults for `--kernel` and `--disk` are the paths the SEV script uses.

```bash
cd /home/kaustavg/projects/ai-slops/edm-cxl/gem5-sgx && build/X86_TDX/gem5.opt tdx_configs/x86-tdx-fs-run.py --tdx
```

Booting a whole TD accepts every page it touches and pays for each interrupt,
so its boot is slower in simulated time than the baseline.

Lifecycle test: boot with `--lifecycle`, copy `tdx_guest_test` into the guest,
and run it as root (the kernel needs `CONFIG_STRICT_DEVMEM=n`):

```bash
./tdx_guest_test 0x80000000
```

## 9. Statistics

| Statistic (per TLB unless noted) | Meaning |
|---|---|
| `tdxPrivateAccesses`, `tdxSharedAccesses` | TD translations by page type |
| `tdxPageAccepts` | pages accepted |
| `tdxSeptWalks` | TLB misses that could be charged a Secure EPT walk |
| `tdxViolations` | non-TD accesses to TD pages |
| `tdxDelayedTranslations`, `tdxDelayTicks` | translations the model delayed |
| `cpu.tdxExits`, `cpu.tdxExitTicks` | hypercall and asynchronous exits (includes VM-cost hypercalls) |
| `tdx_engines.privateReads`, `sharedReads`, `privateWrites`, `addedTicks` | memory engine |

## 10. Checking the model after the first build

These are what the design should give. **None has been measured.**

| Test | Expect TD minus baseline | If not |
|---|---|---|
| `vmcall 1000` | about 7.2 us (kind 0) and 10.4 us (kind 1); each side near the parameter | the quiesce stall is not holding the O3 core |
| `chase 16` | about 16 ns per load | check `tdx_engines.addedTicks` is non-zero |
| `firsttouch 16` | about 1.66 us per page | check `tdxPageAccepts` and `tdxDelayTicks` |
| `seqread 16` | a few percent lower MB/s | |
| baseline, any test | all `tdx*` TLB statistics zero | |

Check `vmcall` first. Suspending a thread from a pseudo-op on the O3 CPU is the
part most likely to need a fix; `--cpu timing` is the fallback to compare
against.

Also watch for assertion failures in the O3 load/store queue or fetch when
`--tdx` is on: delayed translations on TLB hits are a path gem5 normally only
takes on misses.

## 11. Known limitations

- Speculative accesses can accept a page that the program never really
  touches, and that accept still occupies the queue.
- A second access to a page whose accept is still in progress is not held.
- The accept queue is per TLB, so instruction and data accepts can overlap.
- A delayed translation is not tracked by draining: do not switch CPUs or take
  a checkpoint in the middle of a TD run.
- An interrupt can wake a thread early from a hypercall stall (full system).
- Converting a page does not flush it from the caches.
- Secure EPT cost is zero unless you set it.

## 12. Files

| File | Change |
|---|---|
| `src/sim/System.py`, `system.hh`, `system.cc` | parameters, page state, checkpointing |
| `src/mem/TdxMemEngine.py`, `tdx_mem_engine.{hh,cc}`, `SConscript` | new memory engine |
| `src/arch/x86/tlb.{hh,cc}`, `pagetable_walker.cc` | checks and translation delays |
| `src/arch/x86/isa.{hh,cc}`, `regs/misc.hh` | TD state, hypercalls, conversions, asynchronous exit |
| `src/arch/generic/isa.hh` | no-op hooks for other ISAs |
| `src/cpu/base.{hh,cc}`, `o3/cpu.{hh,cc}`, `simple/base.cc`, `minor/execute.cc` | exit statistics, interrupt hook, O3 wake-up |
| `src/sim/pseudo_inst.{hh,cc}`, `include/gem5/m5ops.h`, `asm/generic/m5ops.h` | pseudo-ops |
| `tdx_configs/` | run scripts, components, workloads, tests |

## 13. Before committing

`edm_configs/` shows as untracked on this branch. It belongs to the EDM
strawman work, so leave it out of the TDX commit (`git add` the files above by
name).
