# SPDX-License-Identifier: Apache-2.0 WITH LLVM-exception
"""A successful exit alone cannot establish privilege or delegation."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from axi_check import BASE, DATA, EXIT
from privilege_check import check


class PrivilegeChecks(unittest.TestCase):
    def test_delegation_and_pmp(self):
        bus = dict(first=BASE, writes=[(DATA, 1)] * 8 + [(EXIT, 1)], strobes=[255] * 9,
                   reads=[(BASE, 2), (DATA, 2)], sc=[], atomic_returns=[],
                   snapshots=[0x301, 0x101, 0x112, 1, 0x102, 0x105, 0x108, 0x309])
        trace = """3 0x80000000 (0x30200073)
1 0x80000004 (0x142022f3) x 5 0x2
0 0x80000008 (0x00043283) x 5 0x1
1 0x8000000c (0x142022f3) x 5 0x2
0 0x80000010 (0x00000013)
1 0x80000014 (0x142022f3) x 5 0x5
1 0x80000018 (0x14302e73) x28 0x80004000
0 0x8000001c (0x00000013)
1 0x80000020 (0x142022f3) x 5 0x8
3 0x80000024 (0x342022f3) x 5 0x9
"""
        self.assertEqual(check(bus, trace, DATA, EXIT)["trap_causes"], [2, 2, 5, 8, 9])
        for old, new in [("80004000", "80004008"), ("0x5", "0xd"), ("0x9", "0x8"),
                         ("0 0x80000010", "1 0x80000010"), ("342022f3", "142022f3"),
                         ("00000013", "10002a73"), ("00000013", "0004ba03")]:
            with self.subTest(old=old, new=new), self.assertRaises(ValueError):
                check(bus, trace.replace(old, new), DATA, EXIT)
        for changes in [dict(reads=bus["reads"] + [(BASE + 0x4000, 2)]),
                        dict(snapshots=list(reversed(bus["snapshots"]))),
                        dict(writes=bus["writes"][:-1])]:
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                check(bus | changes, trace, DATA, EXIT)

    def test_sv39_execute_permission(self):
        bus = dict(first=BASE, sc=[], atomic_returns=[],
                   reads=[(BASE + x, 2) for x in (0x6010, 0x6000, 0x7000, 0x8000,
                                                 0x3000, 0x4000, 0x8010, 0x5000)],
                   writes=[(DATA, 1), (BASE + 0x8000, 1)] + [(DATA, 1)] * 3 + [(EXIT, 1)],
                   strobes=[255] * 6, snapshots=[0x1111, 0x200010c7, 0x2222, 13, 15])
        trace = """3 0x80000000 (0x30200073)
