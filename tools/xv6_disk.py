#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Run the xv6 disk or interactive shell workload on the shared CVA6 platform."""

import argparse
import os
from pathlib import Path
import shutil
import sys

import cva6
from rv64 import TRACE, require
from sim_common import ROOT, digest, hashes, load, relative, run_sim, save, version
import xv6


def run(seed, limit, tier, *, shell=False):
    work = xv6.SHELL_WORK if shell else xv6.DISK_WORK
    xv6.build(probe=not shell, shell=shell)
    cva6.sources(True)
    cva6.prepare()
    listing, csr = cva6.vector_mux_files(work)
    top = cva6.SIM / ("firmware_tb.sv" if shell else "xv6_tb.sv")
    devices = "xv6_serial.svh" if shell else "io_devices.svh"
    mode = "CVA6_XV6_SHELL" if shell else "CVA6_XV6_DISK"
    inputs = [top, listing, csr, cva6.PIN, cva6.DESIGN / "build.json",
              ROOT / "tools/xv6_disk.py", ROOT / "tools/cva6.py",
              *(cva6.SIM / name for name in ("core.svh", "config.svh", "axi_ram.svh", devices))]
    exe = shutil.which(os.getenv("KIRIMASIM", "kirimasim"))
    require(exe, "set KIRIMASIM to the kirimasim executable")
    cmd = [str(Path(exe).resolve()), "--single-unit", "--top=" + top.stem, "--timescale=1ns/1ps",
           "+define+SYNTHESIS", "+define+CVA6_XV6", "+define+CVA6_TIMER", "+define+CVA6_IO",
           "+define+CVA6_PLATFORM", "+define+" + mode, "--state=4", f"--seed={seed}",
           f"--tier={tier}", "--cache-dir=../cache", "-f", listing.name, relative(top, work)]
    result = {"test": work.name, "configuration": "fpga_linux_cv64a6 RV64, FpgaEn=0, hart 0, "
              "direct vector mux, non-idempotent UART, PLIC and CLINT, one tick per cycle",
              "revisions": {k: v["revision"] for k, v in cva6.LOCK["repositories"].items()},
              "inputs": hashes(inputs), "firmware": load(work / "build.json"),
              "seed": seed, "command": ["kirimasim", *cmd[1:]], "simulator": version(exe),
              "wall_limit": limit}
    for name in (TRACE, "before.hex", "after.hex", "run.json", "result.json"):
        (work / name).unlink(missing_ok=True)
    save(work / "inputs.json", result)
    result.update(run_sim(cmd, work, limit))
    result["outputs"] = hashes(work / name for name in
                               ("events.log", TRACE, "before.hex", "after.hex") if (work / name).exists())
    save(work / "run.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--shell", action="store_true")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--tier", choices=("vm", "native"), default="vm")
    parser.add_argument("--wall-limit", type=int, default=7200)
    args = parser.parse_args()
    try:
        run(args.seed, args.wall_limit, args.tier, shell=args.shell)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
