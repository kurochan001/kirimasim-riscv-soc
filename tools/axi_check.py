# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Reconstruct accepted AXI transfers against a byte-addressed reference RAM."""

from collections import deque

import io_check
import privilege_check
from rv64 import BASE, DISABLED, IO, MTIMECMP, PRIVILEGED, SIZE, TIMER_START, require

MTIME = 0x0200bff8
EXIT = 0x10000008
DATA = BASE + 0x2000
MIXED = 0xDEADBEEFBBCCAA88
RESERVED = 0x1FFFFFFFF


def replay(text, image, timer=False, compare=False, io=None):
    # The device updates packed words. This model updates individual bytes
    # from the observed byte enables and computes each address from the index.
    ram = bytearray().join(bytes.fromhex(w)[::-1] for w in image.splitlines()) if image else bytearray(SIZE)
    require(len(ram) == SIZE, "wrong reference RAM size")
    reads = deque()
    beats = deque()
    pending = None
    reservation = None
    snapshots = []
    mtime = []
    deadline = DISABLED
    compare_writes, compare_reads, edges = [], [], []
    read_bursts, write_bursts, strobes, exclusive = [], [], [], []
    w_minus_aw, returns, stops = [], [], []
    stalls = {"stall_r": 0, "stall_b": 0}
    kills = 0
    prev = -1
    mem_check = None
    first = None
    for line in text.splitlines():
        if line.startswith("IO "):
            require(io is not None and len(line.split()) >= 3, "unexpected device event")
            io.observed.append(line.split()[1:])
            continue
        if line.startswith("MTIP "):
            _, tick, level, now, limit = line.split()
            require(compare and 0 <= int(tick) <= 8192, "unexpected timer transition")
            edges.append((int(tick), int(level), int(now, 16), int(limit, 16)))
            continue
        if not line.startswith("AXI "):
            continue
        _, tag, cycle, *fields = line.split()
        c = int(cycle)
        require(prev <= c <= 8192, "invalid event cycle")
        prev = c
        require(mem_check is None or tag == "mem", "missing RAM snapshot")
        if tag in ("ar", "aw"):
            require(not reads and pending is None, "address overlap")
            require(len(fields) == (5 if tag == "ar" else 6), "invalid address fields")
            ident, addr, length, size, lock = fields[:5]
            ident, addr = int(ident, 16), int(addr, 16)
            count, size, lock = int(length) + 1, int(size), int(lock)
            device = io is not None and addr < BASE and addr != EXIT
            if device:
                expected = io.address(tag, addr, size, count, lock, c)
                if tag == "ar":
                    read_bursts.append((addr, count))
                    reads.append((ident, expected, 1, 0))
                    continue
                require(int(fields[5], 16) == 0, "device atomic")
            else:
                require(0 < count <= 256 and size == 3 and addr % 8 == 0 and lock in (0, 1),
                        "invalid aligned 64-bit request")
            time_read = timer and tag == "ar" and addr == MTIME and count == 1 and lock == 0
            compare_access = compare and addr == MTIMECMP and count == 1 and not lock
            require(device or time_read or compare_access or (BASE <= addr <= BASE + SIZE - count * 8 and
                     (addr & 4095) + count * 8 <= 4096) or
                    (tag == "aw" and addr == EXIT and count == 1), "address range")
            if tag == "ar":
                if first is None:
                    first = addr
                if lock:
                    require(count == 1 and addr == DATA, "unexpected exclusive read")
                    reservation = (addr, ident)
                read_bursts.append((addr, count))
                for i in range(count):
                    offset = addr - BASE + 8 * i
                    if time_read:
                        value = TIMER_START + c
                        mtime.append(value)
                    elif compare_access:
                        value = deadline
                        compare_reads.append(value)
                    else:
                        value = int.from_bytes(ram[offset:offset+8], "little")
                    reads.append((ident, value, int(i == count - 1), lock))
            else:
                atop = int(fields[5], 16)
                require(atop in (0, 32, 48) and not (lock and atop), "unknown AXI atomic")
                require(not (lock or atop) or (addr == DATA and count == 1), "atomic geometry")
                pending = (ident, addr, count, lock, atop, c)
                if not device:
                    write_bursts.append((addr, count))
        elif tag == "kill":
            require(not fields and reservation is not None, "spurious reservation loss")
            reservation = None
            kills += 1
        elif tag == "w":
            value, be, last = (int(f, 16) for f in fields)
            require(0 <= be <= 255 and last in (0, 1), "invalid W data")
            beats.append((value, be, last, c))
            strobes.append(be)
        elif tag in stalls:
            require(not fields and (reads if tag == "stall_r" else pending), "unexpected stall")
            stalls[tag] += 1
        elif tag == "r":
            actual = tuple(int(f, 16) for f in fields)
            require(reads and actual == reads.popleft(), f"read response at {c}")
        elif tag == "b":
            require(pending is not None and pending[2] == 0, "early or duplicate B")
            ident, addr, _, status, _, _ = pending
            require(tuple(int(f, 16) for f in fields) == (ident, status), f"write response at {c}")
            if addr == MTIMECMP:
                require(c >= compare_writes[-1][0], "early compare response")
            elif addr >= BASE:
                mem_check = (c, addr, int.from_bytes(ram[addr-BASE:addr-BASE+8], "little"))
            elif addr == EXIT:
                stops.append(c)
            pending = None
        elif tag == "mem":
            require((c, *(int(f, 16) for f in fields)) == mem_check, f"RAM mismatch at {c}")
            if io and not snapshots:
                io.marker = c
            snapshots.append(mem_check[2])
            mem_check = None
        else:
            raise ValueError("unknown AXI event")
        if pending and pending[2] and len(beats) >= pending[2]:
            ident, start, count, lock, atop, aw_cycle = pending
            w_minus_aw.append(beats[0][3] - aw_cycle)
            if io and start < BASE and start != EXIT:
                data, strobe, last, wc = beats.popleft()
                require(last == 1, "device WLAST")
                io.write(start, data, strobe, max(wc, aw_cycle))
                pending = (ident, start, 0, 0, 0, aw_cycle)
                continue
            success = lock and reservation == (start, ident)
            if lock:
                exclusive.append(int(success))
                reservation = None
            for index in range(count):
                addr = start + 8 * index
                data, strobe, last, _ = beats.popleft()
                require(last == (index + 1 == count), "incorrect WLAST")
                if io:
                    require(strobe == 255, "partial RAM signature")
                if addr == MTIMECMP:
                    require(strobe == 255 and not lock and not atop and 0 <= data <= DISABLED,
                            "bad mtimecmp write")
                    # The bench buffers W independently and applies the write one
                    # edge after both handshakes. The core sees it on the next edge.
                    compare_writes.append((max(aw_cycle, c) + 2, data))
                    deadline = data
                    continue
                if addr == EXIT:
                    require(data == 0 and strobe == 255 and not lock and not atop, "bad exit store")
                    continue
                offset = addr - BASE
                require(not (lock or atop) or strobe == 255, "partial atomic write")
                if reservation and reservation[0] == addr:
                    reservation = None
                if lock and not success:
                    continue
                if atop:
                    old = int.from_bytes(ram[offset:offset+8], "little")
                    returns.append((atop, old))
                    reads.append((ident, old, 1, 0))
                    if atop == 32:
                        data = (old + data) % (1 << 64)
                for lane, value in enumerate(data.to_bytes(8, "little")):
                    if strobe & (1 << lane):
                        ram[offset + lane] = value
            pending = (ident, start, 0, int(success), 0, aw_cycle)

    require(not (reads or beats or pending or mem_check or reservation), "undrained AXI transaction")
    return dict(io=io.finish() if io else None, mtime=mtime, compare_writes=compare_writes, compare_reads=compare_reads, edges=edges,
                reads=read_bursts, writes=write_bursts, strobes=strobes, sc=exclusive,
                atomic_returns=returns, snapshots=snapshots, revocations=kills, first=first,
                stops=stops, data_skew=w_minus_aw, last_cycle=prev, **stalls)


