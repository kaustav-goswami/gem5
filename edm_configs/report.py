#!/usr/bin/env python3
"""Turn the sweep's CSV files into tables, or compare two sets of them.

python3 edm_configs/report.py m5out/edm                  # Markdown tables
python3 edm_configs/report.py m5out/edm --compare edm_configs/results
"""

import argparse
import csv
import sys
from pathlib import Path

EXPERIMENTS = [
    "calibrate",
    "crosscheck",
    "latency",
    "swenc",
    "deviation",
    "revoke",
]


def load(directory, experiment):
    """Return {run: {metric: value}} in file order."""
    path = directory / f"{experiment}.csv"
    runs = {}
    if path.exists():
        with open(path) as f:
            for row in csv.DictReader(f):
                runs.setdefault(row["run"], {})[row["metric"]] = float(
                    row["value"]
                )
    return runs


def table(header, rows):
    out = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out) + "\n"


def ratio(value, base):
    return f"{value / base:.2f}x" if base else "-"


def report(directory):
    data = {e: load(directory, e) for e in EXPERIMENTS}

    cal = data["calibrate"]
    if cal:
        keys = ["read_MBps", "write_MBps", "latency_ns"]
        rows = [
            [name] + [f"{m[k]:.1f}" for k in keys]
            for name, m in cal.items()
            if name.startswith("xbar")
        ]
        print("## Calibration: native, one DDR4-2400 channel (19200 MB/s)\n")
        print(table(["run", "read MB/s", "write MB/s", "latency ns"], rows))
        keys = ["copy_MBps", "scale_MBps", "add_MBps", "triad_MBps"]
        rows = [
            [name] + [f"{m[k]:.1f}" for k in keys]
            for name, m in cal.items()
            if name.startswith("stream")
        ]
        print(table(["run", "copy", "scale", "add", "triad"], rows))

    lat = data["latency"]
    if "native" in lat:
        keys = ["read_MBps", "write_MBps", "latency_ns"]
        rows = [[name] + [f"{lat[name][k]:.1f}" for k in keys] for name in lat]
        print("## Pointer chase and sequential access (4 MiB)\n")
        print(table(["run", "read MB/s", "write MB/s", "latency ns"], rows))

    sw = data["swenc"]
    if "stream-native" in sw:
        keys = ["copy_MBps", "scale_MBps", "add_MBps", "triad_MBps"]
        base = sw["stream-native"]
        rows = [
            [name[len("stream-") :]]
            + [f"{m[k]:.1f}" for k in keys]
            + [ratio(m["runtime_ns"], base["runtime_ns"])]
            for name, m in sw.items()
            if name.startswith("stream-")
        ]
        print("## STREAM kernels, software encryption (MB/s)\n")
        print(table(["run", "copy", "scale", "add", "triad", "runtime"], rows))
    if "gups-native" in sw:
        base = sw["gups-native"]["MUPS"]
        rows = [
            [name[len("gups-") :], f"{m['MUPS']:.3f}", ratio(base, m["MUPS"])]
            for name, m in sw.items()
            if name.startswith("gups-")
        ]
        print("## GUPS, software encryption\n")
        print(table(["run", "MUPS", "slowdown"], rows))

    dev = data["deviation"]
    for app in ("stream", "gups"):
        zero = f"{app}-r2-t0-i0"
        if zero not in dev:
            continue
        base = dev[zero]["runtime_ns"]
        rows = []
        for name, m in dev.items():
            if not name.startswith(app + "-"):
                continue
            records, trap, interval = (p[1:] for p in name.split("-")[1:])
            delay = m.get("detect_delay_ns")
            rows.append(
                [
                    interval,
                    records,
                    trap,
                    int(m.get("checks", 0)),
                    f"{m['ns_per_check']:.0f}" if "ns_per_check" in m else "-",
                    ratio(m["runtime_ns"], base),
                    f"{delay / 1000:.1f}" if delay is not None else "-",
                ]
            )
        print(f"## Deviation checks, {app.upper()}\n")
        print(
            table(
                [
                    "interval (accesses)",
                    "sharers",
                    "trap",
                    "checks",
                    "ns/check",
                    "runtime",
                    "detect delay (us)",
                ],
                rows,
            )
        )

    rev = data["revoke"]
    rows = []
    for name, m in rev.items():
        if not name.endswith("-revoke1"):
            continue
        app, size, _ = name.split("-")
        base = rev.get(name[:-1] + "0", {}).get("runtime_ns")
        rows.append(
            [
                app,
                size,
                f"{m['revoke_ns'] / 1e6:.3f}",
                f"{m['stall_ns'] / 1e6:.3f}",
                ratio(m["runtime_ns"], base),
            ]
        )
    if rows:
        print("## Revocation (chunk 64 B)\n")
        print(
            table(
                ["app", "data", "revoke ms", "app stall ms", "runtime"], rows
            )
        )


def compare(directory, reference, tolerance):
    bad = total = 0
    for experiment in EXPERIMENTS:
        got, want = load(directory, experiment), load(reference, experiment)
        for run, metrics in want.items():
            for metric, value in metrics.items():
                total += 1
                other = got.get(run, {}).get(metric)
                if other is None or abs(other - value) > tolerance * abs(
                    value
                ):
                    bad += 1
                    print(f"{experiment}/{run}/{metric}: {other} != {value}")
    print(f"{total - bad} of {total} values match")
    return 1 if bad or not total else 0


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    parser.add_argument("--compare", type=Path, help="reference CSV directory")
    parser.add_argument(
        "--tolerance",
        type=float,
        default=0.0,
        help="allowed relative difference, default exact",
    )
    args = parser.parse_args()
    if args.compare:
        return compare(args.directory, args.compare, args.tolerance)
    report(args.directory)
    return 0


if __name__ == "__main__":
    sys.exit(main())
