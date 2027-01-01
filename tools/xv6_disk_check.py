#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Verify the live physical snapshots and xv6's retired Sv39 loads."""

import argparse
from hashlib import sha256
from pathlib import Path
import sys

from rv64 import BASE, TRACE, require
from sim_common import ROOT, digest, hashes, load, save
from xv6 import DISK_WORK as WORK, PHYSTOP, RAM_END
from xv6_run import BANNER


def snapshot_hash(lines):
    data = sha256()
    size = 0
    for line in lines:
        word = line.strip()
        require(len(word) == 16 and all(c in "0123456789abcdefABCDEF" for c in word),
                "invalid snapshot word")
        data.update(int(word, 16).to_bytes(8, "little"))
        size += 8
    require(size == RAM_END - PHYSTOP, "incomplete snapshot")
    return data.hexdigest()


def trace_hash(lines, symbols):
    order = ["snapshot", "kinit", "snapshot", "kvminithart", "read_disk"]
    markers = {symbols[k]: k for k in order}
    load_pc = symbols["disk_load"]
    position = 0
    satp = pointer = None
    data = sha256()
    size = 0
    for line in lines:
        fields = line.split()
        mode, pc, op = fields[:3]
        pc = int(pc, 16)
        if pc in markers:
            name = markers[pc]
            require(mode == "1" and position < len(order) and name == order[position],
                    "wrong kernel checkpoint order")
            position += 1
            if name == "read_disk":
                require(op == "(0x18002373)" and fields[3:5] == ["x", "6"], "missing satp read")
                satp = int(fields[5], 16)
                root = (satp & ((1 << 44) - 1)) << 12
                require(satp >> 60 == 8 and BASE <= root < PHYSTOP, "expected Sv39 kernel root")
        if position == len(order) and fields[3:4] == ["x10"]:
            pointer = int(fields[4], 16)
        if pc == load_pc:
            require(satp and mode == "1" and op == "(0x00053283)" and fields[3:5] == ["x", "5"],
                    "expected S-mode ld t0, 0(a0)")
            require(pointer == PHYSTOP + size and pointer < RAM_END, "nonsequential disk read")
            data.update(int(fields[5], 16).to_bytes(8, "little"))
            size += 8
    require(size == RAM_END - PHYSTOP and pointer == RAM_END, "incomplete mapped disk read")
    return data.hexdigest(), satp


def event_cycles(lines):
    uart = bytearray()
    marks = []
    stages = []
    for line in lines:
        if line.startswith("IO tx "):
            uart.append(int(line.split()[3], 16))
        elif line.startswith("XV6 snapshot "):
            _, _, cycle, stage = line.split()
            marks.append(int(cycle))
            stages.append(int(stage))
        elif line.startswith("CVA6 exit "):
            _, _, cycle, code = line.split()
            require(int(code, 16) == 0, "unexpected machine trap")
            marks.append(int(cycle))
            stages.append(3)
        elif line.startswith("AXI aw "):
            require(int(line.split()[4], 16) < PHYSTOP, "disk write before verification")
    require(uart == BANNER, "missing kernel banner")
    require(stages == [1, 2, 3] and 0 < marks[0] < marks[1] < marks[2],
            "missing or reordered snapshot/exit")
    return dict(before=marks[0], after=marks[1], exit=marks[2])


def checkpoint(lines, commits, symbols):
    """Read only complete log prefixes, even if the simulation is still running."""
    cycles = []
    for line in lines:
        if line.startswith("AXI aw "):
            require(int(line.split()[4], 16) < PHYSTOP, "early disk write")
        if line.startswith("XV6 snapshot "):
            _, _, cycle, stage = line.split()
            require(int(stage) == len(cycles) + 1, "wrong checkpoint number")
            cycles.append(int(cycle))
            if len(cycles) == 2:
                break
    require(len(cycles) == 2 and 0 < cycles[0] < cycles[1], "missing physical snapshot")
    order = []
    for line in commits:
        fields = line.split()
        pc = int(fields[1], 16)
        if pc in (symbols["snapshot"], symbols["kinit"]):
            require(fields[0] == "1", "checkpoint outside supervisor mode")
            order.append("kinit" if pc == symbols["kinit"] else "snapshot")
            if len(order) == 3:
                break
    require(order == ["snapshot", "kinit", "snapshot"], "wrong allocator call order")
    return {"before": cycles[0], "after": cycles[1]}


def verify_inputs(result):
    firmware = result["firmware"]
    require(result["test"] == "xv6-disk", "wrong kernel test")
    for section in (result["inputs"], firmware["inputs"]):
        require(hashes(ROOT / p for p in section) == section, "changed source")
    for file, key in (("fs.img", "fs"), ("ram.hex", "image"), ("kernel.elf", "kernel")):
        require(digest(WORK / file) == firmware[key + "_sha256"], "changed firmware")
    return firmware


def check_snapshots():
    result = load(WORK / "inputs.json")
    firmware = verify_inputs(result)
    with (WORK / "events.log").open() as lines, (WORK / TRACE).open() as commits:
        result["snapshot_cycles"] = checkpoint(lines, commits, firmware["probe_symbols"])
    for stage in ("before", "after"):
        with (WORK / (stage + ".hex")).open() as stream:
            result[stage] = snapshot_hash(stream)
        require(result[stage] == firmware["fs_sha256"], stage + " kinit: wrong disk")
    result.update(last_event="physical disk unchanged across kinit", scope="physical snapshots only",
                  mapped_disk="unverified", checker_sha256=digest(Path(__file__)))
    save(WORK / "snapshots.json", result)
    print(result["last_event"], result["snapshot_cycles"])
    return 0


def check():
    run = load(WORK / "run.json")
    result = {**run, "verdict": "FAIL", "checker_sha256": digest(Path(__file__))}
    try:
        require(not run["host_timeout"] and run["returncode"] == 0, "simulation failed or timed out")
        firmware = verify_inputs(run)
        require(hashes(WORK / name for name in ("events.log", TRACE, "before.hex", "after.hex"))
                == run["outputs"], "changed output")
        with (WORK / "events.log").open() as stream:
            result["cycles"] = event_cycles(stream)
        for stage in ("before", "after"):
            with (WORK / (stage + ".hex")).open() as stream:
                result[stage] = snapshot_hash(stream)
            require(result[stage] == firmware["fs_sha256"], stage + " kinit: wrong disk")
        with (WORK / TRACE).open() as stream:
            result["mapped"], result["satp"] = trace_hash(stream, firmware["probe_symbols"])
        require(result["mapped"] == firmware["fs_sha256"], "mapped disk differs")
        result.update(verdict="PASS", last_event="mapped disk read and zero exit")
    except (OSError, IndexError, ValueError, OverflowError, KeyError) as exc:
        result["error"] = str(exc)
    save(WORK / "result.json", result)
    print("xv6 disk:", result["verdict"], result.get("error", result.get("cycles")))
    return int(result["verdict"] != "PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshots-only", action="store_true")
    try:
        sys.exit(check_snapshots() if parser.parse_args().snapshots_only else check())
    except (OSError, ValueError, IndexError, KeyError) as exc:
        sys.exit(str(exc))
