#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Measure the fixed M7a-2 image in alternating minimal and shared configurations."""

from datetime import date
import os
import platform
from statistics import median
import subprocess
import sys

from cva6 import BUILD
from rv64 import TIMED, require
from sim_common import ROOT, load, save

BASELINE = ROOT / "docs/results/cva6-m7a-2.json"
OUTPUT = BUILD / "performance.json"
ORDER = TIMED * 3
FIELDS = ("cycles", "startup_seconds", "ram_init_seconds", "reset_seconds", "execution_seconds",
          "cycles_per_second", "max_rss_bytes")


def summarize(runs, reference):
    require(tuple(r["test"] for r in runs) == ORDER, "missing or reordered benchmark runs")
    for run in runs:
        require(run["verdict"] == "PASS" and run["console"] == "HELLO64\n", "failed workload")
        require(run["firmware"]["image_sha256"] == reference["firmware"]["image_sha256"] and
                run["commit_sha256"] == reference["commit_sha256"], "workload or retirement changed")
        require(run["simulator"] == runs[0]["simulator"] and run["revisions"] == runs[0]["revisions"]
                and run["seed"] == 0 and "--tier=vm" in run["command"] and "--state=4" in run["command"],
                "inconsistent simulation settings")
        require(all(run[k] > 0 for k in FIELDS), "invalid benchmark measurement")
        require(run["cycles_per_second"] == round(run["cycles"] / run["execution_seconds"], 2),
                "wrong execution interval")
    summary = {}
    for case in TIMED:
        group = [r for r in runs if r["test"] == case]
        require(len({r["events_sha256"] for r in group}) == 1, "non-repeatable device events")
        summary[case] = {field: median(r[field] for r in group) for field in FIELDS}
        summary[case]["firmware_build_seconds"] = median(r["firmware"]["build_seconds"] for r in group)
    return summary


def main():
    OUTPUT.unlink(missing_ok=True)
    runs = []
    for case in ORDER:
        subprocess.run([sys.executable, "tools/cva6.py", "all", "--case", case],
                       cwd=ROOT, check=True)
        runs.append(load(BUILD / case / "result.json"))
    summary = summarize(runs, load(BASELINE))
    system = platform.system()
    version = platform.mac_ver()[0] if system == "Darwin" else platform.release()
    save(OUTPUT, dict(date=str(date.today()), host=f"{system} {version} {platform.machine()}",
                      logical_cpus=os.cpu_count(), reproduce="make m7a-7", medians=summary, runs=runs))
    for case, stats in summary.items():
        print(f"{case} median {stats['cycles_per_second']} cycles/s")
    print("Saved build/cva6/performance.json")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError) as exc:
        sys.exit(f"cva6_perf: {exc}")
