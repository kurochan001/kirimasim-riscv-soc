#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Fetch, build, run and check the Ibex regressions. Requires Python 3.11+."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time
import tomllib
from urllib.request import urlopen

from ibex_check import CASES, evaluate

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build/ibex"
FW = ROOT / "firmware/ibex"
BUS = ROOT / "rtl/ibex/soc_bus.sv"
SIM = ROOT / "sim/ibex"
PIN = ROOT / "rtl/ibex/sources.toml"
SOURCES = tomllib.loads(PIN.read_text())
RTL = BUILD / "rtl" / SOURCES["revision"]
BASE, ENTRY, SIZE = 0x100000, 0x100080, 256 * 1024
FLAGS = {"hello": [], "nonzero": ["-DNONZERO"], "spin": ["-DSPIN"], "timer": []}
SUITES = {"m0": ("bus", "hello", "nonzero", "spin"), "m1": ("timer_bus", "timer")}
UNITS = {"bus": "bus_tb", "timer_bus": "timer_tb"}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


def load(path):
    return json.loads(path.read_text())


def relative(path, work):
    return os.path.relpath(path, work)


def sources(download=False, local=None):
    """Only the 37 pinned Verilog files enter the build, even from a local cache."""
    if download:
        RTL.mkdir(parents=True, exist_ok=True)

    def resolve(item):
        target = RTL / item["path"]
        if download and not target.exists():
            if local:
                content = (local / target.name).read_bytes()
            else:
                url = "https://raw.githubusercontent.com/{repository}/{revision}/{prefix}/".format(**SOURCES)
                with urlopen(url + target.name, timeout=45) as reply:
                    content = reply.read()
            if sha256(content).hexdigest() != item["sha256"]:
                raise ValueError(f"source checksum mismatch: {target.name}")
            target.write_bytes(content)
        if digest(target) != item["sha256"]:
            raise ValueError(f"cached RTL modified: {target}")
        return target

    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(resolve, SOURCES["rtl"]))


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
    extra = ["vectors.S", "m1.c"] if case == "timer" else ["m0.c"]
    inputs = [FW / name for name in ("link.ld", "start.S", *extra)]
    linker, *files = [relative(x, work) for x in inputs]
    isa = "rv32i_zicsr" if case == "timer" else "rv32i"
    cmd = [cc, f"-march={isa}", "-mabi=ilp32", "-Os", "-mno-relax", "-msmall-data-limit=0",
           "-ffreestanding", "-fno-builtin", "-nostdlib", "-T", linker,
           *FLAGS[case], *files, "-o", "firmware.elf"]
    subprocess.run(cmd, cwd=work, check=True)
    nm = subprocess.check_output([cc, "-print-prog-name=nm"], text=True).strip()
    lines = subprocess.check_output([nm, "--defined-only", "firmware.elf"], cwd=work,
                                    text=True).splitlines()
    symbols = {name: int(address, 16) for address, _, name in (s.split() for s in lines)}
    if case == "timer" and (symbols["vectors"] != BASE or symbols["timer_vector"] != BASE + 28):
        raise ValueError("incorrect Ibex vector layout")
    elf = work / "firmware.elf"
    image = work / "ram.hex"
    image.write_text(ram_image(elf.read_bytes(), symbols))
    save(work / "build.json", {
        "case": case, "command": cmd, "toolchain": version(cc),
        "source_sha256": hashes(inputs), "elf_sha256": digest(elf),
        "image_sha256": digest(image), "symbols": symbols,
        "first_word": image.read_text().splitlines()[32],
    })


def version(exe):
    return subprocess.check_output([exe, "--version"], text=True, stderr=subprocess.STDOUT).splitlines()[0]


def hashes(paths):
    return {str(p.relative_to(ROOT)): digest(p) for p in paths}


def run_sim(cmd, work, wall_limit):
    # wait4 reports this child alone. A wedged frontend must not pass a cycle-limit test.
    start = time.monotonic()
    expired = False
    with (work / "events.log").open("wb") as log, (work / "stderr.log").open("wb") as err:
        with subprocess.Popen(cmd, cwd=work, stdout=log, stderr=err, start_new_session=True) as proc:
            while True:
                pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
                if pid:
                    break
                if time.monotonic() - start >= wall_limit:
                    expired = True
                    os.killpg(proc.pid, 9)
                    _, status, usage = os.wait4(proc.pid, 0)
                    break
                time.sleep(0.01)
            proc.returncode = os.waitstatus_to_exitcode(status)
    return {"returncode": proc.returncode, "host_timeout": expired,
            "wall_seconds": round(time.monotonic() - start, 4),
            "max_rss_bytes": usage.ru_maxrss * (1 if sys.platform == "darwin" else 1024)}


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
    files = [SIM / (top + ".sv"), BUS]
    exe = shutil.which(args.sim)
    if not exe:
        raise ValueError("set KIRIMASIM to the kirimasim executable")
    exe = str(Path(exe).resolve())
    cmd = [exe, "--single-unit", f"--top={top}", "--state=4", f"--seed={args.seed}",
           "--tier=vm" if unit else f"--tier={args.tier}", "--cache-dir=../cache",
           *[relative(p, work) for p in files + ([] if unit else rtl)], f"+cycles={args.cycles}"]
    record = {"test": case, "simulator": version(exe), "command": cmd,
              "configuration": "bus" if unit else "Ibex RV32, RV32M=0, WritebackStage=0, hart 0",
              "seed": args.seed, "cycle_limit": args.cycles, "firmware": firmware,
              "inputs": hashes(files + [PIN]), "rtl_revision": None if unit else SOURCES["revision"]}
    print(f"running {case} ({record['simulator']})", flush=True)
    record.update(run_sim(cmd, work, args.wall_limit))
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
    parser.add_argument("--cycles", type=int, default=2048)
    parser.add_argument("--wall-limit", type=int, default=180)
    args = parser.parse_args()
    if not 0 < args.cycles < 2**32 or args.wall_limit <= 0:
        parser.error("invalid cycle or wall limit")
    cases = [args.case] if args.case else SUITES[args.suite]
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
        return int(not all([check(case) for case in cases]))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError, KeyError, struct.error) as exc:
        sys.exit(f"ibex: {exc}")
