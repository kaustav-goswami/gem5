# Strawman experiments

Setup, run commands, the simulated system, the experiments and the bandwidth
calibration are described in [../ARTIFACT.md](../ARTIFACT.md).

## The AES unit

`X86AESUnit` hangs off `X86ISA.aes_unit`. With it, AESENC, AESENCLAST,
AESDEC, AESDECLAST, AESIMC and AESKEYGENASSIST execute and CPUID reports AES;
without it they raise #UD (`run.py --no-aes`). `--aes-latency` is per round
micro-op and `--aes-count` the number of units (two micro-ops per round).
Only the legacy SSE encodings are implemented, so build workloads without AVX.

The limits of the numbers are listed in section 8 of `ARTIFACT.md`.