def check_cpu(bus, trace):
    require(bus["first"] == BASE and bus["writes"] == [(DATA, 1)] * 8 + [(EXIT, 1)],
            "unexpected CPU addresses")
    require(bus["strobes"] == [255, 2, 12, 240] + [255] * 5, "CPU byte enables")
    require(bus["sc"] == [1, 0] and bus["revocations"] == 1, "exclusive outcomes")
    require(bus["atomic_returns"] == [(32, RESERVED), (48, RESERVED + 2)], "AMO returns")
    require(bus["snapshots"] == [0x1122334455667788, 0x112233445566AA88, 0x11223344BBCCAA88,
                                 MIXED, RESERVED, RESERVED, RESERVED + 2, MIXED], "RAM states")
    retired = []
    commits = [line.split() for line in trace.splitlines()]
    require(commits and int(commits[0][1], 16) == BASE, "missing first commit")
    for row in commits:
        require(row[0] == "3" and BASE <= int(row[1], 16) < BASE + SIZE, "unexpected mode or PC")
        insn = int(row[2].strip("()"), 16)
        if insn & 0x707f == 0x302f:  # AMO.D
            retired.append((insn >> 27, int(row[-1], 16)))
        elif insn & 0x707f == 0x3003:  # LD
            retired.append(("ld", int(row[-1], 16)))
    expected = [("ld", MIXED), (2, MIXED), (3, 0), ("ld", RESERVED), (2, RESERVED),
                (3, 1), ("ld", RESERVED), (0, RESERVED), ("ld", RESERVED + 2),
                (1, RESERVED + 2), ("ld", MIXED)]
    require(retired == expected, "RV64 atomic or readback commit mismatch")
    return dict(retired=len(commits), last_retired_pc=hex(int(commits[-1][1], 16)),
                sc_results=[v for op, v in retired if op == 3],
                loads=[hex(v) for op, v in retired if op == "ld"])


