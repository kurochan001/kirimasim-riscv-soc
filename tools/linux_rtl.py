#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Continuous RV64 OpenSBI and Linux runs on the single-hart kirimasim platform."""

import argparse
import hashlib
import os
from pathlib import Path
import secrets
import shutil
import struct
import subprocess
import sys

import cva6
import linux_boot as boot
from linux_image import WORK
from linux_qemu import commands, terminal_text, validate
from rv64 import BASE, TRACE, require
from sim_common import ROOT, hashes, load, relative, run_sim, save, version


def defines(linux):
    """Linux needs ten clocks per tick. The SBI probe keeps one."""
    names = ["SYNTHESIS", "CVA6_TIMER", "CVA6_IO", "CVA6_PLATFORM"]
    return names + ["CVA6_TIMER_DIV10"] if linux else names


def ram_hex(target, regions, end=boot.END):
    """Write every word including gaps. Do not rely on 4-state power-up values."""
    cursor = BASE
    with target.open("wb") as out:
        for address, source in [*regions, (end, None)]:
            require(cursor <= address <= end and address % 8 == 0, "invalid RAM layout")
            out.write(b"0\n" * ((address - cursor) // 8))
            if source is not None:
                data = source.read_bytes()
                data += bytes(-len(data) % 8)
                cursor = address + len(data)
                out.writelines(b"%x\n" % value for value in struct.iter_unpack("<Q", data))


def stream_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def serial(work):
    tx = bytearray()
    rx = bytearray()
    stop = False
    with (work / "events.log").open() as events:
        for line in events:
            if line.startswith("UART "):
                _, direction, cycle, data = line.split()
                (tx if direction == "tx" else rx).append(int(data, 16))
            if line.startswith("RV64 stop "):
                stop = True
    return terminal_text(tx), rx, stop


def verify(work, run, expected):
    require(not run["host_timeout"] and run["returncode"] == 0, "simulation error or timeout")
    text, rx, stopped = serial(work)
    require(stopped and rx == expected, "incomplete UART exchange")
    require("OpenSBI v" in text, "missing firmware banner")
    marker = validate(text, run["token"])
    with (work / TRACE).open() as trace:
        require(next(trace, "").startswith("3 0x0000000082100000 "), "missing reset")
        require(any(line.startswith("3 0x0000000080000000 ") for line in trace), "missing M firmware")
        require(any(line.startswith("1 0x0000000080200000 ") for line in trace), "missing S payload")
        if expected:
            require(any(line.startswith("0 0x") for line in trace), "missing user mode")
    return marker


def run(linux, limit, reuse):
    require(limit > 0, "expected positive host timeout in seconds")
    exe = shutil.which(os.getenv("KIRIMASIM", "kirimasim"))
    require(exe, "set KIRIMASIM to the kirimasim executable")
    source = (WORK if linux else WORK / "sbi-test") if reuse else boot.build(linux)
    payload = load(source / "boot.json")
    regions = boot.regions(source, linux)
    require(payload["outputs"] == hashes(p for _, p in regions), "stale boot images")
    work = cva6.BUILD / payload["test"]
    work.mkdir(exist_ok=True, parents=True)
    cva6.sources(True)
    cva6.prepare()
    listing, csr = cva6.vector_mux_files(work)
    top = cva6.SIM / "linux_tb.sv"
    token = str(100000 + secrets.randbelow(900000)) if linux else None
    expected = ("\n".join(commands(token)) + "\n").encode() if linux else b""
    require(len(expected) < 64, "input overflow")
    (work / "commands.hex").write_text("".join(f"{v:02x}\n" for v in expected.ljust(64, b"\0")))
    ram_hex(work / "ram.hex", regions)
    inputs = [top, listing, csr, cva6.PIN, cva6.DESIGN / "build.json",
              work / "ram.hex", work / "commands.hex",
              *(ROOT / "tools" / n for n in ("cva6.py", "linux_rtl.py", "linux_qemu.py", "sim_common.py")),
              *(cva6.SIM / n for n in ("config.svh", "linux_bus.svh", "linux_devices.svh"))]
    cmd = [str(Path(exe).resolve()), "--single-unit", "--top=linux_tb", "--timescale=1ns/1ps",
           *("+define+" + name for name in defines(linux)),
           "--state=4", "--seed=0", "--tier=vm", "--cache-dir=../cache", "-f", listing.name,
           relative(top, work)]
    result = {"test": work.name, "configuration": "fpga_linux_cv64a6 RV64, FpgaEn=0, hart 0, "
              "direct vector mux, 128 MiB, one tick per " + ("ten cycles" if linux else "cycle"),
              "revisions": {k: v["revision"] for k, v in cva6.LOCK["repositories"].items()},
              "inputs": hashes(inputs), "boot": payload, "token": token,
              "command": ["kirimasim", *cmd[1:]], "simulator": version(exe), "wall_limit": limit}
    for name in (TRACE, "result.json"):
        (work / name).unlink(missing_ok=True)
    save(work / "inputs.json", result)
    print("starting", work.name, "limit", limit, "seconds", flush=True)
    result.update(run_sim(cmd, work, limit))
    result["outputs"] = {name: stream_hash(work / name) for name in
                         ("events.log", "stderr.log", TRACE) if (work / name).exists()}
    try:
        result["uart_check"] = verify(work, result, expected)
        print(result["uart_check"])
    except (OSError, ValueError) as exc:
        result["error"] = str(exc)
        raise
    finally:
        save(work / "result.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sbi", action="store_true")
    parser.add_argument("--reuse", action="store_true")
    parser.add_argument("--wall-limit", type=int, default=259200)
    args = parser.parse_args()
    try:
        run(not args.sbi, args.wall_limit, args.reuse)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
