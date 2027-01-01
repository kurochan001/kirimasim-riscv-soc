#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Require the actual interrupt-driven shell exchange and a completed UART write."""

from pathlib import Path
import sys

from rv64 import TRACE, require
from sim_common import ROOT, digest, hashes, load, save
from xv6 import SHELL_WORK as WORK
from xv6_console import check_console


def check_exchange(lines):
    claimed = False
    claims = 0
    prompt = None
    uart = []
    for line in lines:
        if line.startswith("CVA6 exit "):
            raise ValueError("unexpected machine exit")
        if line.startswith("XV6 prompt "):
            require(prompt is None, "duplicate completion")
            prompt = int(line.split()[2])
        if line.startswith(("IO claim ", "IO complete ")):
            _, action, _, irq = line.split()
            require(irq == "10" and claimed == (action == "complete"), "invalid UART interrupt")
            claimed = action == "claim"
            claims += int(claimed)
        if line.startswith(("IO rx ", "IO tx ")):
            require(not line.startswith("IO rx ") or claimed, "receive outside UART interrupt")
            uart.append(line)
    result = check_console(uart)
    require(prompt is not None and prompt > result["cycles"]["next_prompt"],
            "missing final UART acknowledgement")
    result.update(claims=claims, final_response=prompt)
    return result


def check():
    run = load(WORK / "run.json")
    result = {**run, "verdict": "FAIL", "checker_sha256": hashes(
        [Path(__file__).resolve(), ROOT / "tools/xv6_console.py"])}
    try:
        require(run["test"] == "xv6-shell" and not run["host_timeout"] and
                run["returncode"] == 0, "simulation failed or timed out")
        for section in (run["inputs"], run["firmware"]["inputs"]):
            require(hashes(ROOT / p for p in section) == section, "changed source")
        for name, key in (("fs.img", "fs"), ("kernel.elf", "kernel"), ("ram.hex", "image")):
            require(digest(WORK / name) == run["firmware"][key + "_sha256"], "changed firmware")
        require(hashes([WORK / "events.log", WORK / TRACE]) == run["outputs"], "changed logs")
        with (WORK / "events.log").open() as events:
            result.update(check_exchange(events))
        with (WORK / TRACE).open() as trace:
            require(next(trace, "").startswith("3 0x0000000080000000 "), "missing reset entry")
            require(any(line.startswith("1 ") for line in trace), "missing S mode")
            require(any(line.startswith("0 ") for line in trace), "missing U mode")
        result.update(verdict="PASS", last_event="echo output and next UART prompt acknowledged")
    except (ValueError, IndexError, KeyError, OSError) as exc:
        result["error"] = str(exc)
    save(WORK / "result.json", result)
    print("xv6 shell:", result["verdict"], result.get("error", result.get("cycles")))
    return int(result["verdict"] != "PASS")


if __name__ == "__main__":
    sys.exit(check())
