# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Expected device accesses and branch observations for an S-mode hart."""

from collections import deque

from rv64 import BASE, require

CLAIM = 0x0c201004
UART = 0x10000000
# Transfers are in issue order. An event describes an actual device side effect.
PLIC_SCRIPT = [
    ("aw", CLAIM - 4, 1, None), ("aw", 0x0c000028, 1, None),
    ("aw", 0x0c002080, 1 << 10, None), ("aw", CLAIM - 4, 0, None),
    ("ar", CLAIM, 10, "claim"), ("aw", CLAIM, 10, "complete"),
]
UART_SCRIPT = [
    ("aw", UART + 3, 0x83, None), ("aw", UART, 1, None), ("aw", UART + 1, 0, None),
    ("aw", UART + 3, 3, None), ("ar", UART + 5, 0x61, None),
    ("aw", UART, 0x4b, "tx"), ("ar", UART, 0xa5, "rx"),
    ("ar", UART + 5, 0x60, None), ("aw", UART, 0xa5, "tx"),
]


class Device:
    def __init__(self, case):
        self.plic = case == "plic"
        self.script = deque(PLIC_SCRIPT if self.plic else UART_SCRIPT)
        self.expected = []
        self.observed = []
        self.marker = None
        self.consume = None
        self.pending = None

    def address(self, tag, addr, size, count, lock, cycle):
        require(self.script and self.pending is None, "unexpected device transfer")
        kind, reg, value, event = self.script.popleft()
        require((kind, reg) == (tag, addr) and size == (2 if self.plic else 0)
                and count == 1 and not lock, "device register or access width")
        shift = 8 * (reg % 8)
        if tag == "aw":
            self.pending = (reg, value, event)
        elif event:
            self.consume = cycle
            self.expected.append((event, cycle, value))
        return value << shift

    def write(self, address, data, strobe, cycle):
        require(self.pending is not None, "unexpected device write")
        reg, value, event = self.pending
        self.pending = None
        size = 4 if self.plic else 1
        mask = (1 << (8 * size)) - 1
        require(address == reg and strobe == ((1 << size) - 1) << (reg % 8)
                and (data >> (8 * (reg % 8))) & mask == value, "wrong device data or lanes")
        if event:
            self.expected.append((event, cycle + 1, value))

    def finish(self):
        require(not self.script and self.pending is None, "missing device access")
        control = [e for e in self.observed if e[0] in ("attrs", "decode", "branch")]
        require(len(control) == 3 and all(len(e) > 1 for e in control), "missing branch evidence")
        attrs, decode, branch = control
        reg = CLAIM if self.plic else UART
        require(attrs == ["attrs", f"{reg:016x}", "1", "1"], "wrong MMIO attributes")
        opcode = "000a6383" if self.plic else "000a4383"
        require(decode == ["decode", decode[1], opcode], "wrong fall-through load")
        require(branch == ["branch", branch[1], "000000008000020c", "1", "1"],
                "missing taken misprediction")
        require(self.marker is not None and self.consume is not None and
                0 < int(decode[1]) <= int(branch[1]) < self.marker < self.consume,
                "wrong-path device read or missing redirect marker")
        effects = [(tag, int(c), int(v, 16 if tag in ("tx", "rx") else 10))
                   for tag, c, v in (e for e in self.observed if e[0] not in ("attrs", "decode", "branch"))]
        require(effects == self.expected, "device events disagree with AXI")
        return dict(decoded_cycle=int(decode[1]), mispredict_cycle=int(branch[1]),
                    marker_cycle=self.marker, read_cycle=self.consume, device_events=effects)


def check_commits(case, commits, bus):
    plic = case == "plic"
    expected = 10 if plic else 0xa5
    require(bus["snapshots"] == [0x55, expected], "incorrect device signatures")
    pcs = [(m, pc, op) for m, pc, op, _ in commits if BASE + 0x200 <= pc < BASE + 0x210]
    require(pcs == [(1, BASE + 0x200, 0x00029663), (1, BASE + 0x20c, 0x05500293)],
            "wrong branch retirement")
    target = 0x000a6983 if plic else 0x000a4983
    require([(m, value) for m, _, op, value in commits if op == target] == [(1, expected)],
            "device load retirement")
    if plic:
        require([v for m, _, op, v in commits if m == 1 and op == 0x144022f3] == [0, 512, 0],
                "SEIP threshold or completion")
        require(sum(m == 1 and op == 0x10200073 for m, _, op, _ in commits) == 1, "missing SRET")
    return [(1, (1 << 63) | 9), (3, 9)] if plic else [(3, 9)]
