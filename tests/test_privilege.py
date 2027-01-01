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
