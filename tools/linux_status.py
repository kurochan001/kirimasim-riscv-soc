#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Show observed cycles and UART text without restarting a long RV64 test."""

import argparse
from datetime import datetime
import re
import time

from cva6 import BUILD
from linux_qemu import terminal_text
from sim_common import load


def recent_pc(path, diagnostic):
    if not path.exists():
        return None
    with path.open("rb") as f:
        size = f.seek(0, 2)
        f.seek(max(0, size - 16384))
        lines = f.read(16384).split(b"\n")[:-1]
    for line in reversed(lines):
        fields = line.split()
        if len(fields) < 4:
            continue
        if diagnostic:
            count, ip, priv = fields[:3]
        else:
            _, count, priv, ip = fields[:4]
        if count.isdigit() and priv in (b"M", b"S", b"U") and re.fullmatch(b"(?:0x)?[0-9a-f]+", ip):
            return int(count), priv.decode(), int(ip, 16)
    return None


def status(work, diagnostic=False):
    metadata = work / "inputs.json"
    if not metadata.exists():
        return f"{work.name}  no run"
    start = metadata.stat().st_mtime
    run = load(metadata)
    trace = work / ("trace_hart_0.dasm" if diagnostic else "trace_hart_0.log")
    event = work / "events.log"
    pos = recent_pc(trace, diagnostic)
    parts = [work.name, "Verilator" if diagnostic else run["simulator"]]
    if pos:
        cycle, mode, pc = pos
        parts += [f"{cycle:,} cycles", f"{mode} PC 0x{pc:016x}",
                  "trace " + datetime.fromtimestamp(trace.stat().st_mtime).strftime("%m-%d %H:%M:%S")]
    if not diagnostic:
        result = work / "result.json"
        if result.exists():
            data = load(result)
            parts += [data.get("error") or data.get("uart_check", "finished")]
        else:
            limit = work / "limit"
            seconds = (int(limit.read_text()) if work.name == "linux-native" and limit.exists()
                       else run["wall_limit"])
            end = datetime.fromtimestamp(start + seconds)
            parts += ["host deadline ~" + end.strftime("%m-%d %H:%M:%S")]
    lines = ["  ".join(parts)]
    if event.exists():
        text = event.read_bytes()
        tx = re.findall(rb"^UART tx \d+ ([0-9a-fA-F]{2})\n", text, re.M)
        uart = terminal_text(bytes(int(v, 16) for v in tx))
        lines += ["  " + line for line in uart.replace("\x1b", "<ESC>").splitlines()[-8:]]
        if not tx:
            lines += ["  Waiting for the first UART byte"]
        if b"RV64 stop " in text:
            lines.append("  Testbench stopped")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verilator", action="store_true")
    parser.add_argument("--follow", action="store_true")
    args = parser.parse_args()
    base = BUILD / "diagnostic" if args.verilator else BUILD
    try:
        while True:
            names = ["sbi", "linux"]
            if not args.verilator and (base / "linux-native/inputs.json").exists():
                names.append("linux-native")
            print("\n".join(status(base / name, args.verilator) for name in names), flush=True)
            if not args.follow:
                break
            time.sleep(15)
    except KeyboardInterrupt:
        pass
