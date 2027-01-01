# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""Cross-check privileged firmware against CVA6 retirement and physical traffic."""

from itertools import groupby

from rv64 import BASE, MMU, SIZE, require


def retirements(trace, allow_exec):
    for line in trace.splitlines():
        mode, pc, opcode, *dest = line.split()
        pc = int(pc, 16)
        require(BASE <= pc < BASE + SIZE or (allow_exec and pc == 0x40003000),
                "retirement outside firmware")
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


def check_mmu(bus, commits, allow_exec):
    faults = [13, 15] if allow_exec else [13, 15, 12]
    addresses = [0x40001000, 0x40002000, 0x40003000][:len(faults)]
    require(bus["snapshots"] == [0x1111, 0x200010c7, 0x2222, *faults], "wrong Sv39 signatures")
    require([(m, op, v) for m, _, op, v in commits
             if op == 0x12000073 or op & 0x707f == 0x3003] ==
            [(1, 0x12000073, None), (1, 0x0004b303, 0x1111),
             (1, 0x12000073, None), (1, 0x0004b303, 0x2222)], "wrong remap or SFENCE.VMA")
    require([v for _, _, op, v in commits if op == 0x18002373] == [0x8000000000080006],
            "wrong satp")
    # Each handler reads scause, stval and sepc, in that order. The
    # instruction fault must point at the target, not the preceding jump.
    faults_seen = [(m, op, v) for m, _, op, v in commits
                   if op in (0x142022f3, 0x14302373, 0x14102373)]
    require(len(faults_seen) == len(faults) * 3, "incomplete page fault CSRs")
    records = []
    for i, (cause, addr) in enumerate(zip(faults, addresses)):
        cause_read, value_read, epc_read = faults_seen[3*i:3*i+3]
        require(cause_read == (1, 0x142022f3, cause) and value_read == (1, 0x14302373, addr)
                and epc_read[:2] == (1, 0x14102373), "wrong page fault CSRs")
        epc = epc_read[2]
        require(epc is not None and (epc == addr if cause == 12 else BASE <= epc < BASE + SIZE),
                "wrong faulting PC")
        records.append(dict(cause=cause, stval=hex(value_read[2]), sepc=hex(epc)))
    require([(m, op) for m, pc, op, _ in commits if pc == 0x40003000] ==
            ([(1, 0x000b0067)] if allow_exec else []), "wrong instruction permission")
    reads = [a for a, n in bus["reads"] if BASE + 0x3000 <= a < BASE + 0x6000]
    expected = [BASE + 0x3000, BASE + 0x4000] + ([BASE + 0x5000] if allow_exec else [])
    require(reads == expected, "wrong translated physical accesses")
    require(all((BASE + a, 2) in bus["reads"] for a in (0x6000, 0x6010, 0x7000, 0x8000, 0x8010)),
            "missing page table reads")
    return [3, 1, 3], [(1, f) for f in faults] + [(3, 9)], records


def check_time(bus, commits, image):
    # Two S samples, each bracketing an M-mode read that supplies a0.
    samples = bus["mtime"]
    require(len(samples) == 6 and all(a < b for a, b in zip(samples, samples[1:])),
            "extra, missing or non-increasing mtime reads")
    loads = [(m, op, v) for m, _, op, v in commits if op & 0x707f == 0x3003]
    roles = [(1, 0x00043a83), (3, 0x00043503), (1, 0x00043b03)] * 2
    require(loads == [(m, op, v) for (m, op), v in zip(roles, samples)], "mtime load mismatch")
    require(bus["snapshots"] == samples[1::3], "wrong emulated times")
    require([v for m, _, op, v in commits if m == 3 and op == 0x30602373] == [2],
            "mcounteren.TM not enabled")
    epcs = [v for m, _, op, v in commits if m == 3 and op == 0x34102373]
    require(len(epcs) == 3 and epcs[0] == epcs[1] and epcs[0] is not None, "wrong time trap PCs")
    probe = epcs[0]
    require(BASE <= probe < BASE + SIZE and probe % 4 == 0, "bad rdtime PC")
    word = int(image.splitlines()[(probe - BASE) // 8], 16)
    require((word >> (8 * (probe % 8))) & 0xffffffff == 0xc0102573, "expected rdtime a0")
    returns = [commits[i+1][:2] for i, (m, _, op, _) in enumerate(commits)
               if m == 3 and op == 0x30200073]
    require(len(returns) == 3 and returns[1:] == [(1, probe + 4)] * 2 and
            all(pc != probe for _, pc, _, _ in commits), "wrong rdtime resumption")
    return dict(rdtime_pc=hex(probe), rdtime_resume=hex(probe + 4),
                mtime_samples=[dict(before=a, returned=b, after=c)
                               for a, b, c in zip(samples[::3], samples[1::3], samples[2::3])])


def check(bus, trace, data, exit_addr, case="privilege", image=""):
    allow_exec = case == "mmu-exec"
    commits = list(retirements(trace, allow_exec))
    require(commits and commits[0][1] == bus["first"] == BASE, "missing boot")
    writes = [(data, 1)] * len(bus["snapshots"])
    if case in MMU:
        require(len(writes) >= 2, "missing PTE update")
        writes[1] = (BASE + 0x8000, 1)
    require(bus["writes"] == writes + [(exit_addr, 1)]
            and all(b == 255 for b in bus["strobes"]) and not bus["sc"] and not bus["atomic_returns"],
            "unexpected firmware writes")
    modes = [mode for mode, _ in groupby(m for m, _, _, _ in commits)]
    causes = []
    for mode, _, op, value in commits:
        # CSRRS rd, [sm]cause, x0
        if op & 0xff07f == 0x2073 and op >> 20 in (0x142, 0x342):
            require(mode == (op >> 28), "wrong trap handler mode")
            causes.append((mode, value))
    details = {}
    if case == "rdtime":
        details = check_time(bus, commits, image)
        expected_modes = [3, 1, 3, 1, 3, 1, 3]
        expected_causes = [(3, 2), (3, 2), (3, 9)]
    elif case in MMU:
        expected_modes, expected_causes, details["page_faults"] = check_mmu(bus, commits, allow_exec)
    else:
        expected_modes, expected_causes = check_privilege(bus, commits)
    require(modes == expected_modes and causes == expected_causes, "wrong privilege or trap sequence")
    return dict(retired=len(commits), last_retired_pc=hex(commits[-1][1]), modes=modes,
                trap_causes=[v for _, v in causes], **details)