1 0x80000004 (0x12000073)
1 0x80000008 (0x18002373) x 6 0x8000000000080006
1 0x8000000c (0x0004b303) x 6 0x1111
1 0x80000010 (0x12000073)
1 0x80000014 (0x0004b303) x 6 0x2222
1 0x80000018 (0x142022f3) x 5 0xd
1 0x8000001c (0x14302373) x 6 0x40001000
1 0x80000020 (0x14102373) x 6 0x800000f4
1 0x80000018 (0x142022f3) x 5 0xf
1 0x8000001c (0x14302373) x 6 0x40002000
1 0x80000020 (0x14102373) x 6 0x8000011c
1 0x40003000 (0x000b0067)
3 0x80000020 (0x342022f3) x 5 0x9
"""
        self.assertEqual(check(bus, trace, DATA, EXIT, "mmu-exec")["trap_causes"], [13, 15, 9])
        for old, new in [("0x2222", "0x1111"), ("12000073", "00000013"),
                         ("40002000", "40001000"), ("000b0067", "00000013")]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                check(bus, trace.replace(old, new), DATA, EXIT, "mmu-exec")
        with self.assertRaises(ValueError):
            check(bus, trace, DATA, EXIT, "mmu")
        denied = trace.replace("1 0x40003000 (0x000b0067)",
                               "1 0x80000018 (0x142022f3) x 5 0xc\n1 0x8000001c (0x14302373) x 6 0x40003000\n"
                               "1 0x80000020 (0x14102373) x 6 0x40003000")
        bus["writes"].insert(-1, (DATA, 1))
        bus["strobes"].append(255)
        bus["snapshots"].append(12)
        with self.assertRaises(ValueError):
            check(bus, denied, DATA, EXIT, "mmu")
        bus["reads"].pop()
        result = check(bus, denied, DATA, EXIT, "mmu")
        self.assertEqual(result["trap_causes"], [13, 15, 12, 9])
        self.assertEqual(result["page_faults"][-1],
                         dict(cause=12, sepc="0x40003000", stval="0x40003000"))
        for bad in ("0x80000138", "0x40003004"):
            with self.subTest(epc=bad), self.assertRaises(ValueError):
                check(bus, denied.replace("14102373) x 6 0x40003000", f"14102373) x 6 {bad}"),
                      DATA, EXIT, "mmu")

    def test_rdtime_trap_and_resume(self):
        from privilege_check import check_time
        samples = [2**32 + i for i in range(10, 16)]
        bus = dict(mtime=samples, snapshots=samples[1::3])
        image = "c01025730ff0000f\n"
        commits = [(3, BASE + 24, 0x30602373, 2), (3, BASE + 28, 0x30200073, None)]
        for start, value, end in (samples[:3], samples[3:]):
            commits += [(1, BASE + 32, 0x00043a83, start),
                        (3, BASE + 36, 0x34102373, BASE + 4),
                        (3, BASE + 40, 0x00043503, value),
                        (3, BASE + 44, 0x30200073, None),
                        (1, BASE + 8, 0x0ff0000f, None),
                        (1, BASE + 12, 0x00043b03, end)]
        commits.append((3, BASE + 36, 0x34102373, BASE + 16))
        self.assertEqual(check_time(bus, commits, image)["mtime_samples"][1]["returned"], samples[4])
        for bad in [bus | dict(mtime=samples + [samples[-1] + 1]),
                    bus | dict(mtime=samples[::-1]), bus | dict(snapshots=samples[::3])]:
            with self.assertRaises(ValueError):
                check_time(bad, commits, image)
        for index, field, value in [(0, 3, 0), (3, 3, BASE), (4, 0, 1), (4, 3, 11), (6, 1, BASE + 4)]:
            modified = list(commits)
            row = list(modified[index])
            row[field] = value
            modified[index] = tuple(row)
            with self.subTest(index=index, field=field), self.assertRaises(ValueError):
                check_time(bus, modified, image)
        with self.assertRaises(ValueError):
            check_time(bus, commits, "c00025730ff0000f\n")

    def test_timer_edges_and_forwarding(self):
        from privilege_check import check_timer
        base, maximum = 2**32, 2**64 - 1
        bus = dict(snapshots=[1, 2, 3], mtime=[], compare_reads=[maximum],
                   compare_writes=[], edges=[])
        commits = [(3, BASE, 0x0004b283, maximum)]
        for start in (100, 500, 900):
            limit = base + start + 240
            bus["mtime"].extend([base + start, limit + 4])
            bus["compare_reads"].append(limit)
            bus["compare_writes"].extend([(start + 10, limit), (start + 260, maximum)])
            bus["edges"].extend([(start + 240, 1, limit, limit),
                                 (start + 260, 0, limit + 20, maximum)])
            commits.extend((3, BASE, 0x00043283, n) for n in (base + start, limit, limit + 4))
            commits.extend([(3, BASE, 0x344aa073, None), (1, BASE, 0x144022f3, 32),
                            (3, BASE, 0x344ab073, None), (1, BASE, 0x144022f3, 0),
                            (1, BASE, 0x10200073, None)])
        periods = check_timer(bus, commits)["timer_periods"]
        self.assertEqual([p["due"] for p in periods], [340, 740, 1140])
        for key in bus:
            with self.subTest(key=key), self.assertRaises(ValueError):
                check_timer(bus | {key: bus[key][1:]}, commits)
        for cycle in (339, 341):
            with self.subTest(cycle=cycle), self.assertRaises(ValueError):
                check_timer(bus | dict(edges=[(cycle, 1, base+cycle, base+340), *bus["edges"][1:]]),
                            commits)
        for drop in (2, 4, 6, 7, 8):
            with self.subTest(drop=drop), self.assertRaises(ValueError):
                check_timer(bus, commits[:drop] + commits[drop+1:])
