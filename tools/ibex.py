#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Fetch, build, run and check the Ibex regressions. Requires Python 3.11+."""

import argparse
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tomllib

import uvm_source
from ibex_check import CASES, IPC, TASKS, VERIFY, evaluate, verification
from sim_common import ROOT, digest, hashes, load, pinned_files, relative, run_sim, save, version

BUILD = ROOT / "build/ibex"
FW = ROOT / "firmware/ibex"
BUS = ROOT / "rtl/ibex/soc_bus.sv"
SIM = ROOT / "sim/ibex"
PIN = ROOT / "rtl/ibex/sources.toml"
SOURCES = tomllib.loads(PIN.read_text())
RTL = BUILD / "rtl" / SOURCES["revision"]
BASE, ENTRY, SIZE = 0x100000, 0x100080, 256 * 1024
FLAGS = {"hello": [], "nonzero": ["-DNONZERO"], "spin": ["-DSPIN"], "timer": []}
SUITES = {"m0": ("bus", "hello", "nonzero", "spin"), "m1": ("timer_bus", "timer"),
          "m2": ("task",), "m3": ("preempt", "blocked"), "m4": tuple(IPC),
          "m5": ("uart_bus", "uart"), "m6": VERIFY}
UNITS = {"bus": "bus_tb", "timer_bus": "timer_tb", "uart_bus": "uart_tb"}
RTOS = FW / "freertos"
KERNEL = tomllib.loads((RTOS / "sources.toml").read_text())
KERNEL_DIR = BUILD / "kernel" / KERNEL["revision"]


def sources(download=False, local=None):
    return pinned_files(SOURCES, "rtl", RTL, download, local)


def freertos(case, work):
    port = KERNEL_DIR / "portable/GCC/RISC-V"
    includes = [RTOS, KERNEL_DIR / "include", port,
                port / "chip_specific_extensions/RISCV_MTIME_CLINT_no_extensions"]
    app = "ipc.c" if case in IPC else "app.c"
    if case == "uart" or case in VERIFY:
        app = "uart.c"
    files = [RTOS / name for name in ("vectors.S", "runtime.c", app)]
    files.extend(KERNEL_DIR / name for name in ("list.c", "tasks.c", "queue.c"))
    files.extend([port / "port.c", port / "portASM.S"])
    flags = ["-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections"]
    flags.extend("-I" + relative(p, work) for p in includes)
    if case in ("preempt", "blocked"):
        flags.append("-DPREEMPT")
    if case in IPC:
        flags.append("-DIPC_" + case.upper())
    if case == "uart" or case in VERIFY:
        flags.append("-DUART_TEST")
    if case in VERIFY:
        flags.append("-DVERIFY_UART")
    return flags, files


def ram_image(elf, symbols):
    """Extract linked PT_LOAD segments at physical addresses, including vectors."""
    header = struct.unpack_from("<16sHHIIIIIHHHHHH", elf)
    ident, kind, machine, _, entry, offset = header[:6]
    stride, count = header[9:11]
    if (ident[:7] != b"\x7fELF\x01\x01\x01" or kind != 2 or machine != 243 or
            entry != ENTRY or symbols["_start"] != ENTRY or stride != 32):
        raise ValueError("expected little-endian RISC-V ELF32 executable at 0x00100080")
    mem = bytearray(SIZE)
    regions = []
    executable = False
    for i in range(count):
        typ, pos, vaddr, addr, size, span, flags, _ = struct.unpack_from(
            "<8I", elf, offset + stride * i)
        if typ != 1 or not span:
            continue
        end = addr + span
        if (addr != vaddr or addr < BASE or end > BASE + SIZE or size > span or
                pos + size > len(elf) or any(addr < hi and end > lo for lo, hi in regions)):
            raise ValueError("invalid or overlapping load segment")
        regions.append((addr, end))
        if flags & 1 and addr <= ENTRY and ENTRY + 4 <= addr + size:
            executable = True
        mem[addr - BASE:addr - BASE + size] = elf[pos:pos + size]
    if not executable:
        raise ValueError("reset entry has no executable bytes")
    lo, hi = symbols["__bss_start"], symbols["__bss_end"]
    if not ENTRY < lo <= hi <= BASE + SIZE - 4096 or symbols["__stack_top"] != BASE + SIZE:
        raise ValueError("invalid BSS or stack placement")
    # A broken startup must fail even when the simulator normally initializes RAM to zero.
    mem[lo - BASE:hi - BASE] = b"\xa5" * (hi - lo)
    return "".join(f"{w:08x}\n" for w, in struct.iter_unpack("<I", mem))


