#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Check xv6 timing and memory protection with independent event and retirement logs."""

import argparse
import sys
from pathlib import Path

from rv64 import DISABLED, TIMER_START, TRACE, require
from sim_common import ROOT, digest, hashes, load, save
import xv6
from xv6_probe import TOPS


def check_irq(events, ticks):
    observed, deadlines, increments = [], [], []
    sample = compare = None
    previous = -1
    for line in events.splitlines():
        fields = line.split()
        if line.startswith("XV6 sample "):
            cycle, sample = int(fields[2]), int(fields[3], 16)
            require(sample == TIMER_START + cycle, "unexpected time source")
            observed.append("sample")
        elif line.startswith("XV6 compare "):
            cycle, compare = int(fields[2]), int(fields[3], 16)
            if compare == DISABLED:
                observed.append("disarm")
            else:
                require(sample is not None and compare == sample + 4096
                        and compare > TIMER_START + cycle, "wrong deadline")
                deadlines.append(compare)
                observed.append("arm")
        elif line.startswith("MTIP "):
            cycle, level, now, cmp = int(fields[1]), int(fields[2]), int(fields[3], 16), int(fields[4], 16)
            require(now == TIMER_START + cycle and cmp == compare, "wrong timer inputs")
            require((level == 1 and now == cmp) or (level == 0 and cmp == DISABLED), "wrong MTIP")
            observed.append("rise" if level else "fall")
        elif line.startswith("AXI mem ") and int(fields[3], 16) == ticks:
            cycle = int(fields[2])
            increments.append(int(fields[4], 16) & 0xffffffff)
            observed.append("tick")
        elif line.startswith("CVA6 exit "):
            cycle = int(fields[2])
            require(int(fields[3], 16) == 0, "failed pending bit or tick check")
            observed.append("exit")
        else:
            continue
        require(cycle > previous, "unordered timer events")
        previous = cycle
    one = ["rise", "disarm", "fall", "tick", "sample", "arm"]
    require(observed == ["sample", "arm"] + one * 3 + ["exit"], "wrong timer sequence")
    require(increments == [1, 2, 3], "wrong xv6 tick count")
    require(events.splitlines().count("XV6 PLIC 1 1 0") == 1, "missing PLIC setup")
    return {"deadlines": deadlines, "ticks": increments, "cycles": previous}


def check_path(trace, symbols):
    functions = ("machine", "forward", "kernelvec", "kerneltrap", "clockintr", "wakeup")
    labels = {symbols[name]: name for name in functions}
    path = []
    for line in trace.splitlines():
        fields = line.split()
        mode, pc, op = fields[0], int(fields[1], 16), fields[2]
        if pc in labels:
            name = labels[pc]
            require(mode == ("3" if name in ("machine", "forward") else "1"), "wrong privilege")
            path.append(name)
        if op == "(0x34202373)":  # csrr t1, mcause
            cause = int(fields[-1], 16)
            require(mode == "3" and cause in (0x8000000000000007, 9), "unexpected M trap")
            path.append("mtip" if cause != 9 else "ecall")
        if op == "(0x34102373)":  # csrr t1, mepc
            require(mode == "3" and int(fields[-1], 16) == symbols["timer_rearm"], "wrong S ecall")
            path.append("rearm")
        if op == "(0x10200073)":
            require(mode == "1", "wrong SRET")
            path.append("sret")
    one = ["machine", "mtip", "forward", "kernelvec", "kerneltrap", "clockintr", "wakeup",
           "machine", "ecall", "rearm", "sret"]
    require(path == one * 3, "incomplete xv6 clock handler path")
    return one


def check_permissions(events, trace, symbols):
    exits = [line.split() for line in events.splitlines() if line.startswith("CVA6 exit ")]
    require(len(exits) == 1 and int(exits[0][3], 16) == 0, "permission probe failed")
    path, faults = [], []
    handlers = {symbols[key]: key for key in ("mappages", "check_faults", "fault")}
    active = False
    for line in trace.splitlines():
        fields = line.split()
        mode, pc, op = fields[0], int(fields[1], 16), fields[2]
        if pc in handlers:
            require(mode == "1", "wrong kernel privilege")
            path.append(handlers[pc])
            active = True
        if not active:
            continue
        require(mode == "1", "unexpected privilege change")
        if op == "(0x180022f3)":
            require(int(fields[-1], 16) == ((8 << 60) | (symbols["tables"] >> 12)), "wrong root")
            path.append("satp")
        elif op in ("(0x0004b283)", "(0x00043283)") and "check_faults" in path:
            require(int(fields[-1], 16) == 0x8067, "alias data changed")
            path.append("alias" if op == "(0x0004b283)" else "original")
        elif op in ("(0x142022f3)", "(0x143022f3)", "(0x141022f3)"):
            path.append({"(0x142022f3)": "cause", "(0x143022f3)": "address",
                         "(0x141022f3)": "epc"}[op])
            faults.append(int(fields[-1], 16))
        elif op == "(0x10200073)":
            path.append("sret")
    handler = ["fault", "cause", "address", "epc", "sret"]
    expected = ["mappages"] * 5 + ["check_faults", "satp", "alias"] + handler + ["original"] + handler
    require(path == expected, "unexpected xv6 mapping or trap sequence")
    require(faults == [15, 0x80071000, symbols["denied_store"], 12, 0x80070000, 0x80070000],
            "wrong cause, address or faulting instruction")
    return {"store_fault": faults[:3], "execute_fault": faults[3:], "cycles": int(exits[0][2]),
            "last_event": "read-only store and NX fetch faulted, zero exit"}


def check(case):
    work = xv6.WORK.with_name("xv6-" + case)
    result = load(work / "run.json")
    result.update(verdict="FAIL", checker_sha256=digest(Path(__file__)))
    try:
        require(result["test"] == "xv6-" + case, "wrong probe")
        require(not result["host_timeout"] and result["returncode"] == 0, "simulation failed or timed out")
        for section in (result["inputs"], result["firmware"]["inputs"]):
            require(hashes(ROOT / p for p in section) == section, "changed probe source")
        require(digest(work / "events.log") == result["events_sha256"]
                and digest(work / TRACE) == result["commit_sha256"], "changed log")
        require(digest(work / "ram.hex") == result["firmware"]["image_sha256"]
                and digest(work / "kernel.elf") == result["firmware"]["kernel_sha256"], "changed image")
        symbols = result["firmware"]["symbols"]
        events, trace = (work / "events.log").read_text(), (work / TRACE).read_text()
        if case == "timer":
            result.update(check_irq(events, symbols["ticks"]))
            result["repeated_path"] = check_path(trace, symbols)
            result["last_event"] = "three ticks, STIP clear and zero exit"
        else:
            result.update(check_permissions(events, trace, symbols))
        result["verdict"] = "PASS"
    except (ValueError, OSError, IndexError, KeyError) as exc:
        result["error"] = str(exc)
    save(work / "result.json", result)
    print(result["test"], result["verdict"], result.get("error", result.get("cycles")))
    return int(result["verdict"] != "PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=TOPS)
    sys.exit(check(parser.parse_args().case))
