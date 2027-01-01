#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Run the bounded xv6 startup probe in kirimasim."""

import argparse
import os
from pathlib import Path
import shutil
import sys

import cva6
from rv64 import BASE, TIMER_START, TRACE, require
from sim_common import ROOT, digest, hashes, load, relative, run_sim, save, version
import xv6
from xv6 import WORK

BANNER = b"\nxv6 kernel is booting\n\n"


def check_banner(events, trace):
    lines = events.splitlines()
    markers = [line.split()[1:] for line in lines if line.startswith("XV6 ")]
    require([m[0] for m in markers] == ["release", "timer", "banner"], "missing startup marker")
    release, timer, banner = markers
    require(release[1:] == [f"{BASE:016x}", str(xv6.RAM_END - BASE)], "wrong RAM layout")
    cycle, sample, deadline = int(timer[1]), int(timer[2], 16), int(timer[3], 16)
    require(TIMER_START <= sample < TIMER_START + cycle and deadline == sample + 1000000,
            "unexpected timer programming")
    tx = [line.split()[2:] for line in lines if line.startswith("IO tx ")]
    require(bytes(int(char, 16) for _, char in tx) == BANNER, "wrong UART banner")
    require(cycle < int(tx[0][0]) and int(tx[-1][0]) < int(banner[1]), "unexpected event order")
    require("CVA6 exit" not in events, "firmware exited unexpectedly")
    commits = [line.split() for line in trace.splitlines()]
    require(commits and commits[0][:2] == ["3", f"0x{BASE:016x}"], "wrong M entry")
    transition = next((n for n, row in enumerate(commits) if row[0] == "1"), 0)
    require(transition > 0 and commits[transition - 1][2] == "(0x30200073)" and
            all(row[0] == "3" for row in commits[:transition]) and
            all(row[0] == "1" for row in commits[transition:]), "expected MRET to S")
    return {"uart": BANNER.decode(), "cycles": int(banner[1]), "mtime": sample,
            "mtimecmp": deadline, "supervisor_entry": commits[transition][1],
            "retired": len(commits), "last_event": "UART banner acknowledged"}


def run(seed, limit):
    xv6.build()
    cva6.sources(True)
    cva6.prepare()
    listing, csr = cva6.vector_mux_files(WORK)
    top = cva6.SIM / "xv6_tb.sv"
    inputs = [top, listing, csr, cva6.PIN, cva6.DESIGN / "build.json",
              ROOT / "tools/xv6_run.py", ROOT / "tools/cva6.py",
              *(cva6.SIM / name for name in ("core.svh", "config.svh", "axi_ram.svh", "io_devices.svh"))]
    exe = shutil.which(os.getenv("KIRIMASIM", "kirimasim"))
    require(exe, "set KIRIMASIM to the kirimasim executable")
    cmd = [str(Path(exe).resolve()), "--single-unit", "--top=xv6_tb", "--timescale=1ns/1ps",
           "+define+SYNTHESIS", "+define+CVA6_XV6", "+define+CVA6_TIMER", "+define+CVA6_IO",
           "+define+CVA6_PLATFORM", "--state=4", f"--seed={seed}", "--tier=vm",
           "--cache-dir=../cache", "-f", listing.name, relative(top, WORK)]
    result = {"test": "xv6-banner", "configuration": "fpga_linux_cv64a6 RV64, FpgaEn=0, hart 0, "
              "direct vector mux, non-idempotent UART, PLIC and CLINT, one tick per cycle",
              "revisions": {k: v["revision"] for k, v in cva6.LOCK["repositories"].items()},
              "inputs": hashes(inputs), "firmware": load(WORK / "build.json"),
              "seed": seed, "command": ["kirimasim", *cmd[1:]], "simulator": version(exe),
              "wall_limit": limit, "verdict": "FAIL"}
    trace = WORK / TRACE
    path = WORK / "result.json"
    path.unlink(missing_ok=True)
    trace.unlink(missing_ok=True)
    result.update(run_sim(cmd, WORK, limit))
    events = WORK / "events.log"
    result["events_sha256"] = digest(events)
    if trace.exists():
        result["commit_sha256"] = digest(trace)
    try:
        require(not result["host_timeout"] and result["returncode"] == 0, "kirimasim failed or timed out")
        require(trace.exists(), "missing trace")
        result.update(check_banner(events.read_text(), trace.read_text()))
        result["verdict"] = "PASS"
    except (ValueError, IndexError) as exc:
        result["error"] = str(exc)
        result["last_event"] = (events.read_text().splitlines() or ["start"])[-1]
    save(path, result)
    require(result["verdict"] == "PASS", f"xv6 startup failed, see {path}")
    print(f"xv6 banner: PASS at cycle {result['cycles']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--wall-limit", type=int, default=180)
    args = parser.parse_args()
    try:
        run(args.seed, args.wall_limit)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
