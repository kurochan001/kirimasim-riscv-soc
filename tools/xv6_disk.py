#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Audit the reserved disk on either side of kinit and through Sv39."""

import argparse
import os
from pathlib import Path
import shutil
import sys

import cva6
from rv64 import TRACE, require
from sim_common import ROOT, digest, hashes, load, relative, run_sim, save, version
import xv6
from xv6 import DISK_WORK as WORK


def run(seed, limit, tier):
    xv6.build(probe=True)
    cva6.sources(True)
    cva6.prepare()
    listing, csr = cva6.vector_mux_files(WORK)
    top = cva6.SIM / "xv6_tb.sv"
    inputs = [top, listing, csr, cva6.PIN, cva6.DESIGN / "build.json",
              ROOT / "tools/xv6_disk.py", ROOT / "tools/cva6.py",
              *(cva6.SIM / name for name in ("core.svh", "config.svh", "axi_ram.svh", "io_devices.svh"))]
    exe = shutil.which(os.getenv("KIRIMASIM", "kirimasim"))
    require(exe, "set KIRIMASIM to the kirimasim executable")
    cmd = [str(Path(exe).resolve()), "--single-unit", "--top=xv6_tb", "--timescale=1ns/1ps",
           "+define+SYNTHESIS", "+define+CVA6_XV6", "+define+CVA6_TIMER", "+define+CVA6_IO",
           "+define+CVA6_PLATFORM", "+define+CVA6_XV6_DISK", "--state=4", f"--seed={seed}",
           f"--tier={tier}", "--cache-dir=../cache", "-f", listing.name, relative(top, WORK)]
    result = {"test": "xv6-disk", "configuration": "fpga_linux_cv64a6 RV64, FpgaEn=0, hart 0, "
              "direct vector mux, non-idempotent UART, PLIC and CLINT, one tick per cycle",
              "revisions": {k: v["revision"] for k, v in cva6.LOCK["repositories"].items()},
              "inputs": hashes(inputs), "firmware": load(WORK / "build.json"),
              "seed": seed, "command": ["kirimasim", *cmd[1:]], "simulator": version(exe),
              "wall_limit": limit}
    for name in (TRACE, "before.hex", "after.hex", "run.json", "result.json"):
        (WORK / name).unlink(missing_ok=True)
    save(WORK / "inputs.json", result)
    result.update(run_sim(cmd, WORK, limit))
    result["outputs"] = hashes(WORK / name for name in
                               ("events.log", TRACE, "before.hex", "after.hex") if (WORK / name).exists())
    save(WORK / "run.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--tier", choices=("vm", "native"), default="vm")
    parser.add_argument("--wall-limit", type=int, default=7200)
    args = parser.parse_args()
    try:
        run(args.seed, args.wall_limit, args.tier)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
