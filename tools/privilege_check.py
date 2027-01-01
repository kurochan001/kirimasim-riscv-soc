# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Cross-check privileged firmware against CVA6 retirement and physical traffic."""

from itertools import groupby

from rv64 import BASE, SIZE, require


def retirements(trace):
    for line in trace.splitlines():
        mode, pc, opcode, *dest = line.split()
        pc = int(pc, 16)
        require(BASE <= pc < BASE + SIZE, "retirement outside firmware")
        yield int(mode), pc, int(opcode.strip("()"), 16), int(dest[-1], 16) if dest else None


def check_privilege(bus, commits):
    page = BASE + 0x4000
    require(not any(a < page + 4096 and a + n * 8 > page for a, n in bus["reads"]),
            "PMP-protected read reached AXI")
    require((BASE + 0x2000, 2) in bus["reads"], "missing permitted read")
    require(bus["snapshots"] == [0x301, 0x101, 0x112, 1, 0x102, 0x105, 0x108, 0x309],
            "wrong privilege signatures")
    require([(m, v) for m, _, op, v in commits if op & 0x707f == 0x3003] == [(0, 1)],
            "missing user read or retired denied load")
    require(not any(m < (op >> 28) for m, _, op, _ in commits
                    if op & 0xff07f == 0x2073 and op >> 20 in (0x100, 0x300)),
            "forbidden CSR read retired")
    require([v for _, _, op, v in commits if op >> 20 == 0x143 and op & 0xff07f == 0x2073] == [page],
            "wrong PMP trap value")
    return [3, 1, 0, 1, 0, 1, 0, 1, 3], [(1, 2), (1, 2), (1, 5), (1, 8), (3, 9)]


def check(bus, trace, data, exit_addr):
    commits = list(retirements(trace))
    require(commits and commits[0][1] == bus["first"] == BASE, "missing boot")
    require(bus["writes"] == [(data, 1)] * len(bus["snapshots"]) + [(exit_addr, 1)]
            and all(b == 255 for b in bus["strobes"]) and not bus["sc"] and not bus["atomic_returns"],
            "unexpected firmware writes")
    modes = [mode for mode, _ in groupby(m for m, _, _, _ in commits)]
    causes = []
    for mode, _, op, value in commits:
        # CSRRS rd, [sm]cause, x0
        if op & 0xff07f == 0x2073 and op >> 20 in (0x142, 0x342):
            require(mode == (op >> 28), "wrong trap handler mode")
            causes.append((mode, value))
    expected_modes, expected_causes = check_privilege(bus, commits)
    require(modes == expected_modes and causes == expected_causes, "wrong privilege or trap sequence")
    return dict(retired=len(commits), last_retired_pc=hex(commits[-1][1]), modes=modes,
                trap_causes=[v for _, v in causes])