def build(case, cc):
    work = BUILD / case
    work.mkdir(parents=True, exist_ok=True)
    inputs = [FW / "link.ld", FW / "start.S"]
    if case in TASKS:
        opts, extra = freertos(case, work)
        inputs.extend(extra)
    else:
        opts = FLAGS[case]
        inputs.extend([FW / "vectors.S", FW / "m1.c"] if case == "timer" else [FW / "m0.c"])
    linker, *files = [relative(x, work) for x in inputs]
    isa = "rv32i_zicsr" if case == "timer" or case in TASKS else "rv32i"
    cmd = [cc, f"-march={isa}", "-mabi=ilp32", "-Os", "-mno-relax", "-msmall-data-limit=0",
           "-ffreestanding", "-fno-builtin", "-nostdlib", "-T", linker,
           *opts, *files, "-o", "firmware.elf"]
    if case in TASKS:
        cmd.append("-lgcc")
        inputs.extend([RTOS / "sources.toml", *sorted(RTOS.glob("*.h"))])
    subprocess.run(cmd, cwd=work, check=True)
    nm = subprocess.check_output([cc, "-print-prog-name=nm"], text=True).strip()
    lines = subprocess.check_output([nm, "--defined-only", "firmware.elf"], cwd=work,
                                    text=True).splitlines()
    symbols = {name: int(address, 16) for address, _, name in (s.split() for s in lines)}
    if isa.endswith("zicsr") and (symbols["vectors"] != BASE or symbols["timer_vector"] != BASE + 28):
        raise ValueError("incorrect Ibex vector layout")
    if (case == "uart" or case in VERIFY) and symbols["external_vector"] != BASE + 44:
        raise ValueError("incorrect external vector")
    elf = work / "firmware.elf"
    image = work / "ram.hex"
    image.write_text(ram_image(elf.read_bytes(), symbols))
    save(work / "build.json", {
        "case": case, "command": cmd, "toolchain": version(cc),
        "kernel_revision": KERNEL["revision"] if case in TASKS else None,
        "source_sha256": hashes(inputs), "elf_sha256": digest(elf),
        "image_sha256": digest(image), "symbols": symbols,
        "first_word": image.read_text().splitlines()[32],
    })


def run(case, args, rtl):
    work = BUILD / case
    work.mkdir(parents=True, exist_ok=True)
    for name in ("result.json", "run.json", "console.log"):
        (work / name).unlink(missing_ok=True)
    unit = case in UNITS
    firmware = None if unit else load(work / "build.json")
    if firmware and (firmware["case"] != case or firmware["image_sha256"] != digest(work / "ram.hex")
                     or firmware["elf_sha256"] != digest(work / "firmware.elf")
                     or firmware["source_sha256"] != hashes(ROOT / p for p in firmware["source_sha256"])):
        raise ValueError(f"{case}: stale firmware, rebuild it")
    top = UNITS.get(case, "soc_tb")
    files = [SIM / (top + ".sv"), BUS, BUS.with_name("uart.sv")]
    exe = shutil.which(args.sim)
    if not exe:
        raise ValueError("set KIRIMASIM to the kirimasim executable")
    exe = str(Path(exe).resolve())
    extra = []
    if case in VERIFY:
        (work / "coverage.json").unlink(missing_ok=True)
        src = relative(uvm_source.SRC, work)
        extra = ["--timescale=1ns/1ps", "+define+UVM_NO_DPI", "+define+SOC_VERIFY",
                 "+incdir+" + src, src + "/uvm_pkg.sv", "--coverage=coverage.json",
                 "--code-coverage=assertion", "--coverage-scope=soc_tb"]
    cmd = [exe, "--single-unit", f"--top={top}", "--state=4", f"--seed={args.seed}",
           "--tier=vm" if unit or case in VERIFY else f"--tier={args.tier}", "--cache-dir=../cache", *extra,
           *[relative(p, work) for p in files + ([] if unit else rtl)], f"+cycles={args.cycles}"]
    if case in ("preempt", "blocked"):
        cmd.append(f"+progress={firmware['symbols']['progress']:08x}")
    if case == "blocked":
        cmd.append("+mask_timer")
    if case == "uart" or case in VERIFY:
        cmd.append("+uart_test")
    if case in VERIFY:
        files.extend([SIM / "verification.svh", ROOT / "tools/uvm_source.py"])
        for key in ("high", "low", "recovered"):
            cmd.append(f"+{key}={firmware['symbols']['uart_' + key]:08x}")
        if case != "verify":
            cmd.append(f"+{case}_once")
    if not unit:
        files.append(SIM / "uart_driver.svh")
    record = {"test": case, "simulator": version(exe), "command": cmd,
              "configuration": "bus" if unit else "Ibex RV32, RV32M=0, WritebackStage=0, hart 0",
              "seed": args.seed, "cycle_limit": args.cycles, "firmware": firmware,
              "inputs": hashes(files + [PIN]), "rtl_revision": None if unit else SOURCES["revision"]}
    print(f"running {case} ({record['simulator']})", flush=True)
    record.update(run_sim(cmd, work, args.wall_limit))
    if case in VERIFY:
        coverage = work / "coverage.json"
        record.update(uvm_revision=uvm_source.REVISION,
                      coverage_sha256=digest(coverage) if coverage.is_file() else None)
    record["events_sha256"] = digest(work / "events.log")
    save(work / "run.json", record)


