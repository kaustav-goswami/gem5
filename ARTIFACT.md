# EDM-CXL strawman: artifact

Reproduces the strawman measurements in gem5 (x86, syscall emulation):
software encryption of a shared range, periodic setup-deviation checks, and
revocation by rekeying.

## 1. Source

| Item | Value |
|---|---|
| Base | gem5 25.1.0.1, commit `c8222cc67a` |
| SGX model | commit `b1bbac733f` (branch `sgx`), applied on top |
| This work | branch `edm-strawman`: the AES unit, `edm_configs/`, `progs/` |

**The `edm-strawman` changes must be committed before anyone else can
reproduce this.** Record the commit hash here once it exists.

## 2. Host used for the reference numbers

Ubuntu 24.04.5, Intel i7-9700 (8 cores), 62 GiB RAM, gcc 10.5.0,
Python 3.12.3, SCons 4.5.2. The C library headers report glibc 2.39.

The simulated results depend on the gem5 sources and on the exact guest
binaries, not on the host CPU. A different compiler or C library produces
different binaries and therefore different numbers.

## 3. Build

    scons build/X86/gem5.opt -j8
    make -C edm_configs/workloads

Reference SHA-256 of the guest binaries:

    419f570e40e0af42d04affd9c17af53c914ac703b793943fe86ea1882a8524b2  exp_swenc
    817f0b28dd27569936bc43155946c9a732c0446d3741b84c19842d31623c16be  app_stream
    a9129a050aeadd6dc7bc8a2677ff7f9aa16c44e9abef12084eb9da12bbfffbf5  app_gups
    fe4bd235adb20f3fee643eb97a5898714868e72e2ba2af8b9cd1e17b13634c75  orig_stream
    a4473878ea9c5b3fe20efeb6b5169f917dbd12b973ede7ff860aa0fc16a67ca7  orig_gups

Check with `sha256sum edm_configs/workloads/{exp_swenc,app_*,orig_*}`. If they
differ, copy the reference binaries from `edm_configs/results/bin/` into
`edm_configs/workloads/` and do not rebuild them.

Optional host check of the AES arithmetic (needs AES-NI):

    g++ -O2 -maes -I src edm_configs/tests/test_aes_core.cc -o /tmp/aes && /tmp/aes

## 4. Run

    python3 edm_configs/sweep.py all --jobs 7 --out m5out/edm
    python3 edm_configs/report.py m5out/edm
    python3 edm_configs/report.py m5out/edm --compare edm_configs/results

The last command must report that all values match. Use one job per free host
core. Single experiments: `calibrate`, `crosscheck`, `latency`, `swenc`,
`deviation`, `revoke`. Each run keeps its log and `stats.txt` in `m5out/edm/<experiment>/`.

`run.py` copies each guest binary to `/tmp/edm-gem5-<uid>/` before running it.
The guest can see its own path, and the path length shifts timing by about
0.1%, so a fixed location keeps results independent of the checkout path.

## 5. Simulated system

| Part | Setting |
|---|---|
| Cores | 2 x O3, 3 GHz; LQ 72, SQ 56, ROB 224, IQ 97 |
| L1 I/D | 32 KiB each, 8-way, private |
| L2 | 1 MiB, 16-way, shared |
| Prefetchers | stride, degree 16, at L1D and L2 |
| MSHRs | 32 per L1, 64 in L2 |
| Interconnect | crossbar adding 250 ns round trip (125 ns each way) |
| Memory | DDR4-2400, `RoCoRaBaCh` mapping (consecutive lines in different banks); all of it, private memory included, is behind the crossbar. Shared and private data share one 19.2 GB/s channel; code and heap use a second |
| AES unit | `X86AESUnit`: 3 cycles per round micro-op, 2 units, 2 micro-ops per round |
| Enclave | SGX model: private buffers in the PRM |

The AES latency and unit count are chosen values, not measurements.

## 6. Experiments

| Name | Workload | What varies |
|---|---|---|
| `calibrate` | `exp_swenc` and the STREAM port, native | crossbar delay 0 or 250 ns |
| `crosscheck` | unmodified `progs/stream.c`, `progs/gups.c` | nothing |
| `latency` | `exp_swenc` over 4 MiB | native, or software chunk 64 B to 4 KiB |
| `swenc` | STREAM and GUPS ports | native, or software chunk 64 B to 4 KiB |
| `deviation` | STREAM and GUPS ports, native | check interval, sharer records, enclave exit around the check |
| `revoke` | STREAM and GUPS ports, chunk 64 B | data size, with and without one revocation halfway |

**Software mode** keeps the data as AES-128-XTS ciphertext. Every use of a
chunk decrypts it into enclave memory, and every write re-encrypts it, because
coherence does not cover private plaintext copies.

**A deviation check** computes a 256-bit AES CBC-MAC over a 256-byte local
descriptor, flushes each sharer's record, reloads it and compares. Halfway
through, one record is changed; the detect delay is the time until a check
sees it.

**Revocation** rekeys and re-encrypts the whole data range from the second
core while the application waits.

**Interval units:** cache lines of array data for STREAM, updates for GUPS.

### Bandwidth calibration

| Measured at | No added delay | 250 ns added |
|---|---|---|
| Channel peak | 19.2 GB/s | |
| Traffic generator, sequential reads | 18.2 GB/s | |
| One core, sequential read | 12.5 GB/s | 5.5 GB/s |
| One core, sequential write | 8.2 GB/s | 4.3 GB/s |
| Dependent-load latency | 74 ns | 324 ns |

The traffic generator run is `edm_configs/calibrate_dram.py RoCoRaBaCh 100 0`;
with gem5's default mapping it reaches 13.9 GB/s. A write moves each line twice
(read on allocate, then write-back), so write bandwidth in application bytes is
about half the channel traffic. STREAM's convention does not count the
allocating read either.

**Write test:** one untimed pass fills the caches with dirty lines, then the
timed pass is measured with no flush, so one line is written back per line
stored.

## 7. Differences from STREAM and GUPS

The ports are variants of the STREAM and GUPS code. Do not report them as
STREAM benchmark results.

- One application thread.
- STREAM: 2 MiB per array (2x the L2, below the 4x the run rules ask for), one
  pass of each kernel after a cache flush.
- GUPS: 4 MiB table. Update counts are smaller than 4x the table and differ
  between chunk sizes (2^17, 2^16, 2^14, 2^13), so compare rates (MUPS) only.
- Data lives in the shared range and, in software mode, is accessed in chunks.

`crosscheck` runs the originals with two threads (GUPS) or one (STREAM, built
without OpenMP) at their own sizes, so compare it with the ports loosely.

## 8. Limits of these numbers

- The `sgx_enter` pseudo-op does not serialize the O3 pipeline, so the
  workloads follow it with `mfence`. Without it a younger enclave access can be
  checked too early and the run panics ("unmapped address 0x300000000").
- The SGX model checks access to enclave memory but adds no time for enclave
  entry or exit, EPCM misses or memory encryption. `trap=1` shows only the
  effect of the TLB flush.
- A check compares digests. It does not verify an attestation signature.
- One host. Other sharers are records in memory, not running hosts.
- Software mode has no integrity tags or version numbers, matching a threat
  model that leaves integrity and replay out.
- Only one simulation per configuration. gem5 is deterministic, so repeating it
  gives the same value and says nothing about sensitivity to the parameters.

## 9. Reference results

Not recorded yet: no full sweep has completed with the current configuration.
After one does, save it as the reference:

    mkdir -p edm_configs/results && cp m5out/edm/*.csv edm_configs/results/

Until then the `--compare` command in section 4 has nothing to compare against.
