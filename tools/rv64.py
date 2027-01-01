# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Firmware layout and observations for the single-hart RV64 tests."""

import struct
import subprocess
import time

from sim_common import ROOT, digest, hashes, relative, save, version

BASE = 0x80000000
MTIMECMP = 0x02004000
TIMER_START = 1 << 32
DISABLED = (1 << 64) - 1
SIZE = 65536
FIRMWARE = ROOT / "firmware/cva6"
MMU = ("mmu", "mmu-exec")
IO = ("plic", "uart")
PRIVILEGED = (*IO, "privilege", "split", "rdtime", "timer", *MMU)
TIMED = ("hello64", "platform")
ISA = {"hello64": "rv64i", "platform": "rv64i", "memory": "rv64ia", **dict.fromkeys(PRIVILEGED, "rv64i_zicsr_zifencei")}
TRACE = "trace_hart_0_commit.log"


def require(test, message):
    if not test:
        raise ValueError(message)


def place_images(regions, base=BASE, capacity=SIZE):
    """Place physical regions, reserving zero-filled tails as well as file data."""
    if base < 0 or base % 8 or capacity <= 0 or capacity % 8 or base + capacity > 1 << 64:
        raise ValueError("invalid RV64 RAM bounds")
    occupied = []
    for name, address, content, span in regions:
        end = address + span
        if address < base or end > base + capacity or span <= 0 or len(content) > span:
            raise ValueError(f"{name}: invalid physical range")
        for other, lo, hi, _ in occupied:
            if address < hi and end > lo:
                raise ValueError(f"{name} overlaps {other}")
        occupied.append((name, address, end, content))
    data = bytearray(capacity)
    for _, address, _, content in occupied:
        start = address - base
        data[start:start + len(content)] = content
    return data


def ram_image(elf):
    ident, kind, machine, _, entry, phoff, _, _, _, stride, count, *_ = struct.unpack_from(
        "<16sHHIQQQIHHHHHH", elf)
    if (ident[:7] != b"\x7fELF\x02\x01\x01" or kind != 2 or machine != 243 or
            entry != BASE or stride != 56):
        raise ValueError("expected a little-endian RV64 ELF at the boot address")
    segments = [struct.unpack_from("<IIQQQQQQ", elf, phoff + stride * i) for i in range(count)]
    loads = [s for s in segments if s[0] == 1]
    if len(loads) != 1:
        raise ValueError("expected a single load segment")
    _, flags, pos, va, pa, length, span, _ = loads[0]
    if (va != BASE or pa != BASE or not flags & 1 or not 4 <= length <= span <= SIZE
            or pos + length > len(elf)):
        raise ValueError("invalid RV64 memory layout")
    data = place_images([("firmware", pa, elf[pos:pos + length], span)])
    return "".join(f"{w:016x}\n" for w, in struct.iter_unpack("<Q", data))


def source_for(case):
    if case in IO:
        return FIRMWARE / "io.S"
    source = {"platform": "hello64", "split": "privilege", "mmu-exec": "mmu"}.get(case, case)
    return FIRMWARE / (source + ".S")


def build(work, cc):
    work.mkdir(parents=True, exist_ok=True)
    source = source_for(work.name)
    cmd = [cc, "-march=" + ISA[work.name], "-mabi=lp64", "-mno-relax", "-nostdlib",
           "-Wl,-n,-Ttext=0x80000000", relative(source, work), "-o", "firmware.elf"]
    if work.name == "plic":
        cmd.insert(1, "-DPLIC")
    if work.name == "split":
        cmd.insert(1, "-DSPLIT_VECTORS")
    if work.name == "mmu-exec":
        cmd.insert(1, "-DALLOW_EXEC")
    start = time.monotonic()
    subprocess.run(cmd, cwd=work, check=True)
    elf = work / "firmware.elf"
    image = work / "ram.hex"
    image.write_text(ram_image(elf.read_bytes()))
    seconds = time.monotonic() - start
    save(work / "build.json", {
        "case": work.name, "command": cmd, "toolchain": version(cc), "source_sha256": hashes([source]),
        "elf_sha256": digest(elf), "image_sha256": digest(image), "build_seconds": round(seconds, 6),
    })


def evaluate(events, trace, timing):
    """Check actual transfers, M-mode retirement and time boundaries independently."""
    result = {"cycles": None, "console": "", "errors": []}
    errors = result["errors"]
    tags = ["init", "loaded", "release", "fetch", "store", "load"] + ["char"] * 8 + ["exit"]
    if [e[0] if e else "" for e in events] != tags:
        errors.append("missing, extra or reordered RV64 events")
        return result
    try:
        cycles = [int(e[1]) for e in events[3:]]
        if not (0 < cycles[0] and all(x < y for x, y in zip(cycles, cycles[1:])) and cycles[-1] <= 4096):
            errors.append("invalid cycle order")
        if events[3][2:] != ["0000000080000000", "1", "3"]:
            errors.append("invalid initial AXI read")
        expected = ["0000000080002000", "1234567800000001"]
        if events[4][2:] != expected or events[5][2:] != expected:
            errors.append("missing full-width store and load")
        console = bytes(int(e[2], 16) for e in events[6:-1])
        result.update(console=console.decode("ascii"), cycles=cycles[-1])
        if console != b"HELLO64\n" or events[-1][2:] != ["0000000000000000"]:
            errors.append("wrong console or exit code")
        commits = [line.split() for line in trace.splitlines()]
        pcs = [int(row[1], 16) for row in commits]
        if (not commits or any(row[0] != "3" for row in commits) or pcs[0] != BASE or
                any(pc < BASE or pc >= BASE + SIZE for pc in pcs) or
                not any(row[2] == "(0x0004b303)" and row[-1] == "0x1234567800000001"
                        for row in commits)):
            errors.append("missing M-mode entry or retiring 64-bit load")
        if pcs:
            result.update(last_retired_pc=hex(pcs[-1]), retired=len(pcs))
        init, loaded, release, exit_time = [timing[k] for k in ("init", "loaded", "release", "exit")]
        if not 0 < init < loaded < release < exit_time:
            errors.append("invalid host timing")
        else:
            elapsed = (exit_time - release) / 1e9
            result.update(startup_seconds=init / 1e9, ram_init_seconds=(loaded - init) / 1e9,
                          reset_seconds=(release - loaded) / 1e9, execution_seconds=elapsed,
                          cycles_per_second=round(cycles[-1] / elapsed, 2))
    except (IndexError, KeyError, ValueError) as exc:
        errors.append(f"invalid observation: {exc}")
    return result
