#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Bounded kernel probes using the xv6 port and the shared CVA6 platform."""

import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

import cva6
from rv64 import TRACE, require
from sim_common import ROOT, digest, hashes, relative, run_sim, save, version
import xv6

TIMER = xv6.PORT / "timer_probe.patch"
PERMISSIONS = [xv6.PORT / "permissions.c", xv6.PORT / "permissions.S"]
TOPS = {"timer": "xv6_timer_tb", "permissions": "firmware_tb"}
SYMBOLS = {"timer": ("machine", "forward", "kernelvec", "kerneltrap", "clockintr", "wakeup", "ticks",
                     "timer_rearm"),
           "permissions": ("fault", "denied_store", "check_faults", "mappages", "tables")}


def build(case, work):
    archive = xv6.fetch()
    cc = os.getenv("RISCV_CC") or shutil.which("riscv64-elf-gcc") or "riscv64-unknown-elf-gcc"
    require(cc.endswith("gcc") and shutil.which(cc), "set RISCV_CC to RISC-V ELF GCC")
    make = shutil.which("gmake") or "make"
    work.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=xv6.BUILD) as tmp:
        tree = xv6.unpack(archive, Path(tmp))
        if case == "timer":
            env = dict(os.environ, GIT_CEILING_DIRECTORIES=tmp)
            for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
                env.pop(key, None)
            subprocess.run(["git", "apply", "--no-index", TIMER], cwd=tree, env=env, check=True)
            inputs = [TIMER]
        else:
            inputs = PERMISSIONS
            shutil.copyfile(inputs[0], tree / "kernel/main.c")
            with (tree / "kernel/machine.S").open("ab") as machine:
                machine.write(inputs[1].read_bytes())
        subprocess.run([make, "-s", "-j4", "QEMU=true", f"TOOLPREFIX={cc[:-3]}",
                        "UPROGS=", "kernel/kernel", "fs.img"], cwd=tree, check=True)
        kernel, disk = tree / "kernel/kernel", tree / "fs.img"
        data, memory = xv6.layout(kernel.read_bytes(), disk.read_bytes())
        shutil.copyfile(kernel, work / "kernel.elf")
        image = work / "ram.hex"
        image.write_text("".join(f"{word:016x}\n" for word, in struct.iter_unpack("<Q", data)))
        symbols = {}
        listing = subprocess.check_output([cc[:-3] + "nm", kernel], text=True)
        for line in listing.splitlines():
            if line.split()[-1] in SYMBOLS[case]:
                address, _, name = line.split()
                symbols[name] = int(address, 16)
        require(set(symbols) == set(SYMBOLS[case]), "missing probe labels")
        if case == "permissions":
            require(symbols["fault"] % 4 == 0, "unaligned stvec handler")
        return {"revision": xv6.REVISION, "archive_sha256": digest(archive),
                "inputs": hashes([*xv6.INPUTS, *inputs]), "toolchain": version(cc),
                "layout": memory, "symbols": symbols, "programs": [],
                "build": "gmake -s -j4 QEMU=true TOOLPREFIX=" + Path(cc).name[:-3] +
                         " UPROGS= kernel/kernel fs.img", "linker": version(cc[:-3] + "ld"),
                "kernel_sha256": digest(kernel), "fs_sha256": digest(disk),
                "image_sha256": digest(image)}


def run(case, seed, limit):
    work = xv6.WORK.with_name("xv6-" + case)
    firmware = build(case, work)
    cva6.sources(True)
    cva6.prepare()
    listing, csr = cva6.vector_mux_files(work)
    top = cva6.SIM / (TOPS[case] + ".sv")
    inputs = [top, listing, csr, cva6.PIN, cva6.DESIGN / "build.json",
              ROOT / "tools/xv6_probe.py", ROOT / "tools/cva6.py",
              *(cva6.SIM / name for name in ("core.svh", "config.svh", "axi_ram.svh", "io_devices.svh"))]
    exe = shutil.which(os.getenv("KIRIMASIM", "kirimasim"))
    require(exe, "set KIRIMASIM to the kirimasim executable")
    cmd = [str(Path(exe).resolve()), "--single-unit", "--top=" + TOPS[case], "--timescale=1ns/1ps",
           "+define+SYNTHESIS", "+define+CVA6_XV6", "+define+CVA6_TIMER", "+define+CVA6_IO",
           "+define+CVA6_PLATFORM", "--state=4", f"--seed={seed}", "--tier=vm",
           "--cache-dir=../cache", "-f", listing.name, relative(top, work)]
    result = {"test": "xv6-" + case, "configuration": "fpga_linux_cv64a6 RV64, FpgaEn=0, hart 0, "
              "direct vector mux, non-idempotent UART, PLIC and CLINT, one tick per cycle",
              "revisions": {k: v["revision"] for k, v in cva6.LOCK["repositories"].items()},
              "inputs": hashes(inputs), "firmware": firmware,
              "seed": seed, "command": ["kirimasim", *cmd[1:]], "simulator": version(exe),
              "wall_limit": limit}
    for name in (TRACE, "run.json", "result.json"):
        (work / name).unlink(missing_ok=True)
    result.update(run_sim(cmd, work, limit))
    result["events_sha256"] = digest(work / "events.log")
    result["commit_sha256"] = digest(work / TRACE) if (work / TRACE).exists() else None
    save(work / "run.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=TOPS)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--wall-limit", type=int, default=600)
    args = parser.parse_args()
    try:
        run(args.case, args.seed, args.wall_limit)
    except (OSError, ValueError) as exc:
        sys.exit(str(exc))