def evaluate(case, text, trace, image):
    result = {"errors": []}
    try:
        require(case == "burst" or image, "missing CPU image")
        bus = replay(text, image, timer=case in ("rdtime", "timer"), compare=case == "timer",
                     io=io_check.Device(case) if case in IO else None)
        terminal = [line.split()[1:] for line in text.splitlines() if line.startswith("CVA6 ")]
        require(len(terminal) == 1, "expected one terminal event")
        end = terminal[0]
        cycle = int(end[1])
        require(bus["last_cycle"] <= cycle <= 8192, "terminal cycle")
        if case == "memory" or case in PRIVILEGED:
            require(end == ["exit", str(cycle), "0000000000000000"] and bus["stops"] == [cycle],
                    "missing exit response")
            if case == "memory":
                result.update(check_cpu(bus, trace))
            else:
                result.update(privilege_check.check(bus, trace, DATA, EXIT, case, image))
        else:
            require(case == "burst" and end == ["burst", str(cycle)], "invalid burst completion")
            expected = [(BASE + SIZE - 32, 4)] * 2
            require(bus["reads"] == bus["writes"] == expected, "burst count or address")
            require(bus["data_skew"][0] < 0 < bus["data_skew"][1], "missing channel skew")
            require(bus["strobes"] == [255] * 4 + [170, 129, 0, 60], "burst byte enables")
            require(bus["stall_r"] == 20 and bus["stall_b"] == 6, "missing backpressure")
        result.update(cycles=cycle, read_beats=sum(n for _, n in bus["reads"]) + len(bus["atomic_returns"]),
                      write_beats=len(bus["strobes"]), strobes=bus["strobes"],
                      ram_snapshots=[hex(x) for x in bus["snapshots"]],
                      read_stalls=bus["stall_r"], write_response_stalls=bus["stall_b"],
                      reservation_losses=bus["revocations"], amo_returns=bus["atomic_returns"])
    except (IndexError, ValueError, OverflowError) as exc:
        result["errors"].append(f"AXI check failed: {exc}")
    return result