def check(case):
    work = BUILD / case
    (work / "result.json").unlink(missing_ok=True)
    record = load(work / "run.json")
    events = work / "events.log"
    if record["test"] != case or record["events_sha256"] != digest(events):
        raise ValueError(f"{case}: mismatched event log")
    if record["inputs"] != hashes(ROOT / p for p in record["inputs"]):
        raise ValueError(f"{case}: design changed since simulation")
    if case not in UNITS and (record["firmware"] != load(work / "build.json") or
                          record["firmware"]["image_sha256"] != digest(work / "ram.hex")):
        raise ValueError(f"{case}: image changed since simulation")
    result, console = evaluate(record, events.read_text())
    if case in VERIFY:
        coverage = work / "coverage.json"
        if not record.get("coverage_sha256") or digest(coverage) != record["coverage_sha256"]:
            raise ValueError("missing or modified coverage")
        verification(case, result, events.read_text(), load(coverage))
    (work / "console.log").write_bytes(console)
    save(work / "result.json", {**record, **result})
    print(f"{case}: {result['verdict']} (expected {result['expected']}, "
          f"observed {result['observed']}, {result['last_event']})")
    if console:
        print(console.decode("ascii", errors="backslashreplace"), end="")
    if result["verdict"] != "PASS":
        print(f"see {work}/result.json and stderr.log", file=sys.stderr)
    return result["verdict"] == "PASS"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fetch", "build", "run", "check", "all"))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--case", choices=CASES)
    group.add_argument("--suite", choices=SUITES, default="m0")
    parser.add_argument("--source", type=Path, default=os.getenv("IBEX_SOURCE"))
    parser.add_argument("--cc", default=os.getenv("RISCV_CC") or
                        ("riscv64-elf-gcc" if shutil.which("riscv64-elf-gcc") else "riscv64-unknown-elf-gcc"))
    parser.add_argument("--sim", default=os.getenv("KIRIMASIM", "kirimasim"))
    parser.add_argument("--tier", choices=("vm", "native"), default="native")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--cycles", type=int)
    parser.add_argument("--wall-limit", type=int, default=180)
    args = parser.parse_args()
    cases = [args.case] if args.case else SUITES[args.suite]
    if args.cycles is None:
        args.cycles = 60000 if TASKS.intersection(cases) else 2048
    if not 0 < args.cycles < 2**32 or args.wall_limit <= 0:
        parser.error("invalid cycle or wall limit")
    if args.action != "check" and set(VERIFY).intersection(cases):
        uvm_source.prepare(args.action in ("all", "fetch"))
    if args.action != "check" and TASKS.intersection(cases):
        pinned_files(KERNEL, "files", KERNEL_DIR, args.action in ("all", "fetch"))
    if args.action == "fetch" or (args.action in ("all", "run") and any(c not in UNITS for c in cases)):
        rtl = sources(args.action != "run", args.source)
        print(f"verified {len(rtl)} files at {SOURCES['revision']}")
    else:
        rtl = []
    if args.action in ("build", "all"):
        for case in cases:
            if case not in UNITS:
                build(case, args.cc)
    if args.action in ("run", "all"):
        for case in cases:
            run(case, args, rtl)
    if args.action in ("check", "all"):
        verdicts = [check(case) for case in cases]
        if "preempt" in cases and "blocked" in cases:
            if digest(BUILD / "preempt/ram.hex") != digest(BUILD / "blocked/ram.hex"):
                raise ValueError("M3 must run the same image with and without timer masking")
        if set(VERIFY).issubset(cases) and len({digest(BUILD / c / "ram.hex") for c in VERIFY}) != 1:
            raise ValueError("M6 must use the same image for control and fault injections")
        return int(not all(verdicts))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError, KeyError, struct.error) as exc:
        sys.exit(f"ibex: {exc}")
