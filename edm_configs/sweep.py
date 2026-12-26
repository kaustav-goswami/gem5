#!/usr/bin/env python3
"""Run the experiments and collect the RESULT lines into CSV files.

  make -C edm_configs/workloads
  python3 edm_configs/sweep.py all   # or crosscheck, latency, swenc, ...
  python3 edm_configs/sweep.py swenc --dry-run

Each run gets its own gem5 output directory with the log and stats.
"""

import argparse
import csv
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent


CHUNKS = (64, 256, 1024, 4096)
# Table size 4 MiB. Fewer updates for larger chunks keeps run time bounded;
# the metric is a rate.
GUPS_SW_UPDATES = {64: 1 << 17, 256: 1 << 16, 1024: 1 << 14, 4096: 1 << 13}
STREAM_ELEMENTS = 1 << 18  # 2 MiB per array, 6 MiB in all
INTERVALS = (0, 100000, 10000, 1000, 100, 10)
APPS = {
    "stream": ["--elements", STREAM_ELEMENTS],
    "gups": ["--log2", 19, "--updates", 1 << 17],
}


def runs(experiment):
    """Yield (name, binary, config options, workload options)."""
    if experiment == "calibrate":
        # Native bandwidth and latency without and with the CXL delay.
        for ns in (0, 250):
            yield (
                f"xbar-{ns}ns",
                "exp_swenc",
                ["--cxl-latency-ns", ns],
                ["--mode", "native"],
            )
            yield (
                f"stream-{ns}ns",
                "app_stream",
                ["--cxl-latency-ns", ns],
                APPS["stream"],
            )
    elif experiment == "crosscheck":
        # The unmodified programs. They take no enclave argument.
        yield "stream", "orig_stream", ["--no-enclave"], []
        yield "gups", "orig_gups", ["--no-enclave"], [19]
    elif experiment == "latency":
        yield "native", "exp_swenc", [], ["--mode", "native"]
        for chunk in CHUNKS:
            yield (
                f"sw-{chunk}",
                "exp_swenc",
                [],
                ["--mode", "sw", "--chunk", chunk],
            )
    elif experiment == "swenc":
        for app, opts in APPS.items():
            yield f"{app}-native", f"app_{app}", [], opts
            for chunk in CHUNKS:
                sized = opts
                if app == "gups":
                    sized = ["--log2", 19, "--updates", GUPS_SW_UPDATES[chunk]]
                yield (
                    f"{app}-sw-{chunk}",
                    f"app_{app}",
                    [],
                    sized + ["--mode", "sw", "--chunk", chunk],
                )
    elif experiment == "deviation":
        for app, opts in APPS.items():
            variants = [(2, 0, i) for i in INTERVALS]
            variants += [(r, 0, i) for r in (1, 8) for i in (1000, 100)]
            variants += [(2, 1, i) for i in (1000, 100)]
            for records, trap, interval in variants:
                yield (
                    f"{app}-r{records}-t{trap}-i{interval}",
                    f"app_{app}",
                    [],
                    opts
                    + [
                        "--interval",
                        interval,
                        "--records",
                        records,
                        "--trap",
                        trap,
                    ],
                )
    elif experiment == "revoke":
        # Data sizes: three STREAM arrays of 0.5, 1, 2 MiB; GUPS 4, 8, 16 MiB.
        sizes = [
            ("stream", ["--elements", 1 << n], f"{3 * 2 ** (n - 17):g}MiB")
            for n in (16, 17, 18)
        ]
        sizes += [
            (
                "gups",
                ["--log2", n, "--updates", 1 << 16],
                f"{1 << (n - 17)}MiB",
            )
            for n in (19, 20, 21)
        ]
        for app, opts, label in sizes:
            for revoke in (0, 1):
                yield (
                    f"{app}-{label}-revoke{revoke}",
                    f"app_{app}",
                    [],
                    opts + ["--mode", "sw", "--chunk", 64, "--revoke", revoke],
                )


def run(args, experiment, name, binary, config, workload):
    out = args.out / experiment / name
    cmd = [
        args.gem5,
        f"--outdir={out}",
        HERE / "run.py",
        "--binary",
        HERE / "workloads" / binary,
    ]
    cmd += (
        ["--enclave"] if args.enclave and "--no-enclave" not in config else []
    )
    cmd += [c for c in config if c != "--no-enclave"]
    cmd += ["--"] + workload
    cmd = [str(c) for c in cmd]
    if args.dry_run:
        print(" ".join(cmd))
        return name, [], True
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "log.txt", "w") as log:
        status = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT)
    rows = [
        line.split(",")[1:]
        for line in (out / "log.txt").read_text().splitlines()
        if line.startswith("RESULT,")
    ]
    if experiment == "crosscheck":
        rows = original_results(name, (out / "log.txt").read_text())
    ok = status.returncode == 0 and bool(rows)
    print(
        f"{experiment}/{name}: {'done' if ok else 'FAILED, see ' + str(out / 'log.txt')}",
        flush=True,
    )
    return name, rows, ok


EXPERIMENTS = [
    "calibrate",
    "crosscheck",
    "latency",
    "swenc",
    "deviation",
    "revoke",
]


def original_results(app, log):
    if app == "gups":
        found = re.findall(r"^Performance: ([0-9.]+) GUPS", log, re.M)
        return [
            ["gups", "original", "MUPS", f"{float(v) * 1000:.3f}"]
            for v in found
        ]
    found = re.findall(r"^(Copy|Scale|Add|Triad):\s+([0-9.]+)", log, re.M)
    valid = "Solution Validates" in log
    return (
        [["stream", "original", f"{k.lower()}_MBps", v] for k, v in found]
        if valid
        else []
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("experiment", choices=EXPERIMENTS + ["all"])
    parser.add_argument("--gem5", default=HERE.parent / "build/X86/gem5.opt")
    parser.add_argument("--out", type=Path, default=Path("m5out/edm"))
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument(
        "--enclave", action=argparse.BooleanOptionalAction, default=True
    )
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    selected = [e for e in EXPERIMENTS if args.experiment in ("all", e)]
    jobs = [(e, *r) for e in selected for r in runs(e)]
    # One pool across experiments, so no core idles while a long run finishes.
    with ThreadPoolExecutor(args.jobs) as pool:
        done = list(pool.map(lambda j: run(args, *j), jobs))
    failed = sum(not ok for _, _, ok in done)
    if not args.dry_run:
        for experiment in selected:
            with open(args.out / f"{experiment}.csv", "w", newline="") as f:
                writer = csv.writer(f, lineterminator="\n")
                writer.writerow(
                    ["run", "experiment", "config", "metric", "value"]
                )
                for job, (name, rows, _) in zip(jobs, done):
                    if job[0] == experiment:
                        writer.writerows([name, *row] for row in rows)
    print(f"{len(jobs) - failed} of {len(jobs)} runs succeeded")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
